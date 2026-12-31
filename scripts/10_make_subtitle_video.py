#!/usr/bin/env python3
"""Render black-background 1080p centered-lyric subtitle video with FFmpeg.

Produces ASS, clean SRT, and MP4 with production-identical encoding settings.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

import soundfile as sf


def ass_ts(t: float) -> str:
    cs = round(t * 100)
    h, r = divmod(cs, 360000)
    m, r = divmod(r, 6000)
    s, c = divmod(r, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def build_ass(srt_text: str, font: str = "Microsoft YaHei") -> tuple[str, str]:
    blocks = re.split(r"\r?\n\r?\n", srt_text.strip())
    items = []
    for block in blocks:
        lines = block.splitlines()
        m = re.match(r"(\d+):(\d+):(\d+),(\d+)\s+-->\s+(\d+):(\d+):(\d+),(\d+)", lines[1])
        vals = list(map(int, m.groups()))
        start = vals[0] * 3600 + vals[1] * 60 + vals[2] + vals[3] / 1000
        end = vals[4] * 3600 + vals[5] * 60 + vals[6] + vals[7] / 1000
        body = " ".join(lines[2:]).strip()
        if body.startswith("开 Low 接近 Gemini High"):
            body = r"开 Low 接近 Gemini High\N准确性也不输 Astra"
        items.append((start, end, body))

    header = [
        "[Script Info]",
        "Title: 挪威的牢唐 · 从未诋毁",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Lyric,{font},58,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,1.5,0,1,0,0,5,80,80,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events = []
    for start, end, body in items:
        start_c = max(0.0, start - 0.06)
        events.append(f"Dialogue: 0,{ass_ts(start_c)},{ass_ts(end)},Lyric,,0,0,0,,{body}")
    ass = "\n".join(header + events) + "\n"

    clean_srt = ""
    for i, (start, end, body) in enumerate(items, 1):
        a = f"{int(start // 3600):02d}:{int(start % 3600 // 60):02d}:{start % 60:06.3f}".replace(".", ",")
        b = f"{int(end // 3600):02d}:{int(end % 3600 // 60):02d}:{end % 60:06.3f}".replace(".", ",")
        clean_srt += f"{i}\n{a} --> {b}\n{body.replace(chr(92) + 'N', chr(10))}\n\n"
    return ass, clean_srt


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--srt", type=Path, required=True)
    ap.add_argument("--audio", type=Path, required=True, help="Master WAV")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--font", default="Microsoft YaHei")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--title", default="挪威的牢唐（从未诋毁版）")
    ap.add_argument("--artist", default="崔璨（AI合成）")
    ap.add_argument("--video-name", default="laotang_never_1080p.mp4")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    ass, clean_srt = build_ass(args.srt.read_text(encoding="utf-8-sig"), args.font)
    ass_name = "lyrics.ass"
    (args.out_dir / ass_name).write_text(ass, encoding="utf-8-sig")
    (args.out_dir / "lyrics_clean.srt").write_text(clean_srt, encoding="utf-8-sig")

    info = sf.info(str(args.audio))
    dur_str = f"{info.frames / info.samplerate:.6f}"
    mp4 = args.out_dir / args.video_name
    cmd = [
        args.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=black:s=1920x1080:r=25:d={dur_str}",
        "-i", str(args.audio.resolve()),
        "-vf", f"ass={ass_name}", "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-threads", "8", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "320k", "-ar", "44100", "-shortest", "-movflags", "+faststart",
        "-metadata", f"title={args.title}", "-metadata", f"artist={args.artist}", str(mp4.resolve()),
    ]
    subprocess.run(cmd, cwd=str(args.out_dir.resolve()), check=True, timeout=1800)
    print(f"Wrote subtitle video: {mp4.resolve()}")


if __name__ == "__main__":
    main()
