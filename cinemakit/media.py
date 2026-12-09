"""Reading video with PyAV: facts about the file, and small frames in order.

Everything here streams. A clip is never held in memory as a whole; the
analysis works on frames a few hundred pixels wide, one at a time.
"""
from __future__ import annotations

import wave

from dataclasses import dataclass, field, asdict
from fractions import Fraction
from typing import Iterator

import av
import numpy as np


@dataclass
class VideoInfo:
    width: int = 0
    height: int = 0
    fps: float = 0.0
    frames: int = 0                 # as the container reports it; 0 if unknown
    duration: float = 0.0           # seconds
    codec: str = ""
    pixel_format: str = ""
    container: str = ""
    has_audio: bool = False
    audio_codec: str = ""
    audio_rate: int = 0
    audio_channels: int = 0
    audio_duration: float = 0.0
    metadata: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _seconds(value, time_base) -> float:
    if value is None or time_base is None:
        return 0.0
    return float(value * time_base)


def probe(source) -> VideoInfo:
    """Facts from the container and stream headers. Decodes nothing."""
    info = VideoInfo()
    with av.open(source, mode="r") as box:
        if not box.streams.video:
            raise ValueError("This file has no video stream.")
        v = box.streams.video[0]
        ctx = v.codec_context
        info.width, info.height = int(ctx.width or 0), int(ctx.height or 0)
        rate = v.average_rate or v.guessed_rate or v.base_rate
        info.fps = float(rate) if rate else 0.0
        info.frames = int(v.frames or 0)
        info.duration = _seconds(v.duration, v.time_base) or (
            float(box.duration) / av.time_base if box.duration else 0.0)
        info.codec = ctx.name or ""
        info.pixel_format = ctx.pix_fmt or ""
        info.container = (box.format.name or "").split(",")[0]
        info.metadata = {str(k): str(val) for k, val in (box.metadata or {}).items()}
        if box.streams.audio:
            a = box.streams.audio[0]
            info.has_audio = True
            info.audio_codec = a.codec_context.name or ""
            info.audio_rate = int(a.codec_context.sample_rate or 0)
            info.audio_channels = int(a.codec_context.channels or 0)
            info.audio_duration = _seconds(a.duration, a.time_base)
    return info


