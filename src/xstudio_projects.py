"""Build X Studio .svip3 projects (notes + edited pitch curve) via xstudio-mcp."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def init_xstudio_sdk(xstudio_mcp_dir: Path, app_exe: Path):
    mcp_dir = str(Path(xstudio_mcp_dir).resolve())
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    from xstudio_mcp import model as m, service

    service.APP_EXE = str(Path(app_exe).resolve())
    return m, service


def project_from_score(
    target: Path,
    notes: list[dict],
    curve: list[list[float]],
    *,
    base: int,
    bars: int,
    singer: str,
    bpm: int,
    xstudio_mcp_dir: Path,
    app_exe: Path,
) -> dict:
    """Write an .svip3 file with notes and pitch line, then verify via read-back."""
    m, service = init_xstudio_sdk(xstudio_mcp_dir, app_exe)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    takes = [
        dict(
            lyric=n["lyric"],
            pitch=int(n["key"]),
            beat=(n["start"] - base) / 480,
            beats=(n["end"] - n["start"]) / 480,
        )
        for n in notes
    ]
    service.create_project(str(target), [dict(name=singer, singer=singer, notes=takes)], bpm=bpm, bars=bars)
    model = m.load_model(str(target))
    tr = m._any_to_track(model.track_list[0])
    pattern = tr.pattern_list[0]
    tr.reverb_db = -70  # dry vocal; reverb is added in the FFmpeg mix chain
    for offset, value in curve:
        if notes[0]["start"] <= offset <= notes[-1]["end"]:
            pattern.edited_pitch_line.add(pos=int(offset - base), value=float(value))
    model.track_list[0].value = tr.SerializeToString()
    target.write_bytes(model.SerializeToString())

    obj = m._any_to_track(m.load_model(str(target)).track_list[0])
    pat = obj.pattern_list[0]
    assert len(pat.note_List) == len(notes)
    for x, n in zip(pat.note_List, notes):
        assert (x.start_pos + base, x.width_pos, x.key_index, x.lyric) == (
            n["start"],
            n["end"] - n["start"],
            n["key"],
            n["lyric"],
        ), (x, n)
    assert service.read_project(str(target))["tracks"][0]["singer"] == singer
    assert len(pat.edited_pitch_line) > 10
    return dict(
        path=str(target),
        notes=len(pat.note_List),
        pitch_points=len(pat.edited_pitch_line),
        singer=singer,
        bars=bars,
    )


def bridge_project_payload(reference_dir: Path) -> tuple[list[dict], list[list[float]]]:
    """Bridge project notes (two takes plus tail anchor) and pitch curve."""
    reference_dir = Path(reference_dir)
    out = json.loads((reference_dir / "bridge_notes.json").read_text(encoding="utf-8"))
    curve = json.loads((reference_dir / "bridge_curve.json").read_text(encoding="utf-8"))
    base = 107300
    notes = list(out) + [dict(start=base + 560 * 16, end=base + 560 * 16 + 290, key=47, lyric="斯")]
    return notes, curve
