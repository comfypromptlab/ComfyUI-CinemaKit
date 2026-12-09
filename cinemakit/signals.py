"""One pass over a clip that measures every frame.

The Quality Inspector and the Scene Detector both read these numbers, so a
clip is decoded once however many checks run on it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import media

BINS = 16


@dataclass
class Signals:
    times: np.ndarray       # seconds, the file's own timestamps
    luma: np.ndarray        # mean brightness 0..1
    contrast: np.ndarray    # brightness spread (std) 0..1
    sharp: np.ndarray       # edge energy; higher is sharper
    motion: np.ndarray      # mean change from the frame before, 0..1; [0] = 0
    hist: np.ndarray        # colour histogram distance from the frame before, 0..1
    fps: float
    size: tuple[int, int]   # analysis size (w, h)
    hists: np.ndarray | None = None   # each frame's colour histogram

    def __len__(self) -> int:
        return len(self.times)


def _gray(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587
            + rgb[..., 2] * 0.114).astype(np.float32) / 255.0


def _sharpness(gray: np.ndarray) -> float:
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = (gray[1:-1, :-2] + gray[1:-1, 2:] + gray[:-2, 1:-1]
           + gray[2:, 1:-1] - 4.0 * gray[1:-1, 1:-1])
    return float(lap.var())


def _histogram(rgb: np.ndarray) -> np.ndarray:
    parts = [np.bincount(rgb[..., c].ravel() >> 4, minlength=BINS)
             for c in range(3)]
    h = np.concatenate(parts).astype(np.float32)
    return h / max(float(h.sum()), 1.0)


def measure(source, fps: float, width: int = 320, start: float = 0.0,
            duration: float = 0.0, should_stop=None, on_frame=None) -> Signals:
    times, luma, contrast, sharp, motion, hist = [], [], [], [], [], []
    kept = []
    prev_gray = prev_hist = None
    size = (0, 0)
    for index, t, rgb in media.iter_frames(source, width, start, duration,
                                           should_stop=should_stop):
        gray = _gray(rgb)
        h = _histogram(rgb)
        size = (rgb.shape[1], rgb.shape[0])
        times.append(t)
        kept.append(h)
        luma.append(float(gray.mean()))
        contrast.append(float(gray.std()))
        sharp.append(_sharpness(gray))
        if prev_gray is None or prev_gray.shape != gray.shape:
            motion.append(0.0)
            hist.append(0.0)
        else:
            motion.append(float(np.abs(gray - prev_gray).mean()))
            hist.append(float(np.abs(h - prev_hist).sum()) / 2.0)
        prev_gray, prev_hist = gray, h
        if on_frame is not None:
            on_frame(index)
    f = np.asarray
    return Signals(f(times, dtype=np.float64), f(luma), f(contrast), f(sharp),
                   f(motion), f(hist), float(fps), size,
                   np.stack(kept) if kept else np.zeros((0, 3 * BINS),
                                                        np.float32))
