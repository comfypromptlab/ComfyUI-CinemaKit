"""Finding where shots change, from the per-frame measurements. No model.

A hard cut is a frame whose picture differs sharply from the one before it
AND stands well clear of the change around it, so fast action inside one
shot is not mistaken for a cut.

Gradual transitions are found two ways. A fade through black is a black
stretch with different pictures on either side; the new shot starts in the
middle of the black. A dissolve is a short stretch of steady change with a
settled picture before it, a settled and different picture after it.

The adaptive comparison against neighbouring frames and the placing of a
fade's cut inside the black follow ideas from PySceneDetect (BSD 3-Clause,
Brandon Castellano). No code was copied; see THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from .signals import Signals


@dataclass
class Scene:
    index: int
    start_frame: int
    end_frame: int          # exclusive
    start_time: float
    end_time: float
    opens_with: str = ""    # cut, dissolve or fade; "" for the first shot

    @property
    def frames(self) -> int:
        return self.end_frame - self.start_frame

    def as_dict(self) -> dict:
        d = asdict(self)
        d["frames"] = self.frames
        d["duration"] = round(self.end_time - self.start_time, 4)
        return d


def cut_score(sig: Signals) -> np.ndarray:
    """0..1 per frame: how much like a cut the step into this frame looks."""
    return 0.6 * sig.hist + 0.4 * np.minimum(sig.motion / 0.25, 1.0)


def threshold(sensitivity: float) -> float:
    s = min(max(float(sensitivity), 0.0), 1.0)
    return 0.55 - 0.40 * s


BLACK = 0.06


def _runs(mask) -> list[tuple[int, int]]:
    out, start = [], None
    for i, on in enumerate(mask):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def _black_spans(sig: Signals) -> list[tuple[int, int, int, int]]:
    """Each black stretch as (lo, a, b, hi): black is frames a..b-1, lo is
    the last settled frame before the picture started darkening and hi the
    first settled frame after it came back."""
    n = len(sig)
    out = []
    for a, b in _runs(sig.luma < BLACK):
        lo = max(a - 1, 0)
        while lo > 0 and a - lo < 60 and sig.luma[lo - 1] > sig.luma[lo] + 0.004:
            lo -= 1
        hi = min(b, n - 1)
        while hi < n - 1 and hi - b < 60 and sig.luma[hi + 1] > sig.luma[hi] + 0.004:
            hi += 1
        out.append((lo, a, b, hi))
    return out


def _in_a_ramp(spans, i: int) -> bool:
    """True when frame i sits inside a fade's ramp. The picture collapses
    toward black there, which looks like a cut and is not one."""
    for lo, a, b, hi in spans:
        if a - 1 - lo >= 2 and lo + 1 < i <= a:
            return True
        if hi - b >= 2 and b <= i < hi:
            return True
    return False


def find_cuts(sig: Signals, sensitivity: float = 0.5,
              min_scene_frames: int = 8) -> list[int]:
    """Frame numbers where a new shot starts (never 0)."""
    n = len(sig)
    if n < 3:
        return []
    score = cut_score(sig)
    level = threshold(sensitivity)
    gap = max(int(min_scene_frames), 1)
    cuts: list[int] = []
    spans = _black_spans(sig)
    def stands_out(series, i):
        lo, hi = max(1, i - 10), min(n, i + 11)
        around = np.delete(series[lo:hi], i - lo)
        return (around.size == 0
                or series[i] >= 3.0 * float(np.median(around)) + 0.02)

    for i in np.argsort(-score):                 # strongest first
        i = int(i)
        if score[i] < level:
            break
        if i == 0 or _in_a_ramp(spans, i):
            continue
        # busy action raises every frame's change; a cut stands clear of it
        if not (stands_out(sig.hist, i) or stands_out(sig.motion, i)):
            continue
        # two big changes back to back are a one-frame flash, not a cut
        if (i + 1 < n and score[i + 1] >= level) or score[i - 1] >= level:
            continue
        if any(abs(i - c) < gap for c in cuts):
            continue
        if i < gap or n - i < gap:               # would leave a runt at an end
            continue
        cuts.append(i)
    return sorted(cuts)


@dataclass
class Transition:
    frame: int              # the first frame of the new shot
    kind: str               # "cut", "dissolve" or "fade"
    start_frame: int        # where the change begins
    end_frame: int          # exclusive


def _apart(sig: Signals, a: int, b: int) -> float:
    """0..1: how different the colours of frames a and b are."""
    return float(np.abs(sig.hists[a] - sig.hists[b]).sum()) / 2.0


def find_fades(sig: Signals) -> list[Transition]:
    """Black stretches inside the clip with a different picture each side."""
    n = len(sig)
    out = []
    if sig.hists is None or n < 8:
        return out
    for lo, a, b, hi in _black_spans(sig):
        if a == 0 or b >= n:
            continue                    # the clip starts or ends in black
        if sig.luma[lo] < 2 * BLACK or sig.luma[hi] < 2 * BLACK:
            continue
        if _apart(sig, lo, hi) < 0.15:
            continue                    # the same shot dips to black and returns
        out.append(Transition((a + b) // 2, "fade", lo + 1, hi))
    return out


def find_dissolves(sig: Signals, sensitivity: float = 0.5) -> list[Transition]:
    """Short runs of steady change between two settled, different pictures."""
    n = len(sig)
    out = []
    if sig.hists is None or n < 16:
        return out
    s = min(max(float(sensitivity), 0.0), 1.0)
    step = sig.hist
    level = max(2.5 * float(np.median(step[1:])), 0.012)
    hot = step > level
    for i in range(1, n - 1):           # one calm frame does not end a run
        if not hot[i] and hot[i - 1] and hot[i + 1]:
            hot[i] = True
    longest = max(int(2.5 * sig.fps), 12)
    need = 0.40 - 0.20 * s
    for a, b in _runs(hot):
        if not 4 <= b - a <= longest:
            continue
        side = min(max(b - a, 4), 12)
        if a - 1 - side < 0 or b + side >= n:
            continue                    # no settled picture to compare with
        if sig.luma[a - 1] < BLACK or sig.luma[b] < BLACK:
            continue                    # that is a fade, found separately
        span = _apart(sig, a - 1, b)
        if span < need:
            continue
        if max(_apart(sig, a - 1 - side, a - 1),
               _apart(sig, b, b + side)) > 0.4 * span:
            continue                    # still changing either side: a pan
        if float(step[a:b].max()) > 0.6 * span:
            continue                    # one jump does the work: a cut
        out.append(Transition((a + b) // 2, "dissolve", a, b))
    return out


def find_transitions(sig: Signals, sensitivity: float = 0.5,
                     min_scene_frames: int = 8,
                     gradual: bool = True) -> list[Transition]:
    """Every place a new shot starts, hard cuts first in priority."""
    n = len(sig)
    gap = max(int(min_scene_frames), 1)
    found = [Transition(c, "cut", c, c + 1)
             for c in find_cuts(sig, sensitivity, min_scene_frames)]
    if gradual:
        for t in find_fades(sig) + find_dissolves(sig, sensitivity):
            if t.frame < gap or n - t.frame < gap:
                continue
            if any(abs(t.frame - o.frame) < gap
                   or t.start_frame - 1 <= o.frame <= t.end_frame
                   for o in found):
                continue
            found.append(t)
    return sorted(found, key=lambda t: t.frame)


def _end_time(sig: Signals, last: int) -> float:
    step = 1.0 / sig.fps if sig.fps > 0 else 0.0
    return float(sig.times[last]) + step


def scenes_from_cuts(sig: Signals, cuts: list[int],
                     kinds: dict | None = None) -> list[Scene]:
    n = len(sig)
    if n == 0:
        return []
    kinds = kinds or {}
    edges = [0] + [c for c in cuts if 0 < c < n] + [n]
    return [Scene(k, a, b, float(sig.times[a]), _end_time(sig, b - 1),
                  "" if a == 0 else kinds.get(a, "cut"))
            for k, (a, b) in enumerate(zip(edges[:-1], edges[1:]))]


def detect(sig: Signals, sensitivity: float = 0.5,
           min_scene_frames: int = 8, gradual: bool = True) -> list[Scene]:
    found = find_transitions(sig, sensitivity, min_scene_frames, gradual)
    return scenes_from_cuts(sig, [t.frame for t in found],
                            {t.frame: t.kind for t in found})
