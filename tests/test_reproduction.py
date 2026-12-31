#!/usr/bin/env python3
"""Offline verification suite (no models, no GPU, no copyrighted audio needed)."""

from __future__ import annotations

import ast
import importlib.util
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from common import REFERENCE_DIR
from score_core import build_score, write_score_files


def load_subtitle_module():
    spec = importlib.util.spec_from_file_location("subtitle_video_mod", REPO_ROOT / "scripts/10_make_subtitle_video.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_score_byte_identical(tmp_dir: Path) -> None:
    built = build_score(
        REFERENCE_DIR / "lyrics_lines.csv",
        REFERENCE_DIR,
        REFERENCE_DIR / "original_rmvpe_f0.npy",
        REFERENCE_DIR / "bridge_notes.json",
        REFERENCE_DIR / "bridge_curve.json",
    )
    paths = write_score_files(built, tmp_dir, "laotang_never")
    assert paths["score_json"].read_bytes() == (REFERENCE_DIR / "score.json").read_bytes(), "score.json differs"
    assert paths["srt"].read_bytes() == (REFERENCE_DIR / "laotang_never.srt").read_bytes(), "SRT differs"
    assert paths["map_csv"].read_bytes() == (REFERENCE_DIR / "lyrics_map_never.csv").read_bytes(), "lyric map CSV differs"
    print("PASS: score.json / SRT / lyrics_map.csv byte-identical to reference")


def test_ass_reproduction(tmp_dir: Path) -> None:
    mod = load_subtitle_module()
    ass, clean_srt = mod.build_ass((REFERENCE_DIR / "laotang_never.srt").read_text(encoding="utf-8-sig"), "Microsoft YaHei")
    ass_p = tmp_dir / "laotang_never.ass"
    srt_p = tmp_dir / "lyrics_clean.srt"
    ass_p.write_text(ass, encoding="utf-8-sig")
    srt_p.write_text(clean_srt, encoding="utf-8-sig")
    assert ass_p.read_bytes() == (REFERENCE_DIR / "laotang_never.ass").read_bytes(), "ASS differs"
    assert srt_p.read_bytes() == (REFERENCE_DIR / "lyrics_clean.srt").read_bytes(), "clean SRT differs"
    print("PASS: ASS / clean SRT byte-identical to reference")


def test_repo_hygiene() -> None:
    forbidden_exts = {
        ".pt", ".pth", ".onnx", ".gguf", ".ckpt", ".safetensors", ".oudep",
        ".wav", ".mp3", ".mp4", ".m4a", ".flac", ".aac", ".svip3", ".myp",
    }
    forbidden_tokens = [
        "C:" + "\\Users\\",
        "C:" + "/Users/",
        "CODEX_" + "THREAD_ID",
        "/Documents/" + "Codex/",
    ]
    checked = 0
    for p in REPO_ROOT.rglob("*"):
        if not p.is_file() or ".git" in p.parts or "build" in p.parts or "__pycache__" in p.parts:
            continue
        assert p.suffix.lower() not in forbidden_exts, f"Forbidden binary type in repo: {p}"
        assert p.stat().st_size <= 2 * 1024 * 1024, f"File unexpectedly large: {p}"
        if p.suffix.lower() == ".npy":
            continue
        if p.suffix.lower() in {".py", ".md", ".json", ".txt", ".toml", ".gitignore", ".srt", ".ass", ".csv", ""}:
            text = p.read_bytes().decode("utf-8-sig", errors="strict")
            low = text.lower()
            for tok in forbidden_tokens:
                assert tok.lower() not in low, f"Local profile path or agent coupling pattern in {p}"
            for ch in text:
                cp = ord(ch)
                assert not (0x1F300 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF), f"Emoji in {p}: U+{cp:04X}"
            if p.suffix == ".py":
                ast.parse(text, filename=str(p))
        checked += 1
    print(f"PASS: repo hygiene ({checked} files: no models/audio, no personal/session tokens, no emoji, Python syntax OK)")


def main() -> None:
    tmp_base = Path("D:/AI/tmp_repo_tests") if Path("D:/").exists() else Path(tempfile.gettempdir())
    tmp_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="score_test_", dir=str(tmp_base)) as tmp:
        t = Path(tmp)
        test_score_byte_identical(t)
        test_ass_reproduction(t)
    test_repo_hygiene()
    print("ALL OFFLINE TESTS PASSED")


if __name__ == "__main__":
    main()
