"""CinemaKit nodes for ComfyUI. Free, GPL-3.0. https://comfypromptlab.tech

Every node takes ComfyUI's native VIDEO, so it sits between the built-in
Load Video / Save Video nodes. Nothing here loads a model or calls a
network address. One local route is added for the Take Compare player:
GET /cinemakit/frame returns one full-size frame of a take the node has
just shown. It takes a take id and a frame number, never a file path.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import threading
import uuid
from collections import OrderedDict

import numpy as np
import torch
from PIL import Image

import folder_paths
import comfy.model_management as mm
import comfy.utils

from .cinemakit import (library, look, media, meta, quality, region, rescue,
                        scenes, sheets, signals, sync)

CATEGORY = "CinemaKit"


class _Source:
    """A VIDEO as something PyAV can open again and again."""

    def __init__(self, video):
        self._src = video.get_stream_source()
        window = getattr(video, "get_active_trim_window", None)
        self.start, self.duration = window() if window else (0.0, 0.0)

    def open(self):
        if isinstance(self._src, io.BytesIO):
            self._src.seek(0)
        return self._src

    @property
    def trimmed(self) -> bool:
        return self.start > 0 or self.duration > 0


def _stop() -> bool:
    mm.throw_exception_if_processing_interrupted()
    return False


def _image(rgb: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(rgb).astype(np.float32)
                            / 255.0)[None, ...]


def _measure(src: _Source, info: media.VideoInfo) -> signals.Signals:
    total = info.frames or int(info.duration * info.fps) or 1
    bar = comfy.utils.ProgressBar(total)
    return signals.measure(src.open(), info.fps, 320, src.start, src.duration,
                           should_stop=_stop,
                           on_frame=lambda i: bar.update_absolute(i + 1))


def _thumbs(src: _Source, wanted: set, width: int = 320) -> dict:
    if not wanted:
        return {}
    last, out = max(wanted), {}
    for index, _, rgb in media.iter_frames(src.open(), width, src.start,
                                           src.duration, should_stop=_stop):
        if index in wanted:
            out[index] = rgb
        if index >= last:
            break
    return out


def _preview(rgb: np.ndarray, name: str) -> dict:
    """Save a sheet to ComfyUI's temp folder so the node can show it."""
    folder = folder_paths.get_temp_directory()
    os.makedirs(folder, exist_ok=True)
    filename = f"cinemakit_{name}_{uuid.uuid4().hex[:10]}.png"
    Image.fromarray(rgb).save(os.path.join(folder, filename),
                              compress_level=1)
    return {"filename": filename, "subfolder": "", "type": "temp"}


def _prune(folder: str, keep: int = 12) -> None:
    """Delete preview frames of all but the newest `keep` runs.

    Only files this pack wrote (ck_<run>_<take>_<number>.jpg and
    ck_<run>_<take>_sound.wav in its own temp folder) are touched. Without this, every run of Take Compare
    would add up to 1,200 small files until ComfyUI restarts.
    """
    runs: dict = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        part = name.split("_")
        if len(part) != 4 or part[0] != "ck" \
                or not name.endswith((".jpg", ".wav")):
            continue
        path = os.path.join(folder, name)
        try:
            runs.setdefault(part[1], []).append((os.path.getmtime(path), path))
        except OSError:
            continue
    order = sorted(runs, key=lambda r: max(t for t, _ in runs[r]),
                   reverse=True)
    for run in order[keep:]:
        for _, path in runs[run]:
            try:
                os.remove(path)
            except OSError:
                pass                    # still being read: leave it


# Takes the review player may ask a full-size frame of: the newest few
# only, keyed by an id this module made up. The browser never names a file.
_TAKE_ID = re.compile(r"ck_[0-9a-f]{10}_[1-4]_")
_shown_takes: "OrderedDict[str, tuple]" = OrderedDict()
_decode_lock = threading.Lock()


def _remember(take_id: str, src: _Source, times: list) -> None:
    _shown_takes[take_id] = (src, times)
    while len(_shown_takes) > 16:
        _shown_takes.popitem(last=False)


