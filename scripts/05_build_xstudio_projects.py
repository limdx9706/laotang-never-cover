#!/usr/bin/env python3
"""Build main and bridge X Studio .svip3 projects via xstudio-mcp.

Run with the xstudio-mcp Python environment (Python 3.11 recommended).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from common import REFERENCE_DIR, load_config
from xstudio_projects import bridge_project_payload, project_from_score


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--score-json", type=Path, default=REPO_ROOT / "build/score/score.json")
    ap.add_argument("--reference-dir", type=Path, default=REFERENCE_DIR)
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "build/xstudio")
    ap.add_argument("--xstudio-mcp-dir", type=Path, default=None)
    ap.add_argument("--xstudio-exe", type=Path, default=None)
    ap.add_argument("--singer", default=None)
    args = ap.parse_args()

    cfg = load_config(args.config)
    mcp_dir = Path(args.xstudio_mcp_dir or cfg["xstudio_mcp_dir"])
    exe = Path(args.xstudio_exe or cfg["xstudio_exe"])
    singer = args.singer or cfg.get("singer", "崔璨")

    score = json.loads(args.score_json.read_text(encoding="utf-8"))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    main_info = project_from_score(
        args.out_dir / "laotang_never.svip3",
        score["notes"],
        score["curve"],
        base=0,
        bars=115,
        singer=singer,
        bpm=70,
        xstudio_mcp_dir=mcp_dir,
        app_exe=exe,
    )
    b_notes, b_curve = bridge_project_payload(args.reference_dir)
    bridge_info = project_from_score(
        args.out_dir / "bridge_line30.svip3",
        b_notes,
        b_curve,
        base=107300,
        bars=6,
        singer=singer,
        bpm=70,
        xstudio_mcp_dir=mcp_dir,
        app_exe=exe,
    )
    manifest = {"main": main_info, "bridge": bridge_info}
    (args.out_dir / "project_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
