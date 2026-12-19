import json
import os
import random
import re
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from hanzi_strokes import prefetch_hanzi
from layout_engine import (
    Node,
    Text,
    Row,
    Space,
    TimedStroke,
    INK_BLUE_BLACK,
    INK_RED,
    build_underline_strokes,
)
from latex_parser import parse_math_latex, parse_mixed_line, find_unsupported_latex_cmds
from renderer import render_handwriting_video, draw_simple_printed_problem
from sketch_strokes import emit_sketch


def build_strokes_from_storyboard(
    sb: dict,
    seed: int = 2026,
    line_audio_durs: Optional[List[float]] = None,
    return_timeline: bool = False,
):
    """Convert Kimi storyboard JSON into timed handwritten strokes.

    When `line_audio_durs` is provided (parallel to `sb['lines']`), each line's
    stroke timing is smoothly retimed to lock onto its voiceover duration so
    audio and handwriting stay strictly synchronized step-by-step.
    """
    header = str(sb.get("header") or "数学解题演示")[:40]
    problem = str(sb.get("problem") or "")
    lines = sb.get("lines") or []

    # Prefetch all CJK characters across all lines
    all_text = "".join(str(item.get("content", "")) for item in lines)
    prefetch_hanzi(all_text)

    rng = random.Random(seed)
    strokes: List[TimedStroke] = []
    timeline: List[dict] = []
    t = 0.45
    left_x = 300.0
    max_w = 1280.0
    speed = 1.18  # 0.9x gentle, unhurried human teacher pace

    y = 305.0
    for idx, item in enumerate(lines):
        kind = str(item.get("kind") or "text").lower()
        content = str(item.get("content") or "").strip()
        if kind != "sketch" and not content:
            continue

        line_strokes: List[TimedStroke] = []
        t_local = 0.0
        default_gap = rng.uniform(0.42, 0.58)

        if kind == "text":
            sz = 44.0 if content not in ("解：", "证明：", "解:", "证明:") else 48.0
            indent = 0.0 if content in ("解：", "证明：", "解:", "证明:") else 38.0
            wrapped_rows = parse_mixed_line(content, max_w - indent, sz)
            for row_node in wrapped_rows:
                rw, asc, desc = row_node.measure(sz)
                if asc > sz * 1.05:
                    y += asc - sz * 0.95
                t_local = row_node.emit(
                    left_x + indent,
                    y,
                    sz,
                    t_local,
                    rng,
                    line_strokes,
                    INK_BLUE_BLACK,
                    speed=speed,
                )
                y += max(78.0, desc + sz * 1.15)

        elif kind == "sketch":
            t_local = emit_sketch(
                item,
                box_x=430.0,
                box_y=y - 10.0,
                box_w=920.0,
                box_h=500.0,
                t=t_local,
                rng=rng,
                out=line_strokes,
                speed=1.22,
            )
            y += 535.0
            default_gap = 0.45

        elif kind in ("display", "final"):
            sz = 45.0 if kind == "final" else 43.0
            if "$" in content:
                rows = parse_mixed_line(content, max_w - 80, sz)
                node = rows[0] if rows else Text("")
            else:
                node = parse_math_latex(content)

            nw, asc, desc = node.measure(sz)
            if nw > max_w - 80:
                scale_fit = max(0.70, (max_w - 80) / nw)
                sz *= scale_fit
                nw, asc, desc = node.measure(sz)

            y += max(18.0, asc - sz * 0.72)
            dx = left_x + max(60.0, (max_w - nw) * 0.36)
            if content.startswith("="):
                dx = left_x + min(360.0, max_w - nw)
            t_local = node.emit(
                dx, y, sz, t_local, rng, line_strokes, INK_BLUE_BLACK, speed=speed
            )

            if kind == "final":
                t_local += 0.18
                ul_x0 = max(dx, dx + nw - min(nw, 240.0))
                t_local = build_underline_strokes(
                    ul_x0,
                    dx + nw + 8,
                    y + desc + 10,
                    t_local,
                    rng,
                    line_strokes,
                    INK_RED,
                    double=True,
                    speed=1.2,
                )
            y += max(96.0, desc + sz * 1.32)
            default_gap = rng.uniform(0.50, 0.66)

        nat_dur = max((s.t1 for s in line_strokes), default=0.0)
        aud_dur = 0.0
        if (
            line_audio_durs
            and idx < len(line_audio_durs)
            and line_audio_durs[idx] > 0.05
        ):
            aud_dur = float(line_audio_durs[idx])

        line_start = t
        if aud_dur > 0.05 and nat_dur > 0.05:
            # Audio-driven retiming: keep handwriting speed natural (0.60x ~ 1.45x)
            # while locking step start & slot duration strictly to the voiceover.
            min_write = nat_dur * 0.60
            max_write = nat_dur * 1.45
            write_dur = max(min_write, min(max_write, aud_dur * 0.96))
            scale = write_dur / nat_dur
            for s in line_strokes:
                s.t0 = line_start + s.t0 * scale
                s.t1 = line_start + s.t1 * scale
            strokes.extend(line_strokes)
            slot_dur = max(write_dur, aud_dur) + rng.uniform(0.32, 0.44)
            t = line_start + slot_dur
            timeline.append(
                {
                    "idx": idx,
                    "kind": kind,
                    "start": line_start,
                    "write_end": line_start + write_dur,
                    "aud_end": line_start + aud_dur,
                    "slot_end": t,
                    "nat_dur": nat_dur,
                    "write_dur": write_dur,
                    "aud_dur": aud_dur,
                }
            )
        else:
            for s in line_strokes:
                s.t0 = line_start + s.t0
                s.t1 = line_start + s.t1
            strokes.extend(line_strokes)
            slot_dur = max(nat_dur, aud_dur) + default_gap
            t = line_start + slot_dur
            timeline.append(
                {
                    "idx": idx,
                    "kind": kind,
                    "start": line_start,
                    "write_end": line_start + nat_dur,
                    "aud_end": line_start + aud_dur,
                    "slot_end": t,
                    "nat_dur": nat_dur,
                    "write_dur": nat_dur,
                    "aud_dur": aud_dur,
                }
            )

    if return_timeline:
        return strokes, header, problem, timeline
    return strokes, header, problem


