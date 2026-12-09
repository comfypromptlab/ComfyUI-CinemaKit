"""Lining up a piece of audio with a take's own sound.

Both sounds are reduced to how loud they are over time, and the new one is
slid along the take's until the two shapes agree best. That moves the
audio in time and nothing else: no frame is changed, and mouth movement
is not regenerated. With no sound in the take there is nothing to compare
against, and the offset has to be set by hand.
"""
from __future__ import annotations

import wave

import numpy as np

RATE = 200          # loudness values per second: 5 ms steps


def read_wav(path: str) -> tuple[np.ndarray, int]:
    """A 16-bit WAV as (channels x n float array, rate)."""
    with wave.open(path, "rb") as w:
        rate, channels = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data.reshape(-1, channels).T.astype(np.float32) / 32768.0, rate


def loudness(samples: np.ndarray, rate: int) -> np.ndarray:
    mono = np.abs(np.asarray(samples, dtype=np.float32)).max(axis=0)
    block = max(int(rate) // RATE, 1)
    n = mono.size // block
    if n == 0:
        return np.zeros(0, np.float32)
    return np.sqrt(mono[:n * block].reshape(n, block).mean(axis=1))


def line_up(take: np.ndarray, take_rate: int, new: np.ndarray, new_rate: int,
            max_shift: float = 30.0) -> tuple[float, float]:
    """(offset, match). Start `new` `offset` seconds into the take (negative:
    before it) for the best agreement with the take's sound. `match` runs
    from 0 (nothing in common) to 1 (the same sound)."""
    a = loudness(take, take_rate)
    b = loudness(new, new_rate)
    if a.size < 4 or b.size < 4:
        return 0.0, 0.0
    a = a - a.mean()
    b = b - b.mean()
    scale = float(np.linalg.norm(a) * np.linalg.norm(b))
    if scale < 1e-6:
        return 0.0, 0.0             # one of them is flat: silence or a drone
    size = 1 << int(np.ceil(np.log2(a.size + b.size)))
    corr = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)),
                        size)
    reach = int(max_shift * RATE)
    later = min(a.size - 1, reach)              # new starts after the take
    earlier = min(b.size - 1, reach)            # new starts before it
    lags = np.concatenate([np.arange(0, later + 1),
                           np.arange(-earlier, 0)])
    values = np.concatenate([corr[:later + 1], corr[size - earlier:]])
    best = int(np.argmax(values))
    return float(lags[best]) / RATE, float(max(values[best], 0.0) / scale)
