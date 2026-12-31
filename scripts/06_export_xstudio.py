#!/usr/bin/env python3
"""Export an .svip3 project through X Studio GUI to 48 kHz mono WAV via xstudio-mcp.

Run with the xstudio-mcp Python environment. Keeps AI provenance audio label
(ai_label=True). Requires a logged-in X Studio session and interactive desktop.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
from common import load_config


@contextmanager
def optional_clash_direct(clash_config: Path | None, clash_api: str | None):
    """Optionally switch Clash Verge mode to 'direct' for X Studio cloud access and restore."""
    if not clash_config or not clash_api:
        yield
        return
    txt = clash_config.read_text(encoding="utf-8-sig")
    m = re.search(r"(?m)^secret:\s*(.*)$", txt)
    secret = m.group(1).strip().strip("\"'") if m else ""
    headers = {"Authorization": f"Bearer {secret}" if secret else "", "Content-Type": "application/json"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path: str, payload: dict | None = None):
        req = urllib.request.Request(
            clash_api.rstrip("/") + "/" + path.lstrip("/"),
            headers=headers,
            data=json.dumps(payload).encode() if payload is not None else None,
            method="PATCH" if payload is not None else "GET",
        )
        with opener.open(req, timeout=6) as r:
            return json.loads(r.read() or b"{}")

    old_mode = call("configs").get("mode")
    try:
        if old_mode != "direct":
            call("configs", {"mode": "direct"})
        yield
    finally:
        if old_mode and call("configs").get("mode") != old_mode:
            call("configs", {"mode": old_mode})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--project", type=Path, required=True, help="Input .svip3 path")
    ap.add_argument("--output", type=Path, required=True, help="Destination 48 kHz mono WAV")
    ap.add_argument("--xstudio-mcp-dir", type=Path, default=None)
    ap.add_argument("--xstudio-exe", type=Path, default=None)
    ap.add_argument("--ffprobe", default=None)
    ap.add_argument("--singer", default=None)
    ap.add_argument("--bpm", type=float, default=70.0)
    ap.add_argument("--timeout", type=float, default=420.0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--check", action="store_true", help="Validate project and prerequisites only")
    ap.add_argument("--clash-config", type=Path, default=None, help="Optional Clash Verge yaml for direct-mode export")
    ap.add_argument("--clash-api", default=None, help="Optional Clash external controller URL, e.g. http://127.0.0.1:9097")
    args = ap.parse_args()

    cfg = load_config(args.config)
    mcp_dir = Path(args.xstudio_mcp_dir or cfg["xstudio_mcp_dir"]).resolve()
    app_exe = Path(args.xstudio_exe or cfg["xstudio_exe"]).resolve()
    ffprobe = args.ffprobe or cfg.get("ffprobe", "ffprobe")
    singer = args.singer or cfg.get("singer", "崔璨")

    sys.path.insert(0, str(mcp_dir))
    from xstudio_mcp import service

    service.APP_EXE = str(app_exe)
    project = args.project.resolve(strict=True)
    tr = service.read_project(str(project))["tracks"][0]
    note_count = sum(len(p["notes"]) for p in tr["patterns"])
    if tr["singer"] != singer or note_count == 0:
        raise ValueError(f"Project singer/note mismatch: singer={tr['singer']} notes={note_count}")
    end_s = max(n["start_beat"] + n["beats"] for p in tr["patterns"] for n in p["notes"]) * 60.0 / args.bpm
    print(f"Project OK: {project.name}, singer={tr['singer']}, notes={note_count}, expected_vocal_end={end_s:.2f}s")
    if args.check:
        return

    if args.output.exists() and not args.overwrite:
        raise FileExistsError(f"Output exists (pass --overwrite to replace): {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    staging = args.output.parent / "exports_staging" / uuid.uuid4().hex[:12]
    staging.mkdir(parents=True, exist_ok=False)
    copy = staging / f"Cui{staging.name}.svip3"
    shutil.copyfile(project, copy)
    wav = copy.with_suffix(".wav")

    xs = service.ensure_app()
    if xs.wait_window(title="ExportAudioProgressDialog", timeout=0.6) is not None:
        raise RuntimeError("An export progress dialog is already open; close it first")

    with optional_clash_direct(args.clash_config, args.clash_api):
        xs.open_project(str(copy), discard_unsaved=False)
        time.sleep(8)
        service._driver = None
        xs = service.ensure_app()
        for _ in range(16):
            if service.status()["project"] == copy.name:
                break
            time.sleep(1)
        else:
            raise RuntimeError("X Studio did not switch to the staged project")

        res = service.export(
            str(wav), fmt="wav", sample_rate="48.000 kHz", channels="mono",
            scope="all", ai_label=True, timeout=args.timeout,
        )
        (staging / "export_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        if not res.get("ok") or not wav.is_file():
            raise RuntimeError(f"Export failed: {res}")

    info = json.loads(subprocess.check_output([
        ffprobe, "-v", "error", "-show_entries", "stream=duration,sample_rate,channels", "-of", "json", str(wav)
    ]))["streams"][0]
    if int(info["sample_rate"]) != 48000 or info["channels"] != 1 or float(info["duration"]) < end_s - 0.25:
        raise RuntimeError(f"Exported WAV spec mismatch: {info}")

    if args.output.exists() and args.overwrite:
        args.output.unlink()
    with wav.open("rb") as src, args.output.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    receipt = {"source_project": str(project), "staged_project": str(copy), "ffprobe": info, "ai_label": True}
    args.output.with_suffix(".export.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported: {args.output} ({info})")


if __name__ == "__main__":
    main()