def _small_size(width: int, height: int, target_width: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return target_width, target_width
    w = min(target_width, width)
    h = max(2, round(height * w / width))
    return w - w % 2 or 2, h - h % 2 or 2


def iter_frames(source, width: int = 320, start: float = 0.0,
                duration: float = 0.0, stride: int = 1,
                should_stop=None) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (index, seconds, rgb uint8 HxWx3) scaled to `width`, in order.

    `start`/`duration` are a trim window in seconds (duration 0 = to the
    end). `index` counts frames inside the window from 0. `seconds` is the
    frame's own timestamp from the file, so a broken timestamp shows up as
    one. `stride` keeps every n-th frame.
    """
    with av.open(source, mode="r") as box:
        if not box.streams.video:
            raise ValueError("This file has no video stream.")
        v = box.streams.video[0]
        v.thread_type = "AUTO"
        size = _small_size(v.codec_context.width, v.codec_context.height, width)
        rate = v.average_rate or v.guessed_rate or v.base_rate or Fraction(24)
        end = start + duration if duration > 0 else None
        index = 0
        seen = 0
        for frame in box.decode(v):
            if should_stop is not None and should_stop():
                return
            t = _seconds(frame.pts, v.time_base) if frame.pts is not None \
                else seen / float(rate)
            seen += 1
            if t < start - 1e-6:
                continue
            if end is not None and t >= end - 1e-6:
                return
            if index % stride == 0:
                yield index, t, frame.to_ndarray(
                    width=size[0], height=size[1], format="rgb24")
            index += 1


def frame_at(source, seconds: float) -> np.ndarray:
    """The full-size frame shown at `seconds` (rgb uint8)."""
    with av.open(source, mode="r") as box:
        v = box.streams.video[0]
        v.thread_type = "AUTO"
        last = None
        try:
            if seconds > 0 and v.time_base:
                box.seek(int(seconds / v.time_base), stream=v, backward=True)
        except Exception:                      # not seekable: decode from 0
            pass
        for frame in box.decode(v):
            last = frame
            t = _seconds(frame.pts, v.time_base)
            if t >= seconds - 1e-6:
                break
        if last is None:
            raise ValueError("No frame could be decoded.")
        return last.to_ndarray(format="rgb24")


def audio_peak(source, start: float = 0.0, duration: float = 0.0,
               should_stop=None) -> float | None:
    """Loudest sample (0..1) in the window, or None when there is no audio."""
    with av.open(source, mode="r") as box:
        if not box.streams.audio:
            return None
        a = box.streams.audio[0]
        end = start + duration if duration > 0 else None
        peak = 0.0
        for frame in box.decode(a):
            if should_stop is not None and should_stop():
                break
            t = _seconds(frame.pts, a.time_base)
            if t < start - 0.05:
                continue
            if end is not None and t >= end:
                break
            data = frame.to_ndarray()
            if data.size == 0:
                continue
            if np.issubdtype(data.dtype, np.integer):
                scale = float(np.iinfo(data.dtype).max)
                level = float(np.abs(data.astype(np.float64)).max()) / scale
            else:
                level = float(np.abs(data).max())
            peak = max(peak, level)
        return min(peak, 1.0)


def audio_envelope(source, start: float = 0.0, duration: float = 0.0,
                   buckets: int = 300, should_stop=None) -> list[float]:
    """Loudness over time as `buckets` values 0..1, for drawing a waveform.

    Empty when there is no audio. Audio is read in passing and never kept.
    """
    with av.open(source, mode="r") as box:
        if not box.streams.audio:
            return []
        a = box.streams.audio[0]
        length = duration if duration > 0 else (
            _seconds(a.duration, a.time_base)
            or (float(box.duration) / av.time_base if box.duration else 0.0))
        length = max(length - (start if duration <= 0 else 0.0), 0.0)
        if length <= 0:
            return []
        out = np.zeros(buckets, dtype=np.float32)
        for frame in box.decode(a):
            if should_stop is not None and should_stop():
                break
            t = _seconds(frame.pts, a.time_base) - start
            if t < -0.05:
                continue
            if t >= length:
                break
            data = frame.to_ndarray()
            if data.size == 0:
                continue
            if np.issubdtype(data.dtype, np.integer):
                level = float(np.abs(data.astype(np.float64)).max())                     / float(np.iinfo(data.dtype).max)
            else:
                level = float(np.abs(data).max())
            k = min(buckets - 1, max(0, int(t / length * buckets)))
            out[k] = max(out[k], min(level, 1.0))
        return [round(float(v), 3) for v in out]


def write_wav(source, path: str, start: float = 0.0, duration: float = 0.0,
              max_rate: int = 48000, should_stop=None) -> float:
    """Copy the clip's sound in the window to a 16-bit WAV for the review
    player. Returns the seconds written; 0.0 (and no file) without audio.

    The WAV starts exactly at `start`: sound that begins late is padded
    with silence and sound that begins early is trimmed, so it lines up
    with the picture.
    """
    with av.open(source, mode="r") as box:
        if not box.streams.audio:
            return 0.0
        a = box.streams.audio[0]
        ctx = a.codec_context
        rate = int(min(ctx.sample_rate or max_rate, max_rate))
        channels = 1 if (getattr(ctx, "channels", 2) or 2) == 1 else 2
        fit = av.AudioResampler(
            format="s16", layout="mono" if channels == 1 else "stereo",
            rate=rate)
        end = start + duration if duration > 0 else None
        wanted = int(duration * rate) if duration > 0 else None
        written = 0
        out = None
        try:
            def put(block: np.ndarray):
                nonlocal written
                if wanted is not None:
                    block = block[:max(wanted - written, 0)]
                if len(block):
                    out.writeframes(np.ascontiguousarray(block).tobytes())
                    written += len(block)

            def pieces(frame):
                for part in fit.resample(frame):
                    yield part.to_ndarray().reshape(-1, channels)

            for frame in box.decode(a):
                if should_stop is not None and should_stop():
                    break
                if frame.pts is None:
                    continue
                t = _seconds(frame.pts, a.time_base)
                length = frame.samples / float(frame.sample_rate or rate)
                if t + length <= start:
                    continue
                if end is not None and t >= end:
                    break
                for block in pieces(frame):
                    if out is None:
                        out = wave.open(path, "wb")
                        out.setnchannels(channels)
                        out.setsampwidth(2)
                        out.setframerate(rate)
                        lead = int(round((t - start) * rate))
                        if lead > 0:
                            put(np.zeros((lead, channels), np.int16))
                        elif lead < 0:
                            block = block[-lead:]
                    put(block)
            if out is not None:
                for block in pieces(None):
                    put(block)
        finally:
            if out is not None:
                out.close()
        return written / float(rate)
