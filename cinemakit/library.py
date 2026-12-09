"""The sound library: CC0 starter sounds, the user's own, and mixing.

Sounds live in two folders: `sounds/` inside this pack (the CC0 starter
set, credited in sounds/CREDITS.md) and, if the user makes it,
`cinemakit_sounds/` in ComfyUI's input folder. A sound is named by an id
like "starter/weather/thunder_01.wav"; an id is only ever resolved inside
those two folders.

Placing a sound on a take is a "cue": which sound, when, how loud. Cues
are mixed into a copy of the take's sound. The take's file is only read.
"""
from __future__ import annotations

import json
import os

import av
import numpy as np

KINDS = (".wav", ".flac", ".ogg", ".mp3", ".m4a")
RATE = 48000
MAX_CUES = 64
CEILING = 0.85


def starter_folder() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "sounds")


def folders(user_folder: str = "") -> dict:
    return {"starter": starter_folder(), "yours": user_folder}


def resolve(sound_id, roots: dict) -> str | None:
    """The file an id names, or None. Never a path outside the roots."""
    if not isinstance(sound_id, str) or "/" not in sound_id:
        return None
    where, rel = sound_id.split("/", 1)
    root = roots.get(where) or ""
    if not root or not rel or "\\" in rel or rel.startswith("/"):
        return None
    if any(part in ("", ".", "..") for part in rel.split("/")):
        return None
    root = os.path.realpath(root)
    full = os.path.realpath(os.path.join(root, *rel.split("/")))
    try:
        inside = os.path.commonpath([full, root]) == root
    except ValueError:                  # another drive
        inside = False
    if not inside or not os.path.isfile(full) \
            or not full.lower().endswith(KINDS):
        return None
    return full


_lengths: dict = {}


def seconds(path: str) -> float:
    key = (path, os.path.getmtime(path))
    if key not in _lengths:
        try:
            with av.open(path, mode="r") as box:
                a = box.streams.audio[0]
                length = float(a.duration * a.time_base) if a.duration \
                    else float(box.duration or 0) / av.time_base
        except Exception:
            length = 0.0
        _lengths[key] = round(max(length, 0.0), 3)
    return _lengths[key]


_shapes: dict = {}


def shape(path: str, bars: int = 40) -> list:
    """The outline of a sound for its row in the panel: `bars` loudness
    values, 0..1, the loudest being 1."""
    key = (path, os.path.getmtime(path), bars)
    if key not in _shapes:
        try:
            data = np.abs(load(path, 8000)).max(axis=0)
            parts = np.array_split(data, bars) if data.size >= bars else []
            peaks = np.array([float(p.max()) for p in parts])
            top = float(peaks.max()) if len(peaks) else 0.0
            _shapes[key] = [round(float(v) / top, 2) for v in peaks]                 if top > 0 else []
        except Exception:
            _shapes[key] = []
    return _shapes[key]


def listing(roots: dict) -> list[dict]:
    """Every sound, sorted: starter first, then the user's, by folder."""
    out = []
    for where in ("starter", "yours"):
        root = roots.get(where) or ""
        if not root or not os.path.isdir(root):
            continue
        for folder, _, names in os.walk(root):
            for name in sorted(names):
                if not name.lower().endswith(KINDS):
                    continue
                rel = os.path.relpath(os.path.join(folder, name),
                                      root).replace(os.sep, "/")
                group = rel.split("/")[0] if "/" in rel else "other"
                length = seconds(os.path.join(folder, name))
                if length <= 0:
                    continue
                out.append({
                    "id": f"{where}/{rel}", "where": where, "group": group,
                    "name": os.path.splitext(name)[0].replace("_", " "),
                    "seconds": length,
                    "wave": shape(os.path.join(folder, name))})
    return sorted(out, key=lambda s: (s["where"] != "starter", s["group"],
                                      s["name"]))


def parse_cues(text) -> list[dict]:
    """The stored cues, checked: [{"id", "at", "gain", "length"}, ...].
    A length of 0 means the whole sound."""
    if not isinstance(text, str) or not text.strip():
        return []
    try:
        data = json.loads(text)
        out = []
        for cue in list(data)[:MAX_CUES]:
            out.append({"id": str(cue["id"]),
                        "at": min(max(float(cue.get("at", 0.0)), 0.0), 36000.0),
                        "gain": min(max(float(cue.get("gain", 1.0)), 0.0), 2.0),
                        "length": min(max(float(cue.get("length") or 0.0),
                                          0.0), 36000.0)})
        return out
    except (ValueError, TypeError, KeyError):
        return []