def full_frame_jpeg(take_id: str, index: int) -> bytes | None:
    """One preview position of a remembered take, at the take's own size."""
    if not _TAKE_ID.fullmatch(take_id or ""):
        return None
    held = _shown_takes.get(take_id)
    if held is None or not held[1]:
        return None
    src, times = held
    index = min(max(int(index), 0), len(times) - 1)
    with _decode_lock:                  # one source may be a shared buffer
        rgb = media.frame_at(src.open(), float(times[index]))
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, format="JPEG", quality=93)
    return out.getvalue()


def _sound_roots() -> dict:
    """The starter sounds in this pack and the user's own folder."""
    return library.folders(os.path.join(folder_paths.get_input_directory(),
                                        "cinemakit_sounds"))


def _add_route() -> bool:
    try:
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except Exception:                   # no server: tests, headless import
        return False

    @routes.get("/cinemakit/frame")
    async def _frame(request):
        try:
            index = int(request.query.get("frame", "0"))
        except ValueError:
            return web.Response(status=400)
        take_id = request.query.get("take", "")
        try:
            data = await asyncio.get_running_loop().run_in_executor(
                None, full_frame_jpeg, take_id, index)
        except Exception:
            return web.Response(status=500)
        if data is None:
            return web.Response(status=404)
        return web.Response(body=data, content_type="image/jpeg",
                            headers={"Cache-Control": "no-store"})

    @routes.get("/cinemakit/sounds")
    async def _sounds(request):
        found = await asyncio.get_running_loop().run_in_executor(
            None, library.listing, _sound_roots())
        return web.json_response({"sounds": found})

    @routes.get("/cinemakit/sound")
    async def _sound(request):
        path = library.resolve(request.query.get("id", ""), _sound_roots())
        if path is None:
            return web.Response(status=404)
        return web.FileResponse(path)
    return True


FULL_FRAMES = _add_route()


class CinemaKitQualityInspector:
    """Measures a clip for defects and says where each one is."""

    CATEGORY = CATEGORY
    FUNCTION = "run"
    OUTPUT_NODE = True
    RETURN_TYPES = ("VIDEO", "STRING", "BOOLEAN", "INT", "IMAGE", "STRING")
    RETURN_NAMES = ("video", "report", "passed", "warnings", "sheet",
                    "findings_json")
    DESCRIPTION = ("Checks a clip for black frames, frozen or repeated "
                   "frames, brightness flicker, soft stretches, cuts inside "
                   "a take, broken timestamps and audio problems. Reports "
                   "each with its time and frame. No model.")

    @classmethod
    def INPUT_TYPES(cls):
        t = quality.Thresholds()
        return {
            "required": {
                "video": ("VIDEO",),
                "flag_scene_changes": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "Report a cut inside the clip. Turn off for "
                               "footage that is meant to have cuts."}),
                "expect_audio": ("BOOLEAN", {
                    "default": False,
                    "tooltip": "Report a clip that has no audio stream."}),
            },
            "optional": {
                "black_level": ("FLOAT", {
                    "default": t.black_level, "min": 0.0, "max": 0.5,
                    "step": 0.01, "advanced": True,
                    "tooltip": "Mean brightness (0-1) below which a frame "
                               "counts as black."}),
                "freeze_frames": ("INT", {
                    "default": t.freeze_frames, "min": 2, "max": 600,
                    "advanced": True,
                    "tooltip": "This many identical frames in a row is a "
                               "freeze; fewer is a stutter."}),
                "flicker_level": ("FLOAT", {
                    "default": t.flicker_level, "min": 0.005, "max": 0.5,
                    "step": 0.005, "advanced": True,
                    "tooltip": "Brightness jump (0-1) that counts as "
                               "flicker when it comes straight back."}),
                "blur_ratio": ("FLOAT", {
                    "default": t.blur_ratio, "min": 0.05, "max": 0.9,
                    "step": 0.05, "advanced": True,
                    "tooltip": "A stretch is soft when its sharpness falls "
                               "below this share of the clip's usual."}),
                "cut_sensitivity": ("FLOAT", {
                    "default": t.cut_sensitivity, "min": 0.0, "max": 1.0,
                    "step": 0.05, "advanced": True}),
            },
        }

    def run(self, video, flag_scene_changes=True, expect_audio=False,
            black_level=0.04, freeze_frames=8, flicker_level=0.04,
            blur_ratio=0.30, cut_sensitivity=0.5):
        src = _Source(video)
        info = media.probe(src.open())
        sig = _measure(src, info)
        peak = media.audio_peak(src.open(), src.start, src.duration,
                                should_stop=_stop) if info.has_audio else None
        if src.trimmed:                 # lengths of a trimmed window differ
            info.audio_duration = 0.0   # by design; do not call it drift
            info.duration = len(sig) / info.fps if info.fps else 0.0
        th = quality.Thresholds(
            black_level=black_level, freeze_frames=freeze_frames,
            flicker_level=flicker_level, blur_ratio=blur_ratio,
            cut_sensitivity=cut_sensitivity,
            flag_scene_changes=flag_scene_changes, expect_audio=expect_audio)
        found = quality.inspect(sig, info, peak, th)
        text = quality.report(found, info, len(sig))
        thumbs = _thumbs(src, {f.start_frame for f in found[:24]})
        sheet = sheets.findings_sheet(found, thumbs)
        warn = quality.warnings(found)
        data = json.dumps({"video": info.as_dict() | {"metadata": {}},
                           "frames": len(sig),
                           "findings": [f.as_dict() for f in found]},
                          indent=2)
        return {"ui": {"images": [_preview(sheet, "quality")],
                       "text": [text]},
                "result": (video, text, warn == 0, warn, _image(sheet), data)}