def _synthesize_line_audios(
    sb: dict, tmp_dir: str, voice: Optional[str] = None
) -> Tuple[List[Optional[str]], List[float]]:
    """Concurrently synthesize per-line Edge TTS segments for strict A/V sync."""
    from concurrent.futures import ThreadPoolExecutor

    lines = sb.get("lines") or []
    paths: List[Optional[str]] = [None] * len(lines)
    durs: List[float] = [0.0] * len(lines)

    def _job(idx: int, speech: str):
        mp3 = os.path.join(tmp_dir, f"seg_{idx:02d}.mp3")
        try:
            dur = _tts_one_segment(speech, mp3, voice=voice)
            if dur > 0.05:
                return idx, mp3, dur
        except Exception:
            pass
        return idx, None, 0.0

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = []
        for idx, item in enumerate(lines):
            sp = str(item.get("speech") or "").strip()
            if sp:
                futs.append(ex.submit(_job, idx, sp))
        for fut in futs:
            idx, mp3, dur = fut.result()
            paths[idx] = mp3
            durs[idx] = dur
    return paths, durs


def _prepare_audio(target, events):
    """Build the synchronized AAC track concurrently with video encoding."""
    import subprocess

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        "-filter_complex_threads",
        "1",
    ]
    filters = []
    for i, (path, start) in enumerate(events):
        cmd.extend(["-i", path])
        ms = round(start * 1000)
        filters.append(
            f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms}[a{i}]"
        )
    labels = "".join(f"[a{i}]" for i in range(len(events)))
    filters.append(
        f"{labels}amix=inputs={len(events)}:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
    )
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(target),
        ]
    )
    subprocess.run(cmd, check=True, timeout=120)


def _mux_track(video, audio):
    import subprocess

    dest = Path(video).with_suffix(".mux.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
        timeout=60,
    )
    dest.replace(video)


def _mux_synced_audios(video, events):
    target = Path(video).with_suffix(".m4a")
    _prepare_audio(target, events)
    _mux_track(video, target)


def _tts_one_segment(text, out_mp3, voice=None):
    import subprocess

    for _ in range(3):
        try:
            r = subprocess.run(
                [
                    "edge-tts",
                    "--voice",
                    "zh-CN-XiaoxiaoNeural",
                    "--text",
                    text,
                    "--write-media",
                    out_mp3,
                ],
                capture_output=True,
                timeout=45,
            )
            if not r.returncode:
                return float(
                    subprocess.check_output(
                        [
                            "ffprobe",
                            "-v",
                            "error",
                            "-show_entries",
                            "format=duration",
                            "-of",
                            "csv=p=0",
                            out_mp3,
                        ]
                    )
                )
        except (subprocess.SubprocessError, ValueError):
            continue
    raise RuntimeError("tts")
