"""Deterministic score, pitch-curve, SRT, and lyric-map builder.

Timebase: integer ticks at 560 ticks per second (480 ticks per beat at 70 BPM).
Pitch curve encoding in score.json: [tick, value] where value = midi_pitch + 0.5,
and value == -1 marks a phrase/unvoiced boundary.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import mido
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

from common import BPM, TICKS_PER_BEAT, TICKS_PER_SECOND

BRIDGE_LINE_INDEX = 29  # 0-based index of line 30
BRIDGE_DISPLAY_LYRIC = "开 Low 接近 Gemini High，准确性也不输 Astra"
BRIDGE_BASE_TICK = 107300  # 191.607142857 s, placement base of the bridge take in export
BRIDGE_PREV_END_TICK = 107600  # 192.142857 s


def cn(text: str) -> str:
    """Extract Chinese syllable characters, mapping special English tokens first."""
    s = text.replace("Plus", "普拉斯").replace("Low", "楼").replace("Gemini", "杰米奈").replace("Max", "麦克斯")
    return re.sub("[^一-龥]", "", s)


def load_aligned_reference(aligned_dir: Path, f0_npy: Path) -> dict:
    aligned_dir = Path(aligned_dir)
    with (aligned_dir / "timings.csv").open(encoding="utf-8-sig", newline="") as f:
        tim = list(csv.DictReader(f))
    with (aligned_dir / "source_notes.csv").open(encoding="utf-8-sig", newline="") as f:
        notes = list(csv.DictReader(f))
    g: list[list[tuple[float, float, float]]] = []
    for n in notes:
        if n["lyric"] != "-":
            g.append([])
        g[-1].append((float(n["start"]), float(n["end"]), float(n["pitch"])))
    parts = [[i for i, t in enumerate(tim) if int(t["part"]) == j] for j in range(17)]
    hz = np.load(str(f0_npy)).reshape(-1)
    f0 = np.where(hz > 0, 69 + 12 * np.log2(np.maximum(hz, 0.01) / 440), np.nan)
    return {"tim": tim, "notes": notes, "g": g, "parts": parts, "hz": hz, "f0": f0}


def build_score(
    lyrics_csv: Path,
    aligned_dir: Path,
    f0_npy: Path,
    bridge_notes_json: Path,
    bridge_curve_json: Path,
) -> dict:
    """Build final notes, pitch curve, SRT string, mapping rows, and MIDI object."""
    ref = load_aligned_reference(Path(aligned_dir), Path(f0_npy))
    tim, g, parts, hz, f0 = ref["tim"], ref["g"], ref["parts"], ref["hz"], ref["f0"]

    def pitch(a: float, b: float) -> float:
        c = f0[round(a * 100):round(b * 100)]
        return float(np.nanmedian(c)) if np.isfinite(c).any() else 0.0

    with Path(lyrics_csv).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    lines = [r["改词及分组"].replace(" / ", "").replace("  ", " ") for r in rows]
    sing = [cn(r["中文声库唱法及分组"]) for r in rows]
    lines[BRIDGE_LINE_INDEX] = BRIDGE_DISPLAY_LYRIC

    plan: list[list[int]] = [[] for _ in parts]
    line_cursor = 0
    for k, part in enumerate(parts):
        while sum(plan[k]) < len(part):
            plan[k].append(len(sing[line_cursor]))
            line_cursor += 1
    assert line_cursor == 53, f"Expected 53 lyric lines, got {line_cursor}"

    slots: list[dict] = []
    lineid = 0
    for part_id, (idx, assign) in enumerate(zip(parts, plan)):
        at = 0
        for seq in assign:
            if isinstance(seq, int):
                seq = list(range(seq + 1))
            txt = sing[lineid]
            assert len(seq) == len(txt) + 1, (lineid, txt, seq)

            def tm(x: float) -> float:
                j = int(x)
                if j == seq[-1]:
                    return g[idx[at + j - 1]][-1][1]
                i0 = idx[at + j]
                a0, b0 = g[i0][0][0], g[i0][-1][1]
                if x == j:
                    return a0
                cand = [u for u, _, _ in g[i0][1:] if 0.38 < (u - a0) / (b0 - a0) < 0.62]
                return cand[0] if cand else a0 + (x - j) * (b0 - a0)

            for c, u, w in zip(txt, seq, seq[1:]):
                i_ref = idx[at + int(u)]
                last = idx[at + int(np.ceil(w)) - 1]
                start = tm(u)
                end = min(tm(w), g[last][-1][1])
                if c == "蛋" and "鸡蛋按" in txt:
                    start -= 0.037
                    end -= 0.028
                if c == "按" and "鸡蛋按" in txt:
                    start -= 0.012
                slots.append(dict(part=part_id, line=lineid, lyric=c, a=round(start, 4), b=round(end, 4), ref=[i_ref, last]))
            at += seq[-1]
            lineid += 1
        assert at == len(idx), (part_id, at)

    for a, b in zip(slots, slots[1:]):
        gap = b["a"] - a["b"]
        if gap < 0.105:
            a["b"] = b["a"] if b["lyric"] != "按" else b["a"] - 0.024

    for _ in range(3):
        for i, x in enumerate(slots):
            need = 0.162 - (x["b"] - x["a"])
            if need <= 0.0001:
                continue
            left, right = slots[i - 1], slots[i + 1]
            if x["a"] - left["b"] < 0.03 and left["b"] - left["a"] > 0.175 + need:
                left["b"] -= need
                x["a"] -= need
            elif right["a"] - x["b"] < 0.03 and right["b"] - right["a"] > 0.175 + need:
                right["a"] += need
                x["b"] += need

    res: list[dict] = []
    for slot in slots:
        a, b = slot["a"], slot["b"]
        i_ref, last = slot["ref"]
        ns = [(s, e, k) for j in range(i_ref, last + 1) for s, e, k in g[j] if e > a + 0.025 and s < b - 0.025]
        cuts = [a]
        for s, e, _ in ns[1:]:
            if s - cuts[-1] >= 0.143 and b - s >= 0.143:
                cuts.append(s)
        cuts.append(b)
        first = len(res)
        for s, e in zip(cuts, cuts[1:]):
            k = max(ns, key=lambda n: min(e, n[1]) - max(s, n[0]))[2]
            m = pitch(s + 0.015, e - 0.015)
            if m and abs(k - m) > 2.4 and abs(k - m) < 9:
                k = m
            key = round(k)
            if len(res) > first and abs(res[-1]["key"] - key) <= 1:
                res[-1]["end"] = round(e * TICKS_PER_SECOND)
                continue
            res.append(
                dict(
                    part=slot["part"],
                    line=slot["line"],
                    start=round(s * TICKS_PER_SECOND),
                    end=round(e * TICKS_PER_SECOND),
                    key=key,
                    lyric=slot["lyric"] if len(res) == first else "-",
                    ref=i_ref,
                )
            )
    assert "".join(x["lyric"] for x in res if x["lyric"] != "-") == "".join(sing)

    all_bridge_notes = json.loads(Path(bridge_notes_json).read_text(encoding="utf-8"))
    approved = json.loads(json.dumps(all_bridge_notes[:16]))
    bridge_curve = json.loads(Path(bridge_curve_json).read_text(encoding="utf-8"))

    for n in res:
        if n["part"] in [8, 9]:
            n["key"] -= 12
        if n["part"] in [6, 7, 11, 12, 13, 14] and n["ref"] == parts[n["part"]][0] and n["key"] < 60:
            n["key"] += 12
    res = [n for n in res if n["line"] != BRIDGE_LINE_INDEX]

    before = [n for n in res if n["line"] == BRIDGE_LINE_INDEX - 1][-1]
    prev_note = [n for n in res if n["line"] == BRIDGE_LINE_INDEX - 1][-2]
    before["end"] = min(before["end"], approved[0]["start"] - 72)
    prev_note["end"] = BRIDGE_PREV_END_TICK
    before["start"] = BRIDGE_PREV_END_TICK
    for i, n in enumerate(approved):
        n.update(line=BRIDGE_LINE_INDEX, part=8, ref=273 + round(i * 12 / 15))
    res = sorted(res + approved, key=lambda n: n["start"])

    assert sum(n["lyric"] != "-" for n in res) == 488
    assert all(x["end"] <= y["start"] for x, y in zip(res, res[1:]))
    assert min(x["end"] - x["start"] for x in res) > 65

    def stamp(t: float) -> str:
        m, r = divmod(round(t * 1000), 60000)
        return f"00:{m:02}:{r // 1000:02},{r % 1000:03}"

    srt = ""
    for j, line in enumerate(lines):
        s = [x for x in slots if x["line"] == j]
        if j == BRIDGE_LINE_INDEX:
            s = [dict(a=192.53, b=198.89)]
        if j == BRIDGE_LINE_INDEX - 1:
            s[-1]["b"] = before["end"] / TICKS_PER_SECOND
        srt += f"{j + 1}\n{stamp(s[0]['a'])} --> {stamp(s[-1]['b'])}\n{line}\n\n"

    mf = mido.MidiFile(charset="utf8", ticks_per_beat=TICKS_PER_BEAT)
    tr = mf.add_track()
    tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(int(round(BPM))), time=0))
    prev = 0
    for x in res:
        tr.append(mido.MetaMessage("lyrics", text=x["lyric"], time=x["start"] - prev))
        tr.append(mido.Message("note_on", note=x["key"], velocity=90, time=0))
        tr.append(mido.Message("note_off", note=x["key"], velocity=0, time=x["end"] - x["start"]))
        prev = x["end"]

    ref_arr = np.full(len(hz), np.nan)
    for x in res:
        ref_arr[round(x["start"] / 5.6):round(x["end"] / 5.6)] = x["key"]
    diff = f0 - ref_arr
    f0_aligned = f0 - np.where((abs(diff) > 9.5) & (abs(diff) < 14.5), np.sign(diff) * 12, 0)
    use = np.isfinite(ref_arr) & np.isfinite(f0_aligned) & (abs(f0_aligned - ref_arr) < 3.2)
    ii = np.where(use)[0]
    curve: list[list[float]] = []
    for ix in np.split(ii, np.where(np.diff(ii) > 6)[0] + 1):
        if len(ix) < 5:
            continue
        t = np.arange(ix[0], ix[-1] + 1)
        y = gaussian_filter1d(median_filter(np.interp(t, ix, f0_aligned[ix]), size=3), 1.5)
        for j in range(0, len(t), 2):
            a0 = int(t[j])
            k = float(y[j])
            if np.isfinite(ref_arr[a0]):
                k = 0.91 * k + 0.09 * ref_arr[a0]
            tick = round(a0 * 5.6)
            if j == 0:
                curve.append([tick, -1])
            curve.append([tick, round(k + 0.5, 4)])
        curve.append([curve[-1][0], -1])
    curve = [q for q in curve if q[0] < approved[0]["start"] - 5 or q[0] > approved[-1]["end"] + 5]
    curve.extend([q for q in bridge_curve if q[0] < approved[-1]["end"] + 1])
    curve.sort(key=lambda q: q[0])

    map_rows = [
        [x["part"], x["line"] + 1, round(x["start"] / TICKS_PER_SECOND, 5), round(x["end"] / TICKS_PER_SECOND, 5), x["lyric"], x["key"], x["ref"]]
        for x in res
    ]
    return {
        "notes": res,
        "curve": curve,
        "score_dict": {"notes": res, "curve": curve},
        "srt": srt,
        "map_rows": map_rows,
        "midi": mf,
        "approved": approved,
    }


def write_score_files(built: dict, out_dir: Path, basename: str = "laotang_never") -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    score_json = out_dir / "score.json"
    score_json.write_text(json.dumps(built["score_dict"], ensure_ascii=False), encoding="utf-8")
    srt_path = out_dir / f"{basename}.srt"
    srt_path.write_text(built["srt"], encoding="utf-8-sig")
    map_csv = out_dir / "lyrics_map.csv"
    with map_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["part", "line", "start_s", "end_s", "lyric", "midi", "source_word_index"])
        w.writerows(built["map_rows"])
    midi_path = out_dir / f"{basename}.mid"
    built["midi"].save(str(midi_path))
    return {"score_json": score_json, "srt": srt_path, "map_csv": map_csv, "midi": midi_path}
