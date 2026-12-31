"""Shared helpers for configuration, paths, subprocesses, and hashing."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = REPO_ROOT / "reference_data"

BPM = 70.0
TICKS_PER_BEAT = 480
TICKS_PER_SECOND = 560  # 480 * 70 / 60
EXPORT_OFFSET_SECONDS = 2.832  # X Studio AI-label intro duration before vocal body
EXPORT_SAMPLE_RATE = 48000
WORK_SAMPLE_RATE = 44100


def load_config(config_path: str | Path | None) -> dict:
    path = Path(config_path) if config_path else REPO_ROOT / "config.json"
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    example = REPO_ROOT / "config.example.json"
    return json.loads(example.read_text(encoding="utf-8-sig"))


def cfg_get(cfg: dict, key: str, override=None):
    value = override if override is not None else cfg.get(key)
    if value is None or value == "":
        raise ValueError(f"Missing required configuration value: {key} (set in --config JSON or pass CLI option)")
    return value


def add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", type=Path, default=None, help="Path to config.json (defaults to ./config.json)")


def run_cmd(cmd: list[str | Path], *, cwd: Path | None = None, timeout: int = 1800) -> subprocess.CompletedProcess:
    full = [str(x) for x in cmd]
    print("RUN:", " ".join(full), flush=True)
    return subprocess.run(full, cwd=str(cwd) if cwd else None, check=True, timeout=timeout)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def require_exe(name_or_path: str) -> str:
    from shutil import which

    p = Path(name_or_path)
    if p.is_file():
        return str(p)
    found = which(name_or_path)
    if not found:
        raise FileNotFoundError(f"Executable not found: {name_or_path}")
    return found
