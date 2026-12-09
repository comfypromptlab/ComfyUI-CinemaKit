"""Quality checks on the per-frame measurements.

These are measurements with thresholds, not taste. A finding says what
was measured and where; whether it matters is the viewer's call. A locked
-off shot of a still room is "frozen" to any detector.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field

import numpy as np

from . import scenes as _scenes
from .media import VideoInfo
from .signals import Signals

WARN, NOTE = "warning", "note"


@dataclass
class Thresholds:
    black_level: float = 0.04       # mean brightness below this is black
    still_motion: float = 0.0008    # change below this is "the same frame"
    freeze_frames: int = 8          # this many identical frames = frozen
    flicker_level: float = 0.04     # brightness jump, there and back
    blur_ratio: float = 0.30        # sharpness below this share of the clip's median
    blur_frames: int = 3
    cut_sensitivity: float = 0.5
    flag_scene_changes: bool = True
    expect_audio: bool = False
    silence_level: float = 0.001
    av_drift: float = 0.10          # seconds video and audio may differ in length


@dataclass
class Finding:
    kind: str
    level: str
    start_frame: int
    end_frame: int          # inclusive
    start_time: float
    end_time: float
    detail: str

    def as_dict(self) -> dict:
        d = asdict(self)
        d["start_time"] = round(self.start_time, 4)
        d["end_time"] = round(self.end_time, 4)
        return d


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(first, last) of every stretch of True."""
    if mask.size == 0:
        return []
    m = np.concatenate(([False], mask.astype(bool), [False]))
    edges = np.flatnonzero(m[1:] != m[:-1])
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2])]


def timecode(seconds: float) -> str:
    seconds = max(float(seconds), 0.0)
    m, s = divmod(seconds, 60.0)
    return f"{int(m)}:{s:06.3f}"