class CinemaKitSceneDetector:
    """Finds the cuts in a clip and hands back one shot."""

    CATEGORY = CATEGORY
    FUNCTION = "run"
    OUTPUT_NODE = True
    RETURN_TYPES = ("VIDEO", "IMAGE", "IMAGE", "IMAGE", "INT", "STRING")
    RETURN_NAMES = ("shot", "first_frame", "last_frame", "filmstrip",
                    "shot_count", "shots_json")
    DESCRIPTION = ("Finds hard cuts, dissolves and fades through black "
                   "without a model, shows every shot on a filmstrip, and "
                   "outputs the shot you pick with its first and last frame.")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video": ("VIDEO",),
            "shot": ("INT", {
                "default": 1, "min": 1, "max": 9999,
                "tooltip": "Which shot to output, counting from 1. Past the "
                           "last shot, the last one is used."}),
            "sensitivity": ("FLOAT", {
                "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.05,
                "tooltip": "Higher finds subtler cuts and risks false ones."}),
            "min_shot_frames": ("INT", {
                "default": 8, "min": 1, "max": 600,
                "tooltip": "Shots shorter than this are not split off."}),
        }, "optional": {
            "gradual_transitions": ("BOOLEAN", {
                "default": True,
                "tooltip": "Also split at dissolves and at fades through "
                           "black. Off: hard cuts only."}),
        }}

    def run(self, video, shot=1, sensitivity=0.5, min_shot_frames=8,
            gradual_transitions=True):
        src = _Source(video)
        info = media.probe(src.open())
        sig = _measure(src, info)
        found = scenes.detect(sig, sensitivity, min_shot_frames,
                              bool(gradual_transitions))
        if not found:
            raise ValueError("No frames could be read from this video.")
        wanted = set()
        for s in found[:40]:
            wanted |= {s.start_frame, (s.start_frame + s.end_frame - 1) // 2,
                       s.end_frame - 1}
        strip = sheets.filmstrip(found[:40], _thumbs(src, wanted), len(sig))
        pick = found[min(max(int(shot), 1), len(found)) - 1]
        if len(found) == 1:
            clip = video
        else:
            clip = video.as_trimmed(pick.start_time - src.start,
                                    pick.end_time - pick.start_time,
                                    strict_duration=False) or video
        first = media.frame_at(src.open(), float(sig.times[pick.start_frame]))
        last = media.frame_at(src.open(), float(sig.times[pick.end_frame - 1]))
        data = json.dumps({"shots": [s.as_dict() for s in found],
                           "fps": info.fps, "frames": len(sig)}, indent=2)
        return {"ui": {"images": [_preview(strip, "scenes")]},
                "result": (clip, _image(first), _image(last), _image(strip),
                           len(found), data)}


