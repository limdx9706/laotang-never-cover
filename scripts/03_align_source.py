#!/usr/bin/env python3
"""Align original vocal lyrics and notes (TiFA forced alignment + GAME note extraction).

Subcommands:
  prepare  : slice vocals into 17 phrase WAVs with reference lyric text
  tifa     : run TIFA forced alignment to produce vXX.TextGrid files
  extract  : run GAME note extraction and write timings.csv / source_notes.csv / MIDIs

Run with the analysis Python environment (numpy/scipy/librosa/textgrid/torch).
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import load_config, run_cmd

REPO_ROOT = Path(__file__).resolve().parent.parent


def cmd_prepare(aligned_dir: Path, vocals_wav: Path, parts_json: Path) -> None:
    parts = json.loads(parts_json.read_text(encoding="utf-8"))
    aligned_dir.mkdir(parents=True, exist_ok=True)
    wav, sr = sf.read(str(vocals_wav), dtype="float32")
    wav = wav.mean(axis=1) if wav.ndim > 1 else wav
    for i, (a, b, label) in enumerate(parts):
        chunk = wav[round(sr * a):round(sr * b)]
        sf.write(str(aligned_dir / f"v{i:02d}.wav"), chunk, sr, subtype="PCM_24")
        (aligned_dir / f"v{i:02d}.txt").write_text(label, encoding="utf-8")
    (aligned_dir / "parts.json").write_text(json.dumps(parts, ensure_ascii=False), encoding="utf-8")
    print(f"Prepared {len(parts)} phrase chunks in {aligned_dir}")


def cmd_tifa(aligned_dir: Path, tifa_dir: Path, checkpoint: Path, python_exe: str) -> None:
    run_cmd(
        [
            python_exe, str(tifa_dir / "infer.py"), str(aligned_dir),
            "-m", str(checkpoint), "-l", "zh",
            "--num-workers", "0", "--batch-size", "2", "--fill", "SP",
        ],
        cwd=tifa_dir,
        timeout=3600,
    )
    tgs = sorted(aligned_dir.glob("*.TextGrid"))
    if len(tgs) != 17:
        raise RuntimeError(f"Expected 17 TextGrid files, got {len(tgs)}")
    print("TIFA produced 17 TextGrid files")


def cmd_extract(aligned_dir: Path, vocals_wav: Path, f0_npy: Path, vocal2midi_dir: Path) -> None:
    from textgrid import TextGrid

    src = Path(vocal2midi_dir).resolve()
    sys.path.insert(0, str(src))
    from inference.API import game_api as game
    from inference.API.ustx_api import save_ustx
    from inference.API.rmvpe_api import RmvpeResult
    from inference.io.note_io import _save_midi
    import mido

    wav, sr = sf.read(str(vocals_wav), dtype="float32")
    wav = wav.mean(axis=1) if wav.ndim > 1 else wav
    parts = json.loads((aligned_dir / "parts.json").read_text(encoding="utf-8"))

    pred, chars, rows, issues = {}, {}, [], []
    for i, (a, b, label) in enumerate(parts):
        tg = TextGrid.fromFile(str(aligned_dir / f"v{i:02d}.TextGrid"))
        ph = tg.getFirst("phones")
        words = []
        ix = 0
        for w in tg.getFirst("words"):
            phones = [NS(start=u.minTime, end=u.maxTime, text=u.mark) for u in ph if w.minTime <= (u.minTime + u.maxTime) / 2 < w.maxTime]
            item = NS(start=w.minTime, end=w.maxTime, text=w.mark or "SP", phonemes=phones)
            words.append(item)
            if item.text in game._NON_SINGABLE_WORD_TOKENS:
                continue
            t = game._find_word_nucleus_start(item, "zh")
            if t is None:
                issues.append([i, ix, "nucleus", w.mark])
                t = w.minTime
                item.phonemes = [NS(start=t, text="a", end=w.maxTime)]
            rows.append([i, ix, label[ix:ix + 1], w.mark, round(a + w.minTime, 5), round(a + t, 5), round(a + w.maxTime, 5)])
            ix += 1
        if ix != len(label):
            issues.append([i, ix, "length", len(label)])
        pred[f"chunk_{i}"] = (None, None, words)
        chars[f"chunk_{i}"] = list(label)

    with (aligned_dir / "timings.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["part", "index", "text", "pron", "start", "vowel", "end"])
        w.writerows(rows)
    (aligned_dir / "flags.json").write_text(json.dumps(issues, ensure_ascii=False), encoding="utf-8")

    model = game.load_game_model(str(src / "models/GAME-1.0-medium-ggml"))
    try:
        chunks = [dict(waveform=wav[round(sr * a):round(sr * b)], offset=a) for a, b, _ in parts]
        notes, done = game.extract_pitches_and_align(
            chunks, sr, pred, chars, model, np.arange(16) / 16, 0.2, 0.02, 0.2, batch_size=2, language="zh"
        )
    finally:
        game.release_game_models()
    assert len(done) == len(parts) and len(notes) > 350, (len(done), len(notes))

    with (aligned_dir / "source_notes.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["start", "end", "pitch", "lyric"])
        w.writerows([n.onset, n.offset, n.pitch, n.lyric] for n in notes)
    _save_midi(notes, str(aligned_dir / "source.mid"), 70.0)

    hz = np.load(str(f0_npy)).reshape(-1)
    assert abs(len(hz) * 0.01 - len(wav) / sr) < 0.1
    midi_arr = np.where(hz > 0, 69 + 12 * np.log2(np.maximum(hz, 0.01) / 440), 0)
    save_ustx(notes, str(aligned_dir / "source.ustx"), 70.0, RmvpeResult(0.01, midi_arr, hz > 0))

    mf = mido.MidiFile(str(aligned_dir / "source.mid"), charset="utf8")
    assert len([m for m in mf if m.type == "note_on" and m.velocity]) == len(notes)
    print(f"CHECK timings={len(rows)} source_notes={len(notes)} flags={len(issues)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["prepare", "tifa", "extract"])
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--project-dir", type=Path, default=None)
    ap.add_argument("--parts-json", type=Path, default=REPO_ROOT / "data/source_parts.json")
    ap.add_argument("--f0", type=Path, default=None)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args()

    cfg = load_config(args.config)
    project_dir = Path(args.project_dir or cfg["project_dir"]).resolve()
    aligned_dir = project_dir / "work/aligned"
    vocals_wav = project_dir / "stems/vocals.wav"
    f0_npy = Path(args.f0) if args.f0 else project_dir / "work/vocals_rmvpe_f0.npy"

    if args.stage == "prepare":
        cmd_prepare(aligned_dir, vocals_wav, args.parts_json)
    elif args.stage == "tifa":
        cmd_tifa(aligned_dir, Path(cfg["tifa_dir"]), Path(cfg["tifa_checkpoint"]), args.python)
    else:
        if not f0_npy.is_file():
            raise FileNotFoundError(f"RMVPE F0 array missing: {f0_npy}; run 02_extract_rmvpe.py first or pass --f0")
        cmd_extract(aligned_dir, vocals_wav, f0_npy, Path(cfg["vocal2midi_dir"]))


if __name__ == "__main__":
    main()