def inspect(sig: Signals, info: VideoInfo | None = None,
            audio_peak: float | None = None,
            th: Thresholds | None = None) -> list[Finding]:
    th = th or Thresholds()
    n = len(sig)
    out: list[Finding] = []
    if n == 0:
        return [Finding("empty", WARN, 0, 0, 0.0, 0.0,
                        "No frames could be read.")]
    step = 1.0 / sig.fps if sig.fps > 0 else 0.0

    def add(kind, level, a, b, detail):
        out.append(Finding(kind, level, a, b, float(sig.times[a]),
                           float(sig.times[b]) + step, detail))

    def span(a, b):
        return "1 frame" if a == b else f"{b - a + 1} frames"

    # black frames
    black = (sig.luma < th.black_level) & (sig.contrast < 0.03)
    # A fade is brightness sliding steadily into or out of black. It is a
    # choice, not a defect, so it is noted once and its frames are not also
    # reported as black or soft.
    fade = np.zeros(n, dtype=bool)

    def ramp(i, step_):
        """Frames from i outward (direction step_) that keep getting brighter."""
        j, count = i, 0
        while 0 <= j + step_ < n and not black[j + step_]                 and sig.luma[j + step_] > sig.luma[j] + 0.004:
            j += step_
            count += 1
        rise = float(sig.luma[j] - sig.luma[i])
        return j if count >= 3 and rise >= 0.08 else None

    for a, b in _runs(black):
        before, after = ramp(a, -1), ramp(b, 1)
        if before is None and after is None:
            add("black", WARN, a, b, f"Black picture for {span(a, b)}.")
            continue
        lo = before if before is not None else a
        hi = after if after is not None else b
        fade[lo:hi + 1] = True
        how = ("Fades out to black and back in" if None not in (before, after)
               else "Fades out to black" if before is not None
               else "Fades in from black")
        add("fade", NOTE, lo, hi,
            f"{how} over {span(lo, hi)}, {span(a, b)} of it black. "
            "Reported as a fade, not as black or soft frames.")

    # frozen picture and repeated frames
    cuts = _scenes.find_cuts(sig, th.cut_sensitivity)
    still = sig.motion < th.still_motion
    still[0] = False
    still &= ~black
    still_runs = _runs(still)
    moving = float(np.median(sig.motion[1:])) if n > 1 else 0.0
    if n > 2 and still[1:].mean() > 0.9:
        add("frozen", NOTE, 0, n - 1,
            "Nothing moves in the whole clip. Fine for a still shot; "
            "a problem if motion was expected.")
    else:
        for a, b in still_runs:
            if b - a + 1 >= th.freeze_frames:
                add("frozen", WARN, a - 1, b,
                    f"Picture frozen for {b - a + 2} frames.")
            elif moving > 4 * th.still_motion:
                add("duplicate", WARN, a, b,
                    f"{span(a, b).capitalize()} repeated from the frame "
                    "before (a stutter in moving footage).")

    # exposure flicker: brightness jumps and comes straight back
    step_l = np.diff(sig.luma)
    flick = np.zeros(n, dtype=bool)
    for i in range(len(step_l) - 1):
        a, b = step_l[i], step_l[i + 1]
        if abs(a) > th.flicker_level and abs(b) > th.flicker_level \
                and a * b < 0 and not black[i + 1]:
            flick[i + 1] = True
    for a, b in _runs(flick):
        add("flicker", WARN, a, b,
            f"Brightness jumps and returns ({span(a, b)}): "
            f"{abs(float(step_l[a - 1])) * 100:.0f}% of full range.")

    # soft or blurred stretches, against the clip's own normal
    lit = ~black & ~fade
    if lit.sum() >= 5:
        normal = float(np.median(sig.sharp[lit]))
        # Detail measured against the frame's own contrast: dimming a frame
        # lowers both together, blurring it lowers detail far more. Without
        # this a dark stretch of a well-lit clip reads as soft.
        detail = sig.sharp / np.maximum(sig.contrast ** 2, 1e-6)
        usual = float(np.median(detail[lit]))
        if normal > 1e-7:
            soft = (sig.sharp < th.blur_ratio * normal) & lit
            if usual > 0:
                soft &= detail < max(th.blur_ratio, 0.5) * usual
            for a, b in _runs(soft):
                if b - a + 1 >= th.blur_frames:
                    share = float(sig.sharp[a:b + 1].mean()) / normal
                    add("blur", WARN, a, b,
                        f"Soft for {span(a, b)}: {share * 100:.0f}% of the "
                        "clip's usual sharpness.")

    # scene changes inside what should be one shot
    if th.flag_scene_changes:
        for c in cuts:
            if black[c] or black[c - 1] or flick[c] or flick[c - 1]:
                continue                 # already reported for what it is
            add("scene-change", WARN, c, c,
                "The picture changes abruptly here, like a cut.")

    # timestamps
    if n > 1:
        gaps = np.diff(sig.times)
        # the usual spacing, taken from the frames themselves: a file's
        # average rate is dragged down by the very gap being looked for
        nominal = float(np.median(gaps)) if gaps.size else step
        if nominal <= 0:
            nominal = step
        back = np.flatnonzero(gaps <= 0)
        for i in back[:20]:
            add("timestamp", WARN, int(i) + 1, int(i) + 1,
                "This frame's timestamp is not later than the one before.")
        if nominal > 0:
            for i in np.flatnonzero(gaps > 1.6 * nominal)[:20]:
                missing = int(round(float(gaps[i]) / nominal)) - 1
                add("timestamp", WARN, int(i), int(i) + 1,
                    f"Gap in the timestamps: about {missing} frame(s) "
                    "missing.")
            good = gaps[(gaps > 0) & (gaps <= 1.6 * nominal)]
            if good.size > 4 and float(good.std()) > 0.1 * nominal:
                add("timestamp", NOTE, 0, n - 1,
                    "Frame spacing is uneven (variable frame rate). Some "
                    "editors and models assume a constant rate.")

    # audio
    if info is not None:
        if not info.has_audio:
            if th.expect_audio:
                add("audio", WARN, 0, n - 1, "There is no audio stream.")
        else:
            if audio_peak is not None and audio_peak < th.silence_level:
                add("audio", WARN, 0, n - 1,
                    "The audio stream is silent from start to finish.")
            if info.audio_duration > 0 and info.duration > 0:
                drift = info.audio_duration - info.duration
                if abs(drift) > max(th.av_drift, 2 * step):
                    which = "longer" if drift > 0 else "shorter"
                    add("audio", WARN, 0, n - 1,
                        f"Audio is {abs(drift):.2f} s {which} than the "
                        "picture.")

    out.sort(key=lambda f: (f.start_frame, f.kind))
    return out


def warnings(findings: list[Finding]) -> int:
    return sum(1 for f in findings if f.level == WARN)


def report(findings: list[Finding], info: VideoInfo | None = None,
           frames: int = 0) -> str:
    lines = []
    if info is not None:
        audio = (f"{info.audio_codec} {info.audio_rate} Hz"
                 if info.has_audio else "no audio")
        lines.append(
            f"{info.width}x{info.height}  {info.fps:.3f} fps  "
            f"{frames or info.frames} frames  {info.duration:.2f} s  "
            f"{info.codec}  {audio}")
    w = warnings(findings)
    if not findings:
        lines.append("No problems found by these checks.")
    else:
        notes = len(findings) - w
        lines.append(f"{w} warning(s), {notes} note(s).")
        for f in findings:
            where = (f"frame {f.start_frame}" if f.start_frame == f.end_frame
                     else f"frames {f.start_frame}-{f.end_frame}")
            lines.append(f"[{f.level}] {timecode(f.start_time)}  {where}  "
                         f"{f.kind}: {f.detail}")
    lines.append("These are measurements, not a verdict on the shot.")
    return "\n".join(lines)


def score(findings: list[Finding]) -> int:
    """0-100 at a glance: 100 minus a fixed cost per finding.

    A way to sort takes, not a grade: each warning costs 12 and each note
    3, whatever it is. Two takes with the same score are not equally good.
    """
    cost = sum(12 if f.level == WARN else 3 for f in findings)
    return max(0, 100 - cost)
