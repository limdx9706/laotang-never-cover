#!/usr/bin/env python3
"""Apply local octave/lead-in pitch refinements with Praat PSOLA and splice into mix.

Only the configured micro-regions are processed. All other dry samples remain
identical to the input dry vocal, and the final mix outside mix-splice windows
is sample-identical to the untuned master mix.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from common import REFERENCE_DIR, load_config, require_exe
from mix_chain import measure_loudness, render_mix


def write_pitch_tier(path: Path, times_rel: list[float], hz: list[float], xmax: float) -> None:
    lines = [
        'File type = "ooTextFile"',
        'Object class = "PitchTier"',
        "",
        "xmin = 0",
        f"xmax = {xmax:.9f}",
        f"points: size = {len(times_rel)} ",
    ]
    for k, (tr, hv) in enumerate(zip(times_rel, hz), 1):
        lines.append(f"points [{k}]:")
        lines.append(f"    number = {tr:.9f} ")
        lines.append(f"    value = {hv:.9f} ")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--spec", type=Path, default=REPO_ROOT / "configs/local_pitch_refinements.json")
    ap.add_argument("--dry-in", type=Path, required=True)
    ap.add_argument("--untuned-mix", type=Path, required=True)
    ap.add_argument("--backing", type=Path, required=True)
    ap.add_argument("--tag", type=Path, default=None, help="tag.wav from 08_mix_and_master.py")
    ap.add_argument("--vocal-export", type=Path, default=None, help="48k export (used to extract tag if --tag omitted)")
    ap.add_argument("--dry-f0", type=Path, default=REFERENCE_DIR / "dry_pretune_rmvpe_f0.npy")
    ap.add_argument("--ref-f0", type=Path, default=REFERENCE_DIR / "original_rmvpe_f0.npy")
    ap.add_argument("--praat", type=Path, default=None)
    ap.add_argument("--ffmpeg", default=None)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    cfg = load_config(args.config)
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    praat = Path(args.praat or cfg["praat_exe"])
    ffmpeg = require_exe(args.ffmpeg or cfg.get("ffmpeg", "ffmpeg"))
    out_dir = args.out_dir
    work = out_dir / "pitch_work"
    work.mkdir(parents=True, exist_ok=True)

    y, sr = sf.read(str(args.dry_in), dtype="float64")
    if sr != 44100 or y.ndim != 1:
        raise ValueError(f"dry-in must be 44.1 kHz mono, got {sr} {y.shape}")
    fd = np.load(str(args.dry_f0)).reshape(-1)
    fo = np.load(str(args.ref_f0)).reshape(-1)
    o_hz = np.where(fo > 0, fo, np.nan)
    o_valid = np.isfinite(o_hz)
    o_ref_t = np.where(o_valid)[0] / 100.0
    o_ref_v = o_hz[o_valid]

    out = y.copy()
    for seg in spec["segments"]:
        name = seg["name"]
        t0, t1 = seg["block_start"], seg["block_end"]
        s0, s1 = seg["shift_start"], seg["shift_end"]
        ca, cb = seg["crossfade_in"]
        da, db = seg["crossfade_out"]
        i0, i1 = int(round(t0 * sr)), int(round(t1 * sr))
        n = i1 - i0
        in_wav = f"{name}_in.wav"
        out_wav = f"{name}_psola.wav"
        sf.write(str(work / in_wav), y[i0:i1], sr, subtype="FLOAT")

        t_pts = np.arange(t0 + 0.005, t1 - 0.005, 0.01)
        t_idx = np.round(t_pts * 100).astype(int)
        hz_pts = fd[t_idx].copy()
        rms_db = np.array([
            20 * np.log10(max(1e-6, np.sqrt(np.mean(y[int((tp - 0.01) * sr):int((tp + 0.01) * sr)] ** 2))))
            for tp in t_pts
        ])
        voiced = (hz_pts > 0) & (rms_db > -42)
        interp_hz = np.interp(t_pts, t_pts[voiced], hz_pts[voiced])
        near = t_pts[voiced]
        final_t, final_hz = [], []
        for tp, hp, vd in zip(t_pts, interp_hz, voiced):
            if vd or np.min(np.abs(near - tp)) <= 0.045:
                target = hp
                if s0 <= tp <= s1:
                    if seg["mode"] == "half":
                        target *= 0.5
                    elif seg["mode"] == "orig":
                        target = float(np.interp(tp, o_ref_t, o_ref_v))
                    else:
                        raise ValueError(f"Unknown target mode: {seg['mode']}")
                final_t.append(tp - t0)
                final_hz.append(target)

        tier_name = f"{name}.PitchTier"
        write_pitch_tier(work / tier_name, final_t, final_hz, n / sr)
        script_path = work / f"{name}.praat"
        script_path.write_text(
            f'snd = Read from file: "{in_wav}"\n'
            f'man = To Manipulation: 0.01, 50, 600\n'
            f'pt = Read from file: "{tier_name}"\n'
            f'selectObject: man, pt\n'
            f'Replace pitch tier\n'
            f'selectObject: man\n'
            f'Get resynthesis (PSOLA)\n'
            f'Write to WAV file: "{out_wav}"\n',
            encoding="utf-8",
        )
        r = subprocess.run(
            [str(praat), "--run", "--no-pref-files", "--FULL-TRUST", "--utf8", str(script_path.resolve())],
            cwd=str(work), capture_output=True,
        )
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "replace"))
        proc, _ = sf.read(str(work / out_wav))
        if len(proc) != n:
            raise RuntimeError(f"{name}: Praat output length {len(proc)} != {n}")

        t = np.arange(i0, i1) / sr
        w = np.zeros(n)
        w[(t >= cb) & (t <= da)] = 1.0
        m1 = (t > ca) & (t < cb)
        w[m1] = 0.5 - 0.5 * np.cos(np.pi * (t[m1] - ca) / (cb - ca))
        m2 = (t > da) & (t < db)
        w[m2] = 0.5 + 0.5 * np.cos(np.pi * (t[m2] - da) / (db - da))
        out[i0:i1] = y[i0:i1] * (1 - w) + proc * w

    dry_tuned_path = out_dir / "laotang_never_dry_tuned.wav"
    sf.write(str(dry_tuned_path), out, sr, subtype="PCM_24")
    reloaded_dry, _ = sf.read(str(dry_tuned_path), dtype="float64")
    outside_dry = np.ones(len(y), dtype=bool)
    for seg in spec["segments"]:
        ca, _ = seg["crossfade_in"]
        _, db = seg["crossfade_out"]
        outside_dry[int(round(ca * sr)):int(round(db * sr))] = False
    dry_max_outside = float(np.max(np.abs(reloaded_dry[outside_dry] - y[outside_dry])))
    line30_max = float(np.max(np.abs(reloaded_dry[int(192.4 * sr):int(199.0 * sr)] - y[int(192.4 * sr):int(199.0 * sr)])))

    tag_path = args.tag
    if tag_path is None:
        if args.vocal_export is None:
            raise ValueError("Pass --tag or --vocal-export to supply the 2.832s AI label audio")
        a48, sr48 = sf.read(str(args.vocal_export), dtype="float32")
        tag_path = work / "tag.wav"
        sf.write(str(tag_path), a48[:round(2.832 * sr48)], sr48, subtype="PCM_24")

    full_tuned_mix = work / "full_chain_tuned_mix.wav"
    mix_info = render_mix(
        backing=args.backing,
        dry_path=dry_tuned_path,
        tag_path=tag_path,
        gain_db=spec["mix_gain_db"],
        out_wav=full_tuned_mix,
        out_mp3=None,
        ffmpeg=ffmpeg,
    )
    a_mix, _ = sf.read(str(args.untuned_mix), dtype="float32")
    b_mix, _ = sf.read(str(full_tuned_mix), dtype="float32")
    assert a_mix.shape == b_mix.shape
    final_mix = a_mix.copy()
    for ca, cb, da, db in spec["mix_splices"]:
        i0, i1 = int(round(ca * sr)), int(round(db * sr))
        t = np.arange(i0, i1) / sr
        w = np.zeros(len(t))
        w[(t >= cb) & (t <= da)] = 1.0
        m1 = (t > ca) & (t < cb)
        w[m1] = 0.5 - 0.5 * np.cos(np.pi * (t[m1] - ca) / (cb - ca))
        m2 = (t > da) & (t < db)
        w[m2] = 0.5 + 0.5 * np.cos(np.pi * (t[m2] - da) / (db - da))
        w = w[:, None]
        final_mix[i0:i1] = a_mix[i0:i1] * (1 - w) + b_mix[i0:i1] * w

    tuned_wav = out_dir / "laotang_never_tuned.wav"
    tuned_mp3 = out_dir / "laotang_never_tuned.mp3"
    sf.write(str(tuned_wav), final_mix, sr, subtype="PCM_24")
    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(tuned_wav),
         "-b:a", "320k", "-metadata", "title=挪威的牢唐（从未诋毁版·修音版）", "-metadata", "artist=崔璨（AI合成）",
         str(tuned_mp3)],
        check=True,
        timeout=240,
    )
    final_loud = measure_loudness(tuned_wav, ffmpeg)
    outside_mix = np.ones(len(a_mix), dtype=bool)
    for s0, _, _, s1 in spec["mix_splices"]:
        outside_mix[int(round(s0 * sr)):int(round(s1 * sr))] = False
    reload_mix, _ = sf.read(str(tuned_wav), dtype="float32")
    mix_max_outside = float(np.max(np.abs(reload_mix[outside_mix] - a_mix[outside_mix])))
    if mix_max_outside != 0.0:
        raise RuntimeError(f"Mix outside splice windows changed: {mix_max_outside}")
    # Confirm each configured splice region actually received the tuned signal.
    for seg in spec["segments"]:
        mid_a, mid_b = seg["shift_start"] + 0.03, seg["shift_end"] - 0.03
        ia, ib = int(round(mid_a * sr)), int(round(mid_b * sr))
        local_diff = float(np.sqrt(np.mean((reload_mix[ia:ib] - a_mix[ia:ib]) ** 2)))
        if local_diff <= 1e-5:
            raise RuntimeError(f"Splice for {seg['name']} did not modify the mix (RMS diff {local_diff})")
    if final_loud["true_peak_dbfs"] > -1.0:
        raise RuntimeError(f"True peak too high: {final_loud}")

    qc = {
        "dry_max_diff_outside_splices": dry_max_outside,
        "line30_max_diff": line30_max,
        "mix_max_diff_outside_splices": mix_max_outside,
        "changed_dry_sample_fraction": float(np.mean(reloaded_dry != y)),
        "loudness": final_loud,
        "mix_chain_gain_db": mix_info["gain_db"],
        "reference_f0_table": spec["reference_checkpoints"],
    }
    (out_dir / "tune_qc.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(qc, ensure_ascii=False, indent=2)[:1200])


if __name__ == "__main__":
    main()
