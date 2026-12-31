#!/usr/bin/env python3
"""Assemble full dry vocal and render mastered mix WAV/MP3."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from common import load_config, require_exe
from mix_chain import assemble_dry, render_mix


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--project-dir", type=Path, default=None)
    ap.add_argument("--backing", type=Path, default=None)
    ap.add_argument("--reference-vocal", type=Path, default=None)
    ap.add_argument("--vocal-export", type=Path, default=None)
    ap.add_argument("--bridge-dry", type=Path, default=None)
    ap.add_argument("--score-json", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args()

    cfg = load_config(args.config)
    project = Path(args.project_dir or cfg["project_dir"])
    backing = Path(args.backing or project / "stems/no_vocals.wav")
    ref_vocal = Path(args.reference_vocal or project / "stems/vocals.wav")
    vocal_export = Path(args.vocal_export or project / "synth/laotang_never_export.wav")
    bridge_dry = Path(args.bridge_dry or project / "bridge/Cui_dry.wav")
    score_json = Path(args.score_json or project / "score/score.json")
    ffmpeg = require_exe(args.ffmpeg or cfg.get("ffmpeg", "ffmpeg"))

    score = json.loads(score_json.read_text(encoding="utf-8"))
    out_dir = args.out_dir
    dry_path = out_dir / "laotang_never_dry.wav"
    tag_path = out_dir / "tag.wav"
    mix_path = out_dir / "laotang_never.wav"
    mp3_path = out_dir / "laotang_never.mp3"

    dry_info = assemble_dry(
        vocal_export=vocal_export,
        bridge_dry=bridge_dry,
        backing=backing,
        reference_vocal=ref_vocal,
        score=score,
        out_dry=dry_path,
        out_tag=tag_path,
    )
    mix_info = render_mix(
        backing=backing,
        dry_path=dry_path,
        tag_path=tag_path,
        gain_db=dry_info["gain_db"],
        out_wav=mix_path,
        out_mp3=mp3_path,
        ffmpeg=ffmpeg,
    )
    qc = {"dry": dry_info, "mix": mix_info, "duration_s": mix_info["frames"] / 44100}
    (out_dir / "mix_qc.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(qc, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