class CinemaKitTakeCompare:
    """Up to four takes, frame-locked, in one player. Pick one; it goes on."""

    CATEGORY = CATEGORY
    FUNCTION = "run"
    OUTPUT_NODE = True
    RETURN_TYPES = ("VIDEO", "INT", "MASK", "IMAGE", "MASK")
    RETURN_NAMES = ("selected", "take_number", "region_mask", "region_frame",
                    "region_mask_per_frame")
    DESCRIPTION = ("Plays two to four takes in exact frame sync: grid, "
                   "side by side, wipe and difference. Shows each take's "
                   "facts and quality warnings on the timeline. The take "
                   "you star is the one this node outputs on the next run.")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "take_1": ("VIDEO",),
                "selected_take": ("INT", {
                    "default": 1, "min": 1, "max": 4,
                    "tooltip": "The take sent to the output. Star a take in "
                               "the player to set it."}),
                "preview_width": ("INT", {
                    "default": 640, "min": 160, "max": 3840, "step": 16,
                    "tooltip": "Width of the frames used for playback. A "
                               "paused frame is shown at the take's full "
                               "size whatever this is. The output video is "
                               "never resized."}),
                "max_frames": ("INT", {
                    "default": 300, "min": 16, "max": 3000,
                    "tooltip": "Longer takes are previewed with evenly "
                               "skipped frames to stay under this."}),
                "inspect": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "Run the Quality Inspector on each take and "
                               "mark what it finds on the timeline."}),
            },
            "optional": {
                "take_2": ("VIDEO",), "take_3": ("VIDEO",),
                "take_4": ("VIDEO",),
                "audio": ("AUDIO", {
                    "tooltip": "Optional sound of your own (a voice, music, "
                               "an effect) to hear against the takes."}),
                "audio_to_output": ("BOOLEAN", {
                    "default": False,
                    "tooltip": "Replace the output video's sound with the "
                               "connected audio. Set by Use on output in "
                               "the player. Off: the take keeps its own "
                               "sound."}),
                "marked_region": ("STRING", {
                    "default": "",
                    "tooltip": "The area circled with Mark area in the "
                               "player, kept here so it is saved with the "
                               "workflow. It becomes region_mask. Nothing "
                               "in the picture is changed by it."}),
                "audio_offset": ("FLOAT", {
                    "default": 0.0, "min": -30.0, "max": 30.0,
                    "step": 0.001,
                    "tooltip": "Seconds into the take at which the "
                               "connected audio starts. Negative starts it "
                               "early. Set by the nudge and Line up buttons "
                               "in the player. This moves the audio only; "
                               "mouth movement is not regenerated."}),
                "output_exposure": ("FLOAT", {
                    "default": 0.0, "min": -4.0, "max": 4.0, "step": 0.1,
                    "tooltip": "Stops of exposure applied to the output. "
                               "Set by Save to output in the player's Color "
                               "row. At 0 with gamma 1 the output is the "
                               "original file, untouched."}),
                "output_gamma": ("FLOAT", {
                    "default": 1.0, "min": 0.4, "max": 2.5, "step": 0.05,
                    "tooltip": "Gamma applied to the output. See "
                               "output_exposure."}),
                "sound_cues": ("STRING", {
                    "default": "",
                    "tooltip": "Sounds placed on the timeline from the "
                               "player's Sounds panel, kept here so they "
                               "are saved with the workflow."}),
                "sounds_to_output": ("BOOLEAN", {
                    "default": False,
                    "tooltip": "Mix the placed sounds into the output "
                               "video's sound. Off: they are only heard in "
                               "the player. The take's file is not "
                               "changed either way."}),
                "sound_mix": ("STRING", {
                    "default": "",
                    "tooltip": "The Sounds mixer's levels and ducking, "
                               "kept here so they are saved with the "
                               "workflow."}),
                "export": ("STRING", {
                    "default": "",
                    "tooltip": "Set by the player's Export video button. "
                               "When it changes, this run also writes the "
                               "output video to ComfyUI's output folder, "
                               "under CinemaKit."}),
            },
            "hidden": {"unique_id": "UNIQUE_ID"},
        }

    # ComfyUI reuses a node's last result when its inputs have not changed.
    # That result points at preview frames in the temp folder, which can be
    # gone by then (pruned, or the folder cleared). _shown remembers one
    # frame of each node's last run; when it is missing, IS_CHANGED returns
    # a new value once, so the node runs again and writes fresh frames.
    _shown: dict = {}
    _exported: dict = {}

    @staticmethod
    def _export(video, take: int) -> str:
        """Write the output video to output/CinemaKit and say where. The
        name is made here, with ComfyUI's own counter; nothing the
        workflow sends can choose the path."""
        out = folder_paths.get_output_directory()
        full, name, counter, sub, _ = folder_paths.get_save_image_path(
            f"CinemaKit/take_{int(take):02d}", out)
        file = f"{name}_{counter:05}_.mp4"
        final = os.path.join(full, file)
        part = os.path.join(full, f".{name}_{counter:05}_.part.mp4")
        try:                    # a failed export never leaves a file that
            video.save_to(part)     # looks finished
            if os.path.exists(final):
                raise FileExistsError(final)
            os.replace(part, final)
        except Exception as e:
            try:
                os.remove(part)
            except OSError:
                pass
            raise RuntimeError(
                "CinemaKit could not export the video to "
                f"{full}: {e}. Nothing was written; the take is "
                "unchanged.") from e
        return os.path.join(sub, file).replace(os.sep, "/")
    _redo: dict = {}

    @classmethod
    def IS_CHANGED(cls, unique_id=None, **_):
        key = str(unique_id)
        frame = cls._shown.get(key)
        if frame and not os.path.exists(frame):
            cls._shown.pop(key, None)
            cls._redo[key] = cls._redo.get(key, 0) + 1
        return cls._redo.get(key, 0)

    def run(self, take_1, selected_take=1, preview_width=640, max_frames=300,
            inspect=True, take_2=None, take_3=None, take_4=None,
            output_exposure=0.0, output_gamma=1.0, audio=None,
            audio_to_output=False, audio_offset=0.0, marked_region="",
            sound_cues="", sounds_to_output=False, sound_mix="",
            export="", unique_id=None):
        takes = [t for t in (take_1, take_2, take_3, take_4) if t is not None]
        numbers = [i + 1 for i, t in enumerate((take_1, take_2, take_3, take_4))
                   if t is not None]
        folder = os.path.join(folder_paths.get_temp_directory(), "cinemakit")
        os.makedirs(folder, exist_ok=True)
        _prune(folder)
        run_id = uuid.uuid4().hex[:10]
        payload = []
        for number, video in zip(numbers, takes):
            src = _Source(video)
            info = media.probe(src.open())
            total = info.frames or int(info.duration * info.fps) or 1
            if src.duration > 0 and info.fps:
                total = int(src.duration * info.fps) or 1
            stride = max(1, -(-total // int(max_frames)))
            prefix = f"ck_{run_id}_{number}_"
            bar = comfy.utils.ProgressBar(total)
            count, size, last_index = 0, (0, 0), 0
            times = []
            for index, t, rgb in media.iter_frames(
                    src.open(), int(preview_width), src.start, src.duration,
                    stride=stride, should_stop=_stop):
                Image.fromarray(rgb).save(
                    os.path.join(folder, f"{prefix}{count:05d}.jpg"),
                    quality=88)
                count += 1
                times.append(t)
                size = (rgb.shape[1], rgb.shape[0])
                last_index = index
                bar.update_absolute(index + 1)
            _remember(prefix, src, times)
            sound = ""
            if info.has_audio:
                sound = f"{prefix}sound.wav"
                if not media.write_wav(src.open(), os.path.join(folder, sound),
                                       src.start, src.duration,
                                       should_stop=_stop):
                    sound = ""
            entry = {
                "take": number, "sound": sound, "full": FULL_FRAMES, "prefix": prefix, "count": count,
                "subfolder": "cinemakit", "type": "temp", "ext": "jpg",
                "stride": stride,
                # every source frame, not only up to the last preview frame
                "frames": max(last_index + 1, total if stride > 1 else 0),
                "fps": info.fps, "width": info.width, "height": info.height,
                "preview": list(size), "codec": info.codec,
                "container": info.container, "audio": info.audio_codec
                if info.has_audio else "",
                "duration": round(max(last_index + 1, total if stride > 1
                                      else 0) / info.fps, 3)
                if info.fps else info.duration,
                "generation": meta.generation(info.metadata),
                "findings": [], "cuts": [], "score": None,
                "inspected": bool(inspect),
                "wave": media.audio_envelope(
                    src.open(), src.start, src.duration, should_stop=_stop)
                if info.has_audio else [],
            }
            if inspect:
                sig = signals.measure(src.open(), info.fps, 320, src.start,
                                      src.duration, should_stop=_stop)
                if src.trimmed:
                    info.audio_duration = 0.0
                peak = max(entry["wave"]) if entry["wave"] else None
                found = quality.inspect(
                    sig, info, peak,
                    quality.Thresholds(flag_scene_changes=False))
                entry["findings"] = [f.as_dict() for f in found]
                entry["cuts"] = scenes.find_cuts(sig)
                entry["score"] = quality.score(found)
            payload.append(entry)
        chosen = int(selected_take) if int(selected_take) in numbers \
            else numbers[0]
        if payload and payload[0]["count"]:
            type(self)._shown[str(unique_id)] = os.path.join(
                folder, f"{payload[0]['prefix']}00000.jpg")
        picked = takes[numbers.index(chosen)]
        area, still, every = self._region(picked, chosen, marked_region)
        graded = [0.0, 1.0]
        samples, rate = self._samples(audio)
        if samples is not None and payload:
            name = f"ck_{run_id}_0_sound.wav"
            seconds = look.write_wav(samples, rate, os.path.join(folder, name))
            payload[0]["added"] = {
                "sound": name, "duration": round(seconds, 3),
                "wave": look.envelope(samples),
                "to_output": bool(audio_to_output)}
            for entry in payload:       # where it would sit on each take
                if not entry["sound"]:
                    continue
                own, own_rate = sync.read_wav(
                    os.path.join(folder, entry["sound"]))
                offset, match = sync.line_up(own, own_rate, samples, rate)
                entry["line_up"] = {"offset": round(offset, 3),
                                    "match": round(match, 3)}
        swap = samples is not None and bool(audio_to_output)
        shift = min(max(float(audio_offset), -30.0), 30.0)
        roots = _sound_roots()
        placed = [(library.resolve(c["id"], roots), c)
                  for c in library.parse_cues(sound_cues)] \
            if sounds_to_output else []
        placed = [(path, c) for path, c in placed if path]
        new_sound, new_rate, new_at = None, 0, 0.0
        if placed:
            # the output's sound becomes a mix: the take's own sound (or the
            # connected audio when that is going out) plus the placed sounds
            src = _Source(picked)
            info = media.probe(src.open())
            length = src.duration if src.duration > 0 else info.duration
            bed = np.zeros((2, max(int(length * library.RATE), 1)),
                           np.float32)
            mix = library.parse_mix(sound_mix)
            if swap:
                library.add(bed, library.fit_rate(samples, rate), shift,
                            mix["take"])
            elif info.has_audio:
                library.add(bed, library.load(src.open(), library.RATE,
                                              src.start, src.duration), 0.0,
                            mix["take"])
            # ducking follows the take's sound as it is before the mix
            under = library.duck_curve(bed, mix["duck"]) if any(
                t["duck"] for t in mix["tracks"].values()) else None
            for path, cue in placed:
                track = mix["tracks"].get(library.track_of(cue["id"]),
                                          {"level": 1.0, "duck": False})
                library.add(bed, library.shorten(library.load(path),
                                                 cue["length"]),
                            cue["at"], cue["gain"] * track["level"],
                            curve=under if track["duck"] else None)
            new_sound, new_rate = library.fit_encoded(
                library.finish(bed), library.RATE), library.RATE
        elif swap:
            if shift < 0:               # starts early: drop what comes before
                samples = samples[:, int(round(-shift * rate)):]
                shift = 0.0
            if samples.shape[1] > 0:
                new_sound, new_rate, new_at = samples, rate, shift
        if new_sound is not None \
                or not look.neutral(output_exposure, output_gamma):
            picked = self._graded(picked, folder, float(output_exposure),
                                  float(output_gamma), new_sound, new_rate,
                                  new_at)
            graded = [float(output_exposure), float(output_gamma)]
        saved = ""
        token = str(export or "").strip()
        if token and self._exported.get(str(unique_id)) != token:
            saved = self._export(picked, chosen)    # once per press
            self._exported[str(unique_id)] = token
        return {"ui": {"cinemakit_takes": payload,
                       "cinemakit_selected": [chosen],
                       "cinemakit_graded": graded,
                       "cinemakit_exported": [saved]},
                "result": (picked, chosen, area, still, every)}

    @staticmethod
    def _region(video, number: int, text):
        """The marked area as a mask at the take's size, with the frame it
        was drawn on, and the same mask once per frame. An empty mask and
        the first frame when nothing is marked on this take."""
        src = _Source(video)
        info = media.probe(src.open())
        marks = region.parse(text)
        if marks and marks["take"] != number:
            marks = None                # drawn on another take
        seconds = src.start + (marks["frame"] / info.fps
                               if marks and info.fps else 0.0)
        frame = media.frame_at(src.open(), seconds)
        h, w = frame.shape[:2]
        area = region.mask(marks["shapes"] if marks else [], w, h)
        one = torch.from_numpy(area)[None, ...]
        count = info.frames or int(info.duration * info.fps) or 1
        if src.duration > 0 and info.fps:
            count = int(src.duration * info.fps) or 1
        # the same mask for every frame, for video inpainting; a view of the
        # one mask, so a long take costs no extra memory
        return one, _image(frame), one.expand(count, -1, -1)

    @staticmethod
    def _samples(audio):
        """ComfyUI AUDIO as (channels x n float array, rate), or (None, 0)."""
        if not isinstance(audio, dict) or audio.get("waveform") is None:
            return None, 0
        wave = audio["waveform"]
        wave = wave[0] if wave.dim() == 3 else wave
        if wave.dim() == 1:
            wave = wave[None, :]
        if wave.shape[-1] == 0:
            return None, 0
        return (wave.detach().cpu().float().numpy(),
                int(audio.get("sample_rate") or 44100))

    @staticmethod
    def _graded(video, folder: str, exposure: float, gamma: float,
                sound=None, sound_rate: int = 0, sound_at: float = 0.0):
        """A new file with the saved look; the take itself is only read."""
        from comfy_api.latest import InputImpl
        src = _Source(video)
        info = media.probe(src.open())
        for name in sorted(
                (n for n in os.listdir(folder) if n.startswith("ckgraded_")),
                key=lambda n: os.path.getmtime(os.path.join(folder, n)))[:-6]:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
        path = os.path.join(folder, f"ckgraded_{uuid.uuid4().hex[:10]}.mp4")
        bar = comfy.utils.ProgressBar(info.frames or 1)
        look.write_copy(src.open(), path, exposure, gamma, sound, sound_rate,
                        src.start + sound_at, should_stop=_stop,
                        on_frame=bar.update_absolute)
        out = InputImpl.VideoFromFile(path)
        if src.trimmed:
            out = out.as_trimmed(src.start, src.duration,
                                 strict_duration=False) or out
        return out


class CinemaKitTakeRescue:
    """Cuts around the flagged part of a take. Changes no frame."""

    CATEGORY = CATEGORY
    FUNCTION = "run"
    OUTPUT_NODE = True
    RETURN_TYPES = ("VIDEO", "IMAGE", "IMAGE", "IMAGE", "IMAGE", "INT",
                    "STRING", "STRING")
    RETURN_NAMES = ("segment", "first_frame", "last_frame", "last_good_frame",
                    "map", "section_count", "report", "sections_json")
    DESCRIPTION = ("Splits a take into usable stretches and flagged ones "
                   "(black, frozen, repeated, flickering or soft frames), "
                   "and outputs one stretch with its first and last frame, "
                   "plus the last good frame before the first problem. "
                   "Nothing is generated or repaired, the original file is "
                   "not changed, and the report names every frame left out.")

    @classmethod
    def INPUT_TYPES(cls):
        t = quality.Thresholds()
        return {
            "required": {
                "video": ("VIDEO",),
                "section": ("INT", {
                    "default": 0, "min": 0, "max": 9999,
                    "tooltip": "Which stretch to output, as numbered on the "
                               "map. 0 picks the longest usable one."}),
                "trim_start": ("INT", {
                    "default": 0, "min": -9999, "max": 9999,
                    "tooltip": "Frames to cut from the start of the stretch. "
                               "A negative number reaches back instead."}),
                "trim_end": ("INT", {
                    "default": 0, "min": -9999, "max": 9999,
                    "tooltip": "Frames to cut from the end of the stretch. "
                               "A negative number reaches forward instead."}),
            },
            "optional": {
                "black_level": ("FLOAT", {
                    "default": t.black_level, "min": 0.0, "max": 0.5,
                    "step": 0.01, "advanced": True}),
                "freeze_frames": ("INT", {
                    "default": t.freeze_frames, "min": 2, "max": 600,
                    "advanced": True}),
                "flicker_level": ("FLOAT", {
                    "default": t.flicker_level, "min": 0.005, "max": 0.5,
                    "step": 0.005, "advanced": True}),
                "blur_ratio": ("FLOAT", {
                    "default": t.blur_ratio, "min": 0.05, "max": 0.9,
                    "step": 0.05, "advanced": True}),
            },
        }

    def run(self, video, section=0, trim_start=0, trim_end=0,
            black_level=0.04, freeze_frames=8, flicker_level=0.04,
            blur_ratio=0.30):
        src = _Source(video)
        info = media.probe(src.open())
        sig = _measure(src, info)
        total = len(sig)
        if not total:
            raise ValueError("No frames could be read from this video.")
        th = quality.Thresholds(
            black_level=black_level, freeze_frames=freeze_frames,
            flicker_level=flicker_level, blur_ratio=blur_ratio,
            flag_scene_changes=False)
        found = quality.inspect(sig, None, None, th)
        parts = rescue.sections(found, sig.times, info.fps)
        pick = rescue.choose(parts, int(section))
        a, b = rescue.trim(pick, total, trim_start, trim_end)
        good = rescue.last_good_frame(parts)
        if (a, b) == (0, total):
            clip = video                    # the whole take: hand it on as is
        else:
            clip = video.as_trimmed(float(sig.times[a]) - src.start,
                                    (b - a) / info.fps,
                                    strict_duration=False) or video

        def frame(i):
            return media.frame_at(src.open(), float(sig.times[i]))

        first, last = frame(a), frame(b - 1)
        anchor = frame(good) if good >= 0 else first
        thumbs = _thumbs(src, {a, b - 1} | ({good} if good >= 0 else set()))
        shown = {f"first, frame {a}": thumbs.get(a),
                 f"last, frame {b - 1}": thumbs.get(b - 1)}
        if good >= 0:
            shown[f"last good, frame {good}"] = thumbs.get(good)
        sheet = sheets.rescue_map(parts, total, (a, b), info.fps, shown)
        text = rescue.report(parts, (a, b), total, pick, info.fps)
        if good < 0:
            text += ("\nThe take opens on a flagged stretch, so there is no "
                     "good frame before it; last_good_frame is the first "
                     "frame of the output instead.")
        data = json.dumps({
            "sections": [s.as_dict() for s in parts],
            "output": {"start_frame": a, "end_frame": b, "frames": b - a},
            "last_good_frame": good, "fps": info.fps, "frames": total,
            "findings": [f.as_dict() for f in found]}, indent=2)
        return {"ui": {"images": [_preview(sheet, "rescue")], "text": [text]},
                "result": (clip, _image(first), _image(last), _image(anchor),
                           _image(sheet), len(parts), text, data)}


NODE_CLASS_MAPPINGS = {
    "CinemaKitTakeCompare": CinemaKitTakeCompare,
    "CinemaKitQualityInspector": CinemaKitQualityInspector,
    "CinemaKitSceneDetector": CinemaKitSceneDetector,
    "CinemaKitTakeRescue": CinemaKitTakeRescue,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "CinemaKitTakeCompare": "CinemaKit Take Compare",
    "CinemaKitQualityInspector": "CinemaKit Quality Inspector",
    "CinemaKitSceneDetector": "CinemaKit Scene Detector",
    "CinemaKitTakeRescue": "CinemaKit Take Rescue",
}
