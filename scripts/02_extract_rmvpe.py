#!/usr/bin/env python3
"""Extract RMVPE fundamental frequency (Hz, 10 ms hop, 0 = unvoiced) via RVC runtime.

Run with the RVC runtime Python. Used for both reference vocal and synthesized dry vocal.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audio", type=Path, required=True, help="Input audio WAV")
    ap.add_argument("--out", type=Path, required=True, help="Output .npy file (float64 Hz)")
    ap.add_argument("--rvc-dir", type=Path, default=None)
    ap.add_argument("--model", type=Path, default=None, help="rmvpe.pt path")
    ap.add_argument("--thred", type=float, default=0.03)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--config", type=Path, default=None)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    from common import load_config

    cfg = load_config(args.config)
    rvc_dir = Path(args.rvc_dir or cfg["rvc_dir"]).resolve()
    model = Path(args.model or cfg["rmvpe_model"])
    if not model.is_absolute():
        model = (rvc_dir / model).resolve()
    if not model.is_file():
        model = rvc_dir / "assets/rmvpe/rmvpe.pt"
    if not model.is_file():
        raise FileNotFoundError(f"rmvpe.pt not found; pass --model: {model}")

    os.chdir(rvc_dir)
    sys.path.insert(0, str(rvc_dir))
    import librosa
    from infer.rmvpe import RMVPE

    y, _ = librosa.load(str(args.audio.resolve()), sr=16000, mono=True)
    rm = RMVPE(str(model), is_half=(args.device == "cuda"), device=args.device)
    f0 = np.asarray(rm.infer_from_audio(y, thred=args.thred), dtype=np.float64)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.save(str(args.out), f0)
    print(f"Saved RMVPE F0: {args.out} shape={f0.shape} frames, hop=10ms")


if __name__ == "__main__":
    main()
