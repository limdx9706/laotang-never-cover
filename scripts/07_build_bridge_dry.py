#!/usr/bin/env python3
"""Build the approved bridge dry take (Cui_dry.wav) from the bridge X Studio export.

Input: 48 kHz mono WAV exported from bridge_line30.svip3 (with 2.832s AI label prefix).
Output: 8.0s 44.1 kHz mono 16-bit PCM dry vocal ready to blend at tick 107300 (191.607s).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt


def build_bridge_dry(export_wav: Path, out_wav: Path) -> None:
    raw, sr = sf.read(str(export_wav))
    if sr != 48000 or raw.ndim != 1:
        raise ValueError(f"Expected 48 kHz mono bridge export, got sr={sr} shape={raw.shape}")
    offset_samples = round(2.832 * sr)  # 135936 samples: strip AI label intro
    x = resample_poly(raw[offset_samples:], 147, 160)  # 48 kHz -> 44.1 kHz
    r = 44100
    v = x[: 8 * r].copy()
    t = np.arange(len(v)) / r
    i = round(r * 6.55)
    s = x[round(15.83 * r):round(15.978 * r)]
    w = np.interp(np.arange(len(s)) / r, [0, 0.022, 0.104, 0.148], [0, 1, 1, 0])
    v[i:i + len(s)] = v[i:i + len(s)] * (1 - 0.68 * w) + 0.75 * s * w
    v *= np.interp(
        t,
        [0, 0.70, 0.86, 1.45, 1.70, 3.1, 3.8, 4.1, 5.4, 6.2, 6.5, 6.75, 6.87, 7.2, 7.35],
        [0.3, 0.4, 0.94, 1, 1, 1, 0.94, 1.18, 1, 1.14, 1.38, 1, 1.45, 1.19, 0],
    )
    v = sosfilt(butter(2, 68, fs=r, btype="highpass", output="sos"), v)
    v += 0.15 * sosfilt(butter(2, 2300, fs=r, btype="highpass", output="sos"), v)
    v = np.tanh(0.16 * v / np.std(v))
    Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_wav), v, r)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export-wav", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    build_bridge_dry(args.export_wav, args.out)
    info = sf.info(str(args.out))
    print(f"Wrote bridge dry: {args.out} ({info.samplerate} Hz, {info.channels}ch, {info.subtype}, {info.duration:.3f}s)")


if __name__ == "__main__":
    main()
