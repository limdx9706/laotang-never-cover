#!/usr/bin/env python3
"""Separate original song into vocals.wav and no_vocals.wav via RVC UVR5 AudioPre.

Run with the RVC runtime Python (e.g. <rvc_dir>/runtime/python.exe).
Models are not bundled; download UVR5 weights per docs/tools_and_models.md.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--input", type=Path, required=True, help="Original song audio file (e.g. source.m4a)")
    ap.add_argument("--model", type=Path, default=None, help="UVR5 vocal separation .pth model path")
    ap.add_argument("--rvc-dir", type=Path, default=None, help="RVC repo root directory")
    ap.add_argument("--out-dir", type=Path, required=True, help="Project directory (creates stems/ inside)")
    ap.add_argument("--target-sr", type=int, default=44100)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    from common import load_config

    cfg = load_config(args.config)
    rvc_dir = Path(args.rvc_dir or cfg["rvc_dir"]).resolve()
    model_path = Path(args.model or cfg["uvr5_model"]).resolve()
    if not (rvc_dir / "tools/uvr5/vr.py").is_file():
        raise FileNotFoundError(f"RVC tools/uvr5/vr.py not found under {rvc_dir}")
    if not model_path.is_file():
        raise FileNotFoundError(f"UVR5 model not found: {model_path}")
    if not args.input.is_file():
        raise FileNotFoundError(f"Input song not found: {args.input}")

    os.chdir(rvc_dir)
    sys.path.insert(0, str(rvc_dir))
    sys.argv = ["separate_stems"]
    os.environ["weight_uvr5_root"] = str(model_path.parent)
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    import librosa
    import numpy as np
    import soundfile as sf
    from configs.config import Config
    from scipy.signal import resample_poly
    from tools.uvr5.vr import AudioPre
    import math

    cfg_rvc = Config()
    hp = AudioPre(10, str(model_path), cfg_rvc.device, cfg_rvc.is_half)
    stems_dir = args.out_dir.resolve() / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="uvr5_sep_", dir=str(stems_dir)) as tmp:
        tmp_p = Path(tmp)
        ins_dir, voc_dir = tmp_p / "ins", tmp_p / "voc"
        ins_dir.mkdir()
        voc_dir.mkdir()
        # AudioPre signature: (music_file, ins_root, vocal_root, format)
        hp._path_audio_(str(args.input.resolve()), str(ins_dir), str(voc_dir), "wav")
        ins_files = sorted(ins_dir.glob("*.wav"))
        voc_files = sorted(voc_dir.glob("*.wav"))
        if not ins_files or not voc_files:
            raise RuntimeError(f"Separation produced unexpected files: ins={ins_files}, voc={voc_files}")
        ins, sr_i = sf.read(str(ins_files[0]), dtype="float32")
        voc, sr_v = sf.read(str(voc_files[0]), dtype="float32")

    def to_stereo_44k(x: np.ndarray, sr: int) -> np.ndarray:
        if x.ndim == 1:
            x = np.stack([x, x], axis=1)
        if sr != args.target_sr:
            g = math.gcd(args.target_sr, sr)
            x = resample_poly(x.T, args.target_sr // g, sr // g).T
        return np.asarray(x, dtype=np.float32)

    ins = to_stereo_44k(ins, sr_i)
    voc = to_stereo_44k(voc, sr_v)
    ref, _ = librosa.load(str(args.input.resolve()), sr=args.target_sr, mono=False)
    n_target = ref.shape[-1]
    ins = ins[:n_target]
    voc = voc[:n_target]
    if len(ins) < n_target:
        ins = np.pad(ins, ((0, n_target - len(ins)), (0, 0)))
    if len(voc) < n_target:
        voc = np.pad(voc, ((0, n_target - len(voc)), (0, 0)))

    sf.write(str(stems_dir / "no_vocals.wav"), ins, args.target_sr, subtype="PCM_16")
    sf.write(str(stems_dir / "vocals.wav"), voc, args.target_sr, subtype="PCM_16")
    print(f"Wrote {stems_dir / 'no_vocals.wav'} and {stems_dir / 'vocals.wav'} ({n_target / args.target_sr:.3f}s)")


if __name__ == "__main__":
    main()
