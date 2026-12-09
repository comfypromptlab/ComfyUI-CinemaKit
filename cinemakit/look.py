"""Exposure, gamma and added sound, applied to a copy of a take.

The review player shows these two controls as a view. When the user saves
them to the output, this writes a new graded file. The original is only
read. The arithmetic is the same as the player's, so the output looks
like what was on screen: brightness times 2^exposure, clipped at white,
then raised to 1/gamma.
"""
from __future__ import annotations

import av
import numpy as np


def neutral(exposure: float, gamma: float) -> bool:
    return abs(float(exposure)) < 1e-6 and abs(float(gamma) - 1.0) < 1e-6


def table(exposure: float, gamma: float) -> np.ndarray:
    """What each 8-bit value becomes."""
    gamma = min(max(float(gamma), 0.1), 10.0)
    x = np.arange(256, dtype=np.float64) / 255.0
    x = np.clip(x * (2.0 ** float(exposure)), 0.0, 1.0)
    return np.round((x ** (1.0 / gamma)) * 255.0).astype(np.uint8)


def write_copy(source, path: str, exposure: float = 0.0, gamma: float = 1.0,
               sound=None, sound_rate: int = 0, sound_at: float = 0.0,
               should_stop=None, on_frame=None) -> int:
    """Write `source` to `path` as a new file.

    With a look (exposure/gamma not neutral) every frame is graded and
    re-encoded; otherwise the picture is copied as it is. With `sound`
    (float samples, channels x n, at `sound_rate`) the take's own sound is
    replaced by it, starting `sound_at` seconds in and cut off where the
    picture ends; otherwise the take's sound is copied as it is.
    Returns the number of video frames written.
    """
    grade = not neutral(exposure, gamma)
    lut = table(exposure, gamma)
    count = 0
    with av.open(source, mode="r") as src, av.open(path, mode="w") as dst:
        if not src.streams.video:
            raise ValueError("This file has no video stream.")
        v = src.streams.video[0]
        v.thread_type = "AUTO"
        if grade:
            rate = v.average_rate or v.guessed_rate or 24
            out = dst.add_stream("libx264", rate=rate)
            w, h = v.codec_context.width, v.codec_context.height
            out.width, out.height = w, h
            out.pix_fmt = "yuv420p" if w % 2 == 0 and h % 2 == 0 else "yuv444p"
            out.options = {"crf": "14", "preset": "medium"}
            out.codec_context.time_base = v.time_base
        else:
            out = dst.add_stream_from_template(v)
        old = src.streams.audio[0] if src.streams.audio else None
        old_out = new_out = None
        if sound is not None:
            old = None
            channels = 1 if sound.shape[0] == 1 else 2
            new_out = dst.add_stream("aac", rate=int(sound_rate))
            new_out.layout = "mono" if channels == 1 else "stereo"
            # the encoder's default rate smears sharp sounds (a gunshot
            # decoded 30% over its level); this keeps them in shape
            new_out.bit_rate = 256000 if channels == 2 else 160000
        elif old is not None:
            try:
                old_out = dst.add_stream_from_template(old)
            except Exception:           # a codec MP4 cannot carry: no sound
                old = None
        last = 0.0
        for packet in src.demux(*([v] + ([old] if old is not None else []))):
            if should_stop is not None and should_stop():
                break
            if old is not None and packet.stream is old:
                if packet.dts is not None:
                    packet.stream = old_out
                    dst.mux(packet)
                continue
            if packet.pts is not None:
                end = float((packet.pts + (packet.duration or 0))
                            * v.time_base)
                last = max(last, end)
            if not grade:
                if packet.dts is not None:
                    packet.stream = out
                    dst.mux(packet)
                    count += 1
                    if on_frame is not None:
                        on_frame(count)
                continue
            for frame in packet.decode():
                rgb = lut[frame.to_ndarray(format="rgb24")]
                new = av.VideoFrame.from_ndarray(rgb, format="rgb24")
                new.pts = frame.pts
                new.time_base = frame.time_base
                for p in out.encode(new):
                    dst.mux(p)
                count += 1
                if on_frame is not None:
                    on_frame(count)
        if grade:
            for p in out.encode(None):
                dst.mux(p)
        if new_out is not None:
            rate = int(sound_rate)
            room = max(int((last - sound_at) * rate), 0) if last > 0 else None
            data = np.ascontiguousarray(
                sound[:2, :room] if room is not None else sound[:2],
                dtype=np.float32)
            if room is not None and sound.shape[1] > room > 0:
                # cut off where the picture ends: ease the last 20 ms out,
                # or the cut is a click that also overshoots when encoded
                n = min(int(rate * 0.02), data.shape[1])
                data = data.copy()
                data[:, -n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
            start = int(round(sound_at * rate))
            for a in range(0, data.shape[1], 1024):
                block = np.ascontiguousarray(data[:, a:a + 1024])
                frame = av.AudioFrame.from_ndarray(
                    block, format="fltp",
                    layout="mono" if data.shape[0] == 1 else "stereo")
                frame.sample_rate = rate
                frame.pts = start + a
                for p in new_out.encode(frame):
                    dst.mux(p)
            for p in new_out.encode(None):
                dst.mux(p)
    return count


def write_graded(source, path: str, exposure: float, gamma: float,
                 should_stop=None, on_frame=None) -> int:
    return write_copy(source, path, exposure, gamma,
                      should_stop=should_stop, on_frame=on_frame)


def write_wav(samples: np.ndarray, rate: int, path: str) -> float:
    """Float samples (channels x n) to a 16-bit WAV. Returns its seconds."""
    import wave
    data = np.clip(np.asarray(samples, dtype=np.float32)[:2], -1.0, 1.0)
    pcm = (data.T * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as out:
        out.setnchannels(pcm.shape[1])
        out.setsampwidth(2)
        out.setframerate(int(rate))
        out.writeframes(np.ascontiguousarray(pcm).tobytes())
    return pcm.shape[0] / float(rate)


def envelope(samples: np.ndarray, buckets: int = 300) -> list[float]:
    mono = np.abs(np.asarray(samples, dtype=np.float32)).max(axis=0)
    if mono.size == 0:
        return []
    edges = np.linspace(0, mono.size, buckets + 1).astype(int)
    return [round(float(min(mono[a:max(b, a + 1)].max(), 1.0)), 3)
            for a, b in zip(edges[:-1], edges[1:])]
