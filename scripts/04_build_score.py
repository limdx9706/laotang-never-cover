#!/usr/bin/env python3
"""Build final score.json, SRT, lyric mapping CSV, and reference MIDI.

By default uses bundled reference_data/ so a fresh clone can reproduce the exact
score immediately without models or GPU.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from common import REFERENCE_DIR
from score_core import build_score, write_score_files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lyrics-csv", type=Path, default=REFERENCE_DIR / "lyrics_lines.csv")
    ap.add_argument("--aligned-dir", type=Path, default=REFERENCE_DIR)
    ap.add_argument("--f0", type=Path, default=REFERENCE_DIR / "original_rmvpe_f0.npy")
    ap.add_argument("--bridge-notes", type=Path, default=REFERENCE_DIR / "bridge_notes.json")
    ap.add_argument("--bridge-curve", type=Path, default=REFERENCE_DIR / "bridge_curve.json")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "build/score")
    ap.add_argument("--basename", default="laotang_never")
    args = ap.parse_args()

    built = build_score(args.lyrics_csv, args.aligned_dir, args.f0, args.bridge_notes, args.bridge_curve)
    paths = write_score_files(built, args.out_dir, args.basename)
    print(f"notes={len(built['notes'])} curve_points={len(built['curve'])}")
    for k, p in paths.items():
        print(f"  {k}: {p.resolve()}")


if __name__ == "__main__":
    main()
