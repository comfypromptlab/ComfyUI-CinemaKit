"""Synthetic clips with known defects at known frames. Built with PyAV."""
from __future__ import annotations

from fractions import Fraction

import av
import numpy as np

W, H = 320, 180


def texture(seed: int, tint=(1.0, 1.0, 1.0)) -> np.ndarray:
    """A wide textured strip; sliding a window along it gives motion."""
    rng = np.random.default_rng(seed)
    small = rng.integers(40, 220, size=(H // 6, (W * 3) // 6, 3))
    big = np.kron(small, np.ones((6, 6, 1)))
    return np.clip(big * np.asarray(tint), 0, 255).astype(np.uint8)


def moving(count: int, seed: int = 1, tint=(1.0, 1.0, 1.0), speed: int = 4):
    strip = texture(seed, tint)
    return [strip[:, i * speed:i * speed + W].copy() for i in range(count)]


def blurred(frame: np.ndarray, k: int = 9) -> np.ndarray:
    f = frame.astype(np.float32)
    pad = k // 2
    p = np.pad(f, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    out = np.zeros_like(f)
    for dy in range(k):
        for dx in range(k):
            out += p[dy:dy + H, dx:dx + W]
    return (out / (k * k)).astype(np.uint8)


def write(path, frames, fps=24, audio=None, pts=None, audio_seconds=None):
    """audio: None, "tone" or "silent". pts: explicit frame times in seconds."""
    tb = Fraction(1, fps * 1000)
    with av.open(str(path), mode="w") as box:
        v = box.add_stream("libx264", rate=Fraction(fps))
        v.width, v.height = frames[0].shape[1], frames[0].shape[0]
        v.pix_fmt = "yuv420p"
        v.options = {"crf": "12", "preset": "ultrafast", "bf": "0"}
        v.codec_context.time_base = tb
        a = None
        if audio:
            a = box.add_stream("aac", rate=44100)
            a.layout = "mono"
        for i, rgb in enumerate(frames):
            f = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            f.pts = int(round(pts[i] * fps * 1000)) if pts is not None                 else i * 1000
            f.time_base = tb
            for p in v.encode(f):
                box.mux(p)
        for p in v.encode():
            box.mux(p)
        if a is not None:
            seconds = audio_seconds or len(frames) / fps
            n = int(seconds * 44100)
            t = np.arange(n) / 44100.0
            wave = (0.3 * np.sin(2 * np.pi * 440 * t)
                    if audio == "tone" else np.zeros(n))
            wave = wave.astype(np.float32).reshape(1, -1)
            for s in range(0, n, 1024):
                chunk = np.ascontiguousarray(wave[:, s:s + 1024])
                af = av.AudioFrame.from_ndarray(chunk, format="fltp",
                                                layout="mono")
                af.sample_rate = 44100
                af.pts = s
                for p in a.encode(af):
                    box.mux(p)
            for p in a.encode():
                box.mux(p)
    return str(path)
