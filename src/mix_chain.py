"""Dry vocal assembly and final FFmpeg mixing chain."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d
from scipy.signal import resample_poly

from common import EXPORT_OFFSET_SECONDS, EXPORT_SAMPLE_RATE, TICKS_PER_SECOND, WORK_SAMPLE_RATE

BRIDGE_MIX_BASE_TICK = 107300


def rms_10ms(z: np.ndarray) -> np.ndarray:
    w = int(round(WORK_SAMPLE_RATE / 100))
    usable = z[: len(z) // w * w].reshape(-1, w)
    return np.sqrt(np.mean(usable * usable, axis=1))


def db(z):
    return 20 * np.log10(np.maximum(1e-6, z))


def vocal_mask_10ms(score: dict, length_samples: int) -> np.ndarray:
    mask = np.zeros(round(length_samples / (WORK_SAMPLE_RATE / 100)), dtype=bool)
    for n in score["notes"]:
        a10 = round(n["start"] / 5.6)
        b10 = round(n["end"] / 5.6)
        mask[max(0, a10):min(len(mask), b10)] = True
    return mask


def assemble_dry(
    *,
    vocal_export: Path,
    bridge_dry: Path,
    backing: Path,
    reference_vocal: Path,
    score: dict,
    out_dry: Path,
    out_tag: Path,
) -> dict:
    """Align 48kHz export onto 44.1kHz timeline, match dynamics, blend bridge take."""
    total = sf.info(str(backing)).frames
    assert sf.info(str(backing)).samplerate == WORK_SAMPLE_RATE, "Backing must be 44.1 kHz"
    y = np.zeros(round(total * EXPORT_SAMPLE_RATE / WORK_SAMPLE_RATE), dtype=np.float32)

    a, s = sf.read(str(vocal_export), dtype="float32")
    assert s == EXPORT_SAMPLE_RATE and a.ndim == 1, f"Expected 48 kHz mono export, got sr={s} shape={a.shape}"
    offset = round(EXPORT_OFFSET_SECONDS * s)
    assert np.max(np.abs(a[: 2 * s])) > 0.005, "Export AI-label prefix missing"
    score_end_s = score["notes"][-1]["end"] / TICKS_PER_SECOND
    assert len(a) / s >= score_end_s + 2.77, (len(a) / s, score_end_s)
    tag = a[:offset].copy()
    take = a[offset:offset + round((score_end_s + 0.08) * s)].copy()
    take[-480:] *= np.linspace(1, 0, 480)
    y[: len(take)] += take

    x = resample_poly(y, 147, 160)[:total]
    synth_rms = rms_10ms(x)
    mask = vocal_mask_10ms(score, len(x))
    weak = []
    for n in score["notes"]:
        a10, b10 = round(n["start"] / 5.6), round(n["end"] / 5.6)
        if db(synth_rms[a10:b10].max()) < -49:
            weak.append([n["line"] + 1, n["lyric"], round(a10 / 100, 3)])
    for line_id in sorted({n["line"] for n in score["notes"]}):
        group = [n for n in score["notes"] if n["line"] == line_id]
        a10 = round(group[0]["start"] / 5.6)
        b10 = round(group[-1]["end"] / 5.6)
        assert db(synth_rms[a10:b10].max()) > -36, (line_id + 1, a10, b10)

    def shape(z: np.ndarray) -> np.ndarray:
        avg = db(np.sqrt(gaussian_filter1d(z * z, 19)))
        return avg - np.median(avg[mask])

    ref_m = sf.read(str(reference_vocal), dtype="float32")[0]
    if ref_m.ndim > 1:
        ref_m = ref_m.mean(axis=1)
    ref_rms = rms_10ms(ref_m)
    delta = gaussian_filter1d(np.clip((shape(ref_rms) - shape(rms_10ms(x))) * 0.60, -3.2, 3.2), 14)
    samples_per_window = int(round(WORK_SAMPLE_RATE / 100))
    x *= 10 ** (np.interp(np.arange(len(x)) / samples_per_window, np.arange(len(delta)), delta) / 20)

    v, rv = sf.read(str(bridge_dry))
    assert rv == WORK_SAMPLE_RATE
    i0 = round(BRIDGE_MIX_BASE_TICK / TICKS_PER_SECOND * rv)
    old = x[i0:i0 + len(v)]
    assert len(old) == len(v)
    t = np.arange(len(v)) / rv + BRIDGE_MIX_BASE_TICK / TICKS_PER_SECOND
    w = np.interp(t, [192.405, 192.492, 198.947, 199.125], [0, 1, 1, 0])
    sel = (t > 192.56) & (t < 198.80)
    v = v * (np.std(old[sel]) / np.std(v[sel]))
    old[:] = old * (1 - w) + v * w
    x *= min(1.0, 0.95 / np.max(np.abs(x)))

    out_dry = Path(out_dry)
    out_dry.parent.mkdir(parents=True, exist_ok=True)
    gain_db = compute_gain_db(backing, x, score)
    sf.write(str(out_dry), x, WORK_SAMPLE_RATE, subtype="PCM_24")
    sf.write(str(out_tag), tag, EXPORT_SAMPLE_RATE, subtype="PCM_24")
    return dict(dry_samples=len(x), weak_note_count=len(weak), weak_notes=weak, gain_db=gain_db)


def compute_gain_db(backing: Path, dry: np.ndarray, score: dict) -> float:
    mask = vocal_mask_10ms(score, len(dry))
    left, right = sf.read(str(backing), dtype="float32")[0].T
    music_rms = (rms_10ms(left) ** 2 + rms_10ms(right) ** 2) / 2
    vocal_rms = rms_10ms(dry)
    gain = float(db(np.sqrt(music_rms[mask].mean())) - db(np.sqrt(np.mean(vocal_rms[mask] ** 2))) + 1.6)
    assert -22 < gain < 32, gain
    return gain


def render_mix(
    *,
    backing: Path,
    dry_path: Path,
    tag_path: Path,
    gain_db: float,
    out_wav: Path,
    out_mp3: Path | None = None,
    ffmpeg: str = "ffmpeg",
    title: str = "挪威的牢唐（从未诋毁版）",
    artist: str = "崔璨（AI合成）",
) -> dict:
    """Render full mix through EQ, compressor, echo, loudnorm; write optional 320k MP3."""
    fl = (
        f"[1:a]highpass=f=85,equalizer=f=3000:t=q:w=1:g=1.5,volume={gain_db}dB,"
        "acompressor=threshold=0.26:ratio=1.65:attack=23:release=135:makeup=1.12,"
        "aecho=0.95:0.98:42|73|111:0.058|0.041|0.028,pan=stereo|c0=c0|c1=c0[v];"
    )
    fl += (
        "[2:a]aresample=44100,pan=stereo|c0=c0|c1=c0[tag];"
        "[0:a][v][tag]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-15:TP=-1.8:LRA=11,aresample=44100"
    )
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(backing), "-i", str(dry_path), "-i", str(tag_path),
            "-filter_complex", fl, "-c:a", "pcm_s24le", str(out_wav),
        ],
        check=True,
        timeout=240,
    )
    if out_mp3 is not None:
        subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(out_wav), "-b:a", "320k",
                "-metadata", f"title={title}", "-metadata", f"artist={artist}", str(out_mp3),
            ],
            check=True,
            timeout=240,
        )
    meter = measure_loudness(out_wav, ffmpeg)
    return {"gain_db": gain_db, "meter": meter, "frames": sf.info(str(out_wav)).frames}


def measure_loudness(wav_path: Path, ffmpeg: str = "ffmpeg") -> dict:
    p = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(wav_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        stderr=subprocess.PIPE,
        check=True,
    )
    summary = p.stderr.decode("utf-8", "replace").split("Summary:")[-1]
    ilufs = float(re.search(r"I:\s+([-\d.]+)\s+LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+([-\d.]+)", summary).group(1))
    return {"integrated_lufs": ilufs, "true_peak_dbfs": peak, "raw_summary": summary.strip()}