def track_of(sound_id: str) -> str:
    """Which mixer track a sound belongs to: its folder in the library."""
    parts = str(sound_id).split("/")
    return parts[1] if len(parts) > 2 else "other"


def parse_mix(text) -> dict:
    """The mixer's settings, checked: the take's own level, a level and a
    duck switch per track, and how far ducking turns a track down."""
    mix = {"take": 1.0, "duck": 0.6, "tracks": {}}
    if not isinstance(text, str) or not text.strip():
        return mix
    try:
        data = json.loads(text)
        mix["take"] = min(max(float(data.get("take", 1.0)), 0.0), 2.0)
        mix["duck"] = min(max(float(data.get("duck", 0.6)), 0.0), 1.0)
        for name, t in list(dict(data.get("tracks") or {}).items())[:32]:
            mix["tracks"][str(name)] = {
                "level": min(max(float(t.get("level", 1.0)), 0.0), 2.0),
                "duck": bool(t.get("duck", False))}
    except (ValueError, TypeError, AttributeError):
        return {"take": 1.0, "duck": 0.6, "tracks": {}}
    return mix


def duck_curve(voice: np.ndarray, amount: float, rate: int = RATE) -> np.ndarray:
    """A gain for every sample: 1 where `voice` is quiet, 1 - amount where
    it is loud, easing down quickly and back up slowly, the way a mixer
    rides music under speech."""
    n = voice.shape[1]
    if n == 0 or amount <= 0:
        return np.ones(n, np.float32)
    hop = max(rate // 50, 1)                    # 20 ms steps
    mono = np.abs(voice).max(axis=0)
    steps = int(np.ceil(n / hop))
    level = np.sqrt(np.add.reduceat(mono.astype(np.float64) ** 2,
                                    np.arange(0, n, hop)) / hop)
    floor = max(0.02, 0.25 * float(np.percentile(level, 95)))
    loud = level > floor
    held = loud.copy()                          # hold through short gaps
    for k in range(1, 16):                      # 0.3 s
        held[k:] |= loud[:-k]
    down = np.zeros(steps)
    state = 0.0
    for i in range(steps):
        want = 1.0 if held[i] else 0.0
        state += (want - state) * (0.45 if want > state else 0.08)
        down[i] = state
    curve = np.interp(np.arange(n), np.arange(steps) * hop + hop / 2, down)
    return (1.0 - float(amount) * curve).astype(np.float32)


def load(path: str, rate: int = RATE, start: float = 0.0,
         duration: float = 0.0) -> np.ndarray:
    """A sound file as 2 x n float samples at `rate`."""
    parts = []
    with av.open(path, mode="r") as box:
        if not box.streams.audio:
            return np.zeros((2, 0), np.float32)
        stream = box.streams.audio[0]
        # a mono sound goes to both sides at full level, as a player plays
        # it; converting it to stereo in the resampler would turn it down
        mono = (getattr(stream.codec_context, "channels", 2) or 2) == 1
        width = 1 if mono else 2
        fit = av.AudioResampler(format="s16",
                                layout="mono" if mono else "stereo", rate=rate)
        for frame in box.decode(stream):
            for part in fit.resample(frame):
                parts.append(part.to_ndarray().reshape(-1, width))
        for part in fit.resample(None):
            parts.append(part.to_ndarray().reshape(-1, width))
    if not parts:
        return np.zeros((2, 0), np.float32)
    data = np.concatenate(parts).T.astype(np.float32) / 32768.0
    if mono:
        data = np.repeat(data, 2, axis=0)
    a = int(round(start * rate))
    b = a + int(round(duration * rate)) if duration > 0 else data.shape[1]
    return data[:, a:b]


def fit_rate(samples: np.ndarray, rate: int, to_rate: int = RATE) -> np.ndarray:
    """Any channels x n float samples as 2 x m at `to_rate`."""
    data = np.asarray(samples, dtype=np.float32)
    if data.ndim == 1:
        data = data[None, :]
    data = data[:2] if data.shape[0] >= 2 else np.repeat(data, 2, axis=0)
    if int(rate) == int(to_rate) or data.shape[1] == 0:
        return data
    fit = av.AudioResampler(format="s16", layout="stereo", rate=to_rate)
    frame = av.AudioFrame.from_ndarray(
        np.ascontiguousarray(np.clip(data, -1, 1).T.reshape(1, -1) * 32767.0
                             ).astype(np.int16), format="s16", layout="stereo")
    frame.sample_rate = int(rate)
    parts = [p.to_ndarray().reshape(-1, 2) for p in fit.resample(frame)]
    parts += [p.to_ndarray().reshape(-1, 2) for p in fit.resample(None)]
    return np.concatenate(parts).T.astype(np.float32) / 32768.0


def add(bed: np.ndarray, sound: np.ndarray, at: float, gain: float = 1.0,
        rate: int = RATE, curve: np.ndarray | None = None) -> None:
    """Mix `sound` into `bed` starting `at` seconds in. What runs past
    the end of the bed, or starts before it, is dropped. `curve` is a
    gain per sample of the bed (ducking)."""
    a = int(round(at * rate))
    if a < 0:
        sound, a = sound[:, -a:], 0
    room = bed.shape[1] - a
    if room <= 0 or sound.shape[1] == 0:
        return
    piece = sound[:, :room]
    if curve is not None:
        piece = piece * curve[a:a + piece.shape[1]]
    bed[:, a:a + piece.shape[1]] += piece * float(gain)


def shorten(sound: np.ndarray, length: float, rate: int = RATE) -> np.ndarray:
    """The first `length` seconds of a sound, eased out over its last
    hundredth of a second so the cut does not click. 0 keeps it whole."""
    n = int(round(length * rate))
    if n <= 0 or n >= sound.shape[1]:
        return sound
    piece = sound[:, :n].copy()
    ease = min(int(rate * 0.01), n)
    piece[:, n - ease:] *= np.linspace(1.0, 0.0, ease, dtype=np.float32)
    return piece


def finish(bed: np.ndarray) -> np.ndarray:
    """Keep the mix from clipping: turn the whole thing down if it peaks
    near full scale, rather than flattening the peaks. The ceiling is
    about 1.4 dB under full scale because AAC encoding overshoots a
    little; at 0.98 an exported file decoded above 1.0."""
    peak = float(np.abs(bed).max()) if bed.size else 0.0
    return bed / peak * CEILING if peak > CEILING else bed


def encoded_peak(bed: np.ndarray, rate: int, bit_rate: int = 256000) -> float:
    """The loudest sample after AAC encoding and decoding. Sharp sounds
    come back louder than they went in; a gunshot gained a third."""
    import io
    box = io.BytesIO()
    channels = 1 if bed.shape[0] == 1 else 2
    layout = "mono" if channels == 1 else "stereo"
    with av.open(box, mode="w", format="adts") as out:
        stream = out.add_stream("aac", rate=int(rate))
        stream.layout = layout
        stream.bit_rate = bit_rate if channels == 2 else 160000
        data = np.ascontiguousarray(bed[:channels], dtype=np.float32)
        for start in range(0, data.shape[1], 1024):
            frame = av.AudioFrame.from_ndarray(
                np.ascontiguousarray(data[:, start:start + 1024]),
                format="fltp", layout=layout)
            frame.sample_rate = int(rate)
            frame.pts = start
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    box.seek(0)
    peak = 0.0
    with av.open(box, mode="r", format="aac") as back:
        for frame in back.decode(audio=0):
            block = frame.to_ndarray()
            if block.size:
                peak = max(peak, float(np.abs(block).max()))
    return peak


def fit_encoded(bed: np.ndarray, rate: int) -> np.ndarray:
    """Turn the mix down just enough that the encoded file does not
    clip. Quiet mixes come back unchanged."""
    if not bed.size:
        return bed
    try:
        peak = encoded_peak(bed, rate)
    except Exception:
        return bed                      # measuring is a nicety, not a need
    return bed * (0.94 / peak) if peak > 0.97 else bed
