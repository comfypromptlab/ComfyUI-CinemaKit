"""The nodes run inside a real ComfyUI install, on native VIDEO.

Set CINEMAKIT_COMFY to the ComfyUI folder. Without it these are skipped;
tests/test_core.py needs only PyAV and numpy.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from tests import fixtures as fx

ROOT = Path(__file__).resolve().parents[1]
COMFY = os.environ.get("CINEMAKIT_COMFY", "")
pack = None
if COMFY and Path(COMFY, "folder_paths.py").exists():
    sys.path.insert(0, COMFY)
    argv, sys.argv = sys.argv, sys.argv[:1]     # ComfyUI parses argv on import
    try:
        from comfy_api.latest import InputImpl
        spec = importlib.util.spec_from_file_location(
            "cinemakit_pack", ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)])
        pack = importlib.util.module_from_spec(spec)
        sys.modules["cinemakit_pack"] = pack
        spec.loader.exec_module(pack)
    finally:
        sys.argv = argv


@unittest.skipUnless(pack, "CINEMAKIT_COMFY is not set to a ComfyUI folder")
class Nodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        root = Path(cls.dir.name)
        three = (fx.moving(30, seed=1)
                 + fx.moving(40, seed=2, tint=(0.5, 0.9, 1.3))
                 + fx.moving(25, seed=3, tint=(1.3, 0.7, 0.5)))
        bad = fx.moving(60)
        for i in range(20, 32):
            bad[i] = bad[19]
        cls.three = InputImpl.VideoFromFile(fx.write(root / "three.mp4", three))
        cls.clean = InputImpl.VideoFromFile(
            fx.write(root / "clean.mp4", fx.moving(60), audio="tone"))
        cls.bad = InputImpl.VideoFromFile(fx.write(root / "bad.mp4", bad))
        cls.N = pack.NODE_CLASS_MAPPINGS

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_every_node_declares_what_comfyui_needs(self):
        self.assertEqual(set(self.N), set(pack.NODE_DISPLAY_NAME_MAPPINGS))
        for cls in self.N.values():
            self.assertIn("required", cls.INPUT_TYPES())
            self.assertEqual(len(cls.RETURN_TYPES), len(cls.RETURN_NAMES))
            self.assertTrue(cls.DESCRIPTION)

    def test_inspector_passes_a_clean_clip_and_hands_the_video_on(self):
        out = self.N["CinemaKitQualityInspector"]().run(self.clean)
        video, text, passed, warn, sheet, data = out["result"]
        self.assertIs(video, self.clean)
        self.assertTrue(passed)
        self.assertEqual(warn, 0)
        self.assertIn("No problems found", text)
        self.assertEqual(sheet.ndim, 4)
        self.assertEqual(json.loads(data)["findings"], [])

    def test_inspector_reports_a_freeze_with_its_frames(self):
        out = self.N["CinemaKitQualityInspector"]().run(self.bad)
        _, text, passed, warn, sheet, data = out["result"]
        self.assertFalse(passed)
        self.assertEqual(warn, 1)
        found = json.loads(data)["findings"]
        self.assertEqual((found[0]["kind"], found[0]["start_frame"],
                          found[0]["end_frame"]), ("frozen", 19, 31))
        self.assertIn("frozen", text)
        shown = out["ui"]["images"][0]
        self.assertEqual(shown["type"], "temp")

    def test_scene_detector_outputs_the_picked_shot(self):
        node = self.N["CinemaKitSceneDetector"]()
        out = node.run(self.three, shot=2)
        clip, first, last, strip, count, data = out["result"]
        self.assertEqual(count, 3)
        shots = json.loads(data)["shots"]
        self.assertEqual([(s["start_frame"], s["end_frame"]) for s in shots],
                         [(0, 30), (30, 70), (70, 95)])
        self.assertEqual(clip.get_frame_count(), 40)
        self.assertEqual(tuple(first.shape), (1, fx.H, fx.W, 3))
        self.assertEqual(tuple(last.shape), (1, fx.H, fx.W, 3))
        self.assertGreater(strip.shape[1], 200)
        # the first and last frame belong to shot 2, not its neighbours
        self.assertLess(float(first[..., 0].mean()),
                        float(first[..., 2].mean()))
        self.assertLess(float(last[..., 0].mean()), float(last[..., 2].mean()))

    def test_scene_detector_on_one_shot_returns_the_video_itself(self):
        out = self.N["CinemaKitSceneDetector"]().run(self.clean, shot=5)
        self.assertIs(out["result"][0], self.clean)
        self.assertEqual(out["result"][4], 1)

    def test_scene_detector_works_on_an_already_trimmed_video(self):
        trimmed = self.three.as_trimmed(0.5, 3.0, strict_duration=False)
        out = self.N["CinemaKitSceneDetector"]().run(trimmed, shot=2)
        shots = json.loads(out["result"][5])["shots"]
        self.assertEqual([s["start_frame"] for s in shots], [0, 18, 58])
        self.assertEqual(out["result"][0].get_frame_count(), 40)

    def test_take_compare_writes_frames_and_outputs_the_starred_take(self):
        node = self.N["CinemaKitTakeCompare"]()
        out = node.run(self.clean, selected_take=3, take_2=self.bad,
                       take_3=self.three)
        takes = out["ui"]["cinemakit_takes"]
        self.assertEqual([t["take"] for t in takes], [1, 2, 3])
        self.assertIs(out["result"][0], self.three)
        self.assertEqual(out["result"][1], 3)
        self.assertEqual(out["ui"]["cinemakit_selected"], [3])
        import folder_paths
        folder = Path(folder_paths.get_temp_directory(), "cinemakit")
        for t in takes:
            self.assertEqual(t["count"], t["frames"])
            for i in (0, t["count"] - 1):
                self.assertTrue(
                    (folder / f"{t['prefix']}{i:05d}.jpg").exists())
        self.assertEqual(takes[0]["findings"], [])
        self.assertEqual(takes[1]["findings"][0]["kind"], "frozen")
        self.assertEqual(takes[0]["audio"], "aac")

    def test_take_compare_skips_frames_on_a_long_take_and_says_so(self):
        out = self.N["CinemaKitTakeCompare"]().run(
            self.three, max_frames=32, inspect=False)
        t = out["ui"]["cinemakit_takes"][0]
        self.assertEqual(t["stride"], 3)
        self.assertEqual(t["count"], 32)
        self.assertEqual(t["frames"], 95)       # every source frame

    def test_a_star_on_a_missing_take_falls_back_to_the_first(self):
        out = self.N["CinemaKitTakeCompare"]().run(
            self.clean, selected_take=4, inspect=False)
        self.assertIs(out["result"][0], self.clean)
        self.assertEqual(out["result"][1], 1)

    def test_running_twice_gives_the_same_answer(self):
        node = self.N["CinemaKitSceneDetector"]()
        a = node.run(self.three)["result"][5]
        b = node.run(self.three)["result"][5]
        self.assertEqual(a, b)

    def test_rescue_outputs_the_longest_usable_stretch(self):
        out = self.N["CinemaKitTakeRescue"]().run(self.bad)
        clip, first, last, good, sheet, count, text, data = out["result"]
        info = json.loads(data)
        self.assertEqual(count, 3)
        self.assertEqual([(s["start_frame"], s["end_frame"], s["usable"])
                          for s in info["sections"]],
                         [(0, 19, True), (19, 32, False), (32, 60, True)])
        self.assertEqual(info["output"], {"start_frame": 32, "end_frame": 60,
                                          "frames": 28})
        self.assertEqual(clip.get_frame_count(), 28)
        self.assertEqual(info["last_good_frame"], 18)
        self.assertEqual(self.bad.get_frame_count(), 60)    # original intact
        for image in (first, last, good):
            self.assertEqual(tuple(image.shape), (1, fx.H, fx.W, 3))
        self.assertIn("32 frame(s) are not in the output", text)

    def test_rescue_takes_a_numbered_section_and_hand_trims(self):
        out = self.N["CinemaKitTakeRescue"]().run(
            self.bad, section=1, trim_start=2, trim_end=3)
        clip, *_, data = out["result"]
        self.assertEqual(json.loads(data)["output"],
                         {"start_frame": 2, "end_frame": 16, "frames": 14})
        self.assertEqual(clip.get_frame_count(), 14)

    def test_rescue_hands_a_clean_take_on_untouched(self):
        out = self.N["CinemaKitTakeRescue"]().run(self.clean)
        self.assertIs(out["result"][0], self.clean)
        self.assertIn("Nothing was left out", out["result"][6])

    def test_take_compare_writes_the_sound_of_a_take_that_has_any(self):
        import folder_paths
        out = self.N["CinemaKitTakeCompare"]().run(self.clean,
                                                   take_2=self.three)
        with_sound, without = out["ui"]["cinemakit_takes"]
        self.assertTrue(with_sound["sound"].endswith("_sound.wav"))
        self.assertEqual(without["sound"], "")
        self.assertTrue(os.path.exists(os.path.join(
            folder_paths.get_temp_directory(), "cinemakit",
            with_sound["sound"])))

    def test_a_paused_frame_can_be_had_at_full_size_by_id_only(self):
        import io
        from PIL import Image
        nodes = sys.modules["cinemakit_pack.nodes"]
        out = self.N["CinemaKitTakeCompare"]().run(
            self.clean, preview_width=160, take_2=self.three)
        take = out["ui"]["cinemakit_takes"][0]
        self.assertEqual(take["preview"][0], 160)
        data = nodes.full_frame_jpeg(take["prefix"], 10)
        picture = Image.open(io.BytesIO(data))
        self.assertEqual(picture.size, (take["width"], take["height"]))
        self.assertIsNotNone(nodes.full_frame_jpeg(take["prefix"], 99999))
        for bad in ("", "ck_0000000000_1_", "../../etc/passwd",
                    take["prefix"] + "x", r"C:\Windows\win.ini"):
            self.assertIsNone(nodes.full_frame_jpeg(bad, 0))

    def test_scene_detector_can_ignore_gradual_transitions(self):
        node = self.N["CinemaKitSceneDetector"]()
        self.assertEqual(node.run(self.three)["result"][4], 3)
        self.assertEqual(
            node.run(self.three, gradual_transitions=False)["result"][4], 3)

    def test_a_saved_look_grades_a_copy_and_leaves_the_take_alone(self):
        import av
        import numpy as np
        node = self.N["CinemaKitTakeCompare"]()
        plain = node.run(self.clean)["result"][0]
        self.assertIs(plain, self.clean)            # nothing saved: original
        source = self.clean.get_stream_source()
        before = (os.path.getsize(source), os.path.getmtime(source))
        out = node.run(self.clean, output_exposure=1.0, output_gamma=1.2)
        graded = out["result"][0]
        self.assertEqual(out["ui"]["cinemakit_graded"], [1.0, 1.2])
        self.assertIsNot(graded, self.clean)
        self.assertEqual((os.path.getsize(source), os.path.getmtime(source)),
                         before)

        def facts(path):
            with av.open(path) as box:
                frames = [f.to_ndarray(format="rgb24").mean()
                          for f in box.decode(video=0)]
                return len(frames), float(np.mean(frames)), \
                    len(box.streams.audio)
        n0, mean0, sound0 = facts(source)
        n1, mean1, sound1 = facts(graded.get_stream_source())
        self.assertEqual((n1, sound1), (n0, sound0))
        self.assertGreater(mean1, mean0 * 1.3)      # visibly brighter

    def test_your_own_audio_is_heard_and_goes_out_only_when_asked(self):
        import av
        import torch
        rate = 22050
        t = torch.arange(int(rate * 4.0)) / rate           # longer than the take
        tone = {"waveform": (0.4 * torch.sin(2 * 3.14159 * 330 * t))[None, None],
                "sample_rate": rate}
        node = self.N["CinemaKitTakeCompare"]()
        heard = node.run(self.three, audio=tone)
        added = heard["ui"]["cinemakit_takes"][0]["added"]
        self.assertAlmostEqual(added["duration"], 4.0, places=2)
        self.assertEqual(len(added["wave"]), 300)
        self.assertIs(heard["result"][0], self.three)       # output untouched
        out = node.run(self.three, audio=tone, audio_to_output=True)
        video = out["result"][0]
        self.assertIsNot(video, self.three)
        with av.open(self.three.get_stream_source()) as a, \
                av.open(video.get_stream_source()) as b:
            self.assertEqual(len(a.streams.audio), 0)
            self.assertEqual(len(b.streams.audio), 1)
            frames = sum(1 for _ in b.decode(video=0))
            self.assertEqual(frames, 95)                    # picture copied whole
            b.seek(0)
            samples = sum(f.samples for f in b.decode(audio=0))
            seconds = samples / b.streams.audio[0].codec_context.sample_rate
            self.assertAlmostEqual(seconds, 95 / 24, delta=0.15)  # cut at picture end

    def test_an_offset_moves_your_audio_on_the_output(self):
        import av
        import torch
        rate = 22050
        t = torch.arange(int(rate * 1.0)) / rate
        tone = {"waveform": (0.4 * torch.sin(2 * 3.14159 * 330 * t))[None, None],
                "sample_rate": rate}
        node = self.N["CinemaKitTakeCompare"]()

        def first_sound(offset):
            out = node.run(self.three, audio=tone, audio_to_output=True,
                           audio_offset=offset)
            with av.open(out["result"][0].get_stream_source()) as box:
                a = box.streams.audio[0]
                packets = [p for p in box.demux(a) if p.pts is not None]
                total = sum(f.samples for p in packets for f in p.decode())
                return float(packets[0].pts * a.time_base), total / rate
        start, length = first_sound(1.5)
        self.assertAlmostEqual(start, 1.5, delta=0.06)
        self.assertAlmostEqual(length, 1.0, delta=0.1)
        start, length = first_sound(-0.4)               # early: head dropped
        self.assertAlmostEqual(start, 0.0, delta=0.06)
        self.assertAlmostEqual(length, 0.6, delta=0.1)
        heard = node.run(self.clean, audio=tone)
        self.assertIn("line_up", heard["ui"]["cinemakit_takes"][0])

    def test_a_marked_area_goes_out_as_a_mask_with_its_frame(self):
        node = self.N["CinemaKitTakeCompare"]()
        marks = json.dumps({"take": 2, "frame": 40, "shapes": [
            [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]]})
        out = node.run(self.clean, take_2=self.three, selected_take=2,
                       marked_region=marks)
        video, _, mask, frame, every = out["result"]
        self.assertEqual(tuple(every.shape), (95, fx.H, fx.W))
        self.assertEqual(float((every[94] - mask[0]).abs().max()), 0.0)
        self.assertIs(video, self.three)                # picture untouched
        self.assertEqual(tuple(mask.shape), (1, fx.H, fx.W))
        self.assertEqual(tuple(frame.shape), (1, fx.H, fx.W, 3))
        self.assertAlmostEqual(float(mask.mean()), 0.25, delta=0.03)
        other = node.run(self.clean, take_2=self.three, selected_take=1,
                         marked_region=marks)["result"][2]
        self.assertEqual(float(other.max()), 0.0)       # marked on take 2
        none = node.run(self.clean)["result"][2]
        self.assertEqual(float(none.max()), 0.0)

    def test_placed_sounds_go_into_the_output_only_when_asked(self):
        import av
        import numpy as np
        nodes = sys.modules["cinemakit_pack.nodes"]
        look = sys.modules["cinemakit_pack.cinemakit.look"]
        folder = Path(self.dir.name) / "sounds"
        folder.mkdir(exist_ok=True)
        t = np.arange(12000) / 24000.0
        look.write_wav((0.6 * np.sin(2 * np.pi * 500 * t)).astype(
            np.float32)[None, :], 24000, str(folder / "hit.wav"))
        cues = json.dumps([{"id": "starter/hit.wav", "at": 2.0, "gain": 1.0, "length": 0.2},
                           {"id": "starter/../../x.wav", "at": 0.0}])
        real = nodes._sound_roots
        nodes._sound_roots = lambda: {"starter": str(folder), "yours": ""}
        try:
            node = self.N["CinemaKitTakeCompare"]()
            heard = node.run(self.three, sound_cues=cues)
            self.assertIs(heard["result"][0], self.three)   # preview only
            out = node.run(self.three, sound_cues=cues, sounds_to_output=True)
        finally:
            nodes._sound_roots = real
        video = out["result"][0]
        self.assertIsNot(video, self.three)
        with av.open(video.get_stream_source()) as box:
            self.assertEqual(sum(1 for _ in box.decode(video=0)), 95)
            box.seek(0)
            a = box.streams.audio[0]
            rate = a.codec_context.sample_rate
            data = np.concatenate([f.to_ndarray().reshape(
                f.to_ndarray().shape[0], -1)[0] for f in box.decode(a)])
        loud = np.flatnonzero(np.abs(data) > 0.05)
        self.assertAlmostEqual(loud[0] / rate, 2.0, delta=0.08)
        self.assertAlmostEqual(loud[-1] / rate, 2.2, delta=0.08)  # shortened

    def test_export_writes_the_output_once_per_press(self):
        nodes = sys.modules["cinemakit_pack.nodes"]
        out = Path(self.dir.name) / "exported"
        out.mkdir(exist_ok=True)
        real = nodes.folder_paths.get_output_directory
        nodes.folder_paths.get_output_directory = lambda: str(out)
        try:
            node = self.N["CinemaKitTakeCompare"]()
            plain = node.run(self.three, unique_id="77")
            self.assertEqual(plain["ui"]["cinemakit_exported"], [""])
            first = node.run(self.three, export="press-1", unique_id="77",
                             output_exposure=0.5)
            again = node.run(self.three, export="press-1", unique_id="77",
                             output_exposure=0.5)
        finally:
            nodes.folder_paths.get_output_directory = real
        where = first["ui"]["cinemakit_exported"][0]
        self.assertTrue(where.startswith("CinemaKit/take_01_"), where)
        self.assertEqual(again["ui"]["cinemakit_exported"], [""])
        files = list((out / "CinemaKit").glob("*.mp4"))
        self.assertEqual(len(files), 1)
        self.assertGreater(files[0].stat().st_size, 1000)

    def test_a_failed_export_says_so_and_leaves_no_file(self):
        nodes = sys.modules["cinemakit_pack.nodes"]
        out = Path(self.dir.name) / "failed"
        out.mkdir(exist_ok=True)
        real = nodes.folder_paths.get_output_directory
        nodes.folder_paths.get_output_directory = lambda: str(out)
        node = self.N["CinemaKitTakeCompare"]()

        class Broken:
            def save_to(self, path, **_):
                with open(path, "wb") as f:
                    f.write(b"half a file")
                raise OSError("No space left on device")
        try:
            with self.assertRaises(RuntimeError) as err:
                node._export(Broken(), 1)
        finally:
            nodes.folder_paths.get_output_directory = real
        self.assertIn("could not export", str(err.exception))
        self.assertEqual(list(out.rglob("*.mp4")), [])

    def test_two_exports_never_share_a_name(self):
        nodes = sys.modules["cinemakit_pack.nodes"]
        out = Path(self.dir.name) / "twice"
        out.mkdir(exist_ok=True)
        real = nodes.folder_paths.get_output_directory
        nodes.folder_paths.get_output_directory = lambda: str(out)
        try:
            node = self.N["CinemaKitTakeCompare"]()
            a = node.run(self.three, export="a", unique_id="78")
            b = node.run(self.three, export="b", unique_id="78")
        finally:
            nodes.folder_paths.get_output_directory = real
        names = [a["ui"]["cinemakit_exported"][0],
                 b["ui"]["cinemakit_exported"][0]]
        self.assertEqual(len(set(names)), 2, names)
        self.assertEqual(len(list((out / "CinemaKit").glob("*.mp4"))), 2)

    def test_repeated_runs_do_not_pile_up_preview_files(self):
        import folder_paths
        folder = Path(folder_paths.get_temp_directory()) / "cinemakit"
        node = self.N["CinemaKitTakeCompare"]()
        for _ in range(16):
            out = node.run(self.clean, take_2=self.bad, max_frames=20)
        runs = {p.name.split("_")[1] for p in folder.glob("ck_*.jpg")}
        self.assertLessEqual(len(runs), 13)
        latest = out["ui"]["cinemakit_takes"][0]
        self.assertTrue((folder / f"{latest['prefix']}00000.jpg").exists())
        stranger = folder / "keep_me.txt"
        stranger.write_text("not ours")
        node.run(self.clean, max_frames=20)
        self.assertTrue(stranger.exists())      # only our own files go
        stranger.unlink()

    def test_a_cached_review_whose_frames_are_gone_runs_again(self):
        import folder_paths
        cls = self.N["CinemaKitTakeCompare"]
        out = cls().run(self.clean, take_2=self.bad, max_frames=20,
                        unique_id="77")
        first = cls.IS_CHANGED(unique_id="77")
        self.assertEqual(cls.IS_CHANGED(unique_id="77"), first)   # stable
        folder = Path(folder_paths.get_temp_directory()) / "cinemakit"
        for take in out["ui"]["cinemakit_takes"]:
            for f in folder.glob(take["prefix"] + "*.jpg"):
                f.unlink()
        changed = cls.IS_CHANGED(unique_id="77")
        self.assertNotEqual(changed, first)                # so it re-runs
        cls().run(self.clean, take_2=self.bad, max_frames=20, unique_id="77")
        self.assertEqual(cls.IS_CHANGED(unique_id="77"), changed)  # once

if __name__ == "__main__":
    unittest.main()



