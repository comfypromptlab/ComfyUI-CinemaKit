"""The checks, run on clips whose defects are known frame for frame."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from cinemakit import media, quality, rescue, scenes, signals
from tests import fixtures as fx


class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.root = Path(cls.dir.name)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def clip(self, name, frames, **kw):
        return fx.write(self.root / f"{name}.mp4", frames, **kw)

    def run_checks(self, path, **th):
        info = media.probe(path)
        sig = signals.measure(path, info.fps)
        found = quality.inspect(sig, info, media.audio_peak(path),
                                quality.Thresholds(**th))
        return info, sig, found

    def kinds(self, found):
        return [f.kind for f in found]


class Probe(Clips):
    def test_facts_of_a_silent_clip(self):
        path = self.clip("plain", fx.moving(48))
        info = media.probe(path)
        self.assertEqual((info.width, info.height), (fx.W, fx.H))
        self.assertAlmostEqual(info.fps, 24.0, places=3)
        self.assertEqual(info.codec, "h264")
        self.assertFalse(info.has_audio)
        self.assertAlmostEqual(info.duration, 2.0, delta=0.05)

    def test_frames_come_in_order_at_the_asked_size(self):
        path = self.clip("order", fx.moving(30))
        got = list(media.iter_frames(path, width=160))
        self.assertEqual([i for i, _, _ in got], list(range(30)))
        self.assertEqual(got[0][2].shape, (90, 160, 3))
        times = [t for _, t, _ in got]
        self.assertEqual(times, sorted(times))

    def test_a_trim_window_and_a_stride(self):
        path = self.clip("window", fx.moving(48))
        got = list(media.iter_frames(path, start=0.5, duration=1.0))
        self.assertEqual(len(got), 24)
        self.assertAlmostEqual(got[0][1], 0.5, places=3)
        self.assertEqual(len(list(media.iter_frames(path, stride=4))), 12)

    def test_portrait_keeps_its_shape(self):
        frames = [np.rot90(f).copy() for f in fx.moving(12)]
        path = self.clip("portrait", frames)
        info = media.probe(path)
        self.assertGreater(info.height, info.width)
        _, _, rgb = next(media.iter_frames(path, width=90))
        self.assertGreater(rgb.shape[0], rgb.shape[1])

    def test_a_single_frame_clip(self):
        path = self.clip("one", fx.moving(1))
        _, sig, found = self.run_checks(path)
        self.assertEqual(len(sig), 1)
        self.assertEqual(scenes.detect(sig), scenes.detect(sig))
        self.assertEqual(len(scenes.detect(sig)), 1)

    def test_the_frame_at_a_time_is_full_size(self):
        frames = fx.moving(48)
        path = self.clip("at", frames)
        got = media.frame_at(path, 1.0)
        self.assertEqual(got.shape, (fx.H, fx.W, 3))
        err = np.abs(got.astype(int) - frames[24].astype(int)).mean()
        self.assertLess(err, 6.0)

    def test_a_broken_file_raises_instead_of_hanging(self):
        bad = self.root / "bad.mp4"
        bad.write_bytes(b"this is not a video" * 50)
        with self.assertRaises(Exception):
            media.probe(str(bad))

    def test_stopping_early_stops(self):
        path = self.clip("stop", fx.moving(48))
        seen = []
        list(media.iter_frames(path, should_stop=lambda: len(seen) >= 5
                               or seen.append(1)))
        self.assertLessEqual(len(seen), 6)


class Quality(Clips):
    def test_a_clean_clip_has_nothing_to_report(self):
        _, _, found = self.run_checks(self.clip("clean", fx.moving(60)))
        self.assertEqual(found, [])

    def test_black_frames_are_found_where_they_are(self):
        frames = fx.moving(60)
        for i in range(20, 24):
            frames[i] = np.zeros_like(frames[i])
        _, _, found = self.run_checks(self.clip("black", frames),
                                      flag_scene_changes=False)
        black = [f for f in found if f.kind == "black"]
        self.assertEqual([(f.start_frame, f.end_frame) for f in black],
                         [(20, 23)])
        self.assertAlmostEqual(black[0].start_time, 20 / 24, places=2)

    def test_a_freeze_is_found_and_a_stutter_is_told_apart(self):
        frames = fx.moving(80)
        for i in range(30, 45):
            frames[i] = frames[29]          # long freeze
        frames[60] = frames[59]             # one repeated frame
        _, _, found = self.run_checks(self.clip("freeze", frames),
                                      flag_scene_changes=False)
        frozen = [f for f in found if f.kind == "frozen"]
        dup = [f for f in found if f.kind == "duplicate"]
        self.assertEqual([(f.start_frame, f.end_frame) for f in frozen],
                         [(29, 44)])
        self.assertEqual([(f.start_frame, f.end_frame) for f in dup],
                         [(60, 60)])

    def test_a_still_shot_is_a_note_not_a_string_of_warnings(self):
        frames = [fx.moving(1)[0]] * 40
        _, _, found = self.run_checks(self.clip("still", frames))
        self.assertEqual(self.kinds(found), ["frozen"])
        self.assertEqual(found[0].level, quality.NOTE)
        self.assertEqual(quality.warnings(found), 0)

    def test_flicker_is_found(self):
        frames = fx.moving(60)
        frames[30] = np.clip(frames[30].astype(int) + 70, 0, 255).astype(
            np.uint8)
        _, _, found = self.run_checks(self.clip("flicker", frames),
                                      flag_scene_changes=False)
        self.assertEqual([(f.kind, f.start_frame) for f in found],
                         [("flicker", 30)])

    def test_a_soft_stretch_is_found(self):
        frames = fx.moving(60)
        for i in range(25, 35):
            frames[i] = fx.blurred(frames[i])
        _, _, found = self.run_checks(self.clip("soft", frames),
                                      flag_scene_changes=False)
        blur = [f for f in found if f.kind == "blur"]
        self.assertEqual(len(blur), 1)
        self.assertLessEqual(abs(blur[0].start_frame - 25), 1)
        self.assertLessEqual(abs(blur[0].end_frame - 34), 1)

    def test_a_cut_inside_a_take_is_flagged_and_can_be_switched_off(self):
        frames = fx.moving(40, seed=1) + fx.moving(40, seed=2,
                                                   tint=(0.5, 0.9, 1.3))
        path = self.clip("cut", frames)
        _, _, found = self.run_checks(path)
        self.assertEqual([(f.kind, f.start_frame) for f in found],
                         [("scene-change", 40)])
        _, _, quiet = self.run_checks(path, flag_scene_changes=False)
        self.assertEqual(quiet, [])

    def test_missing_frames_show_as_a_timestamp_gap(self):
        frames = fx.moving(40)
        pts = [i / 24 for i in range(40)]
        pts = pts[:20] + [t + 5 / 24 for t in pts[20:]]
        _, _, found = self.run_checks(
            self.clip("gap", frames, pts=pts), flag_scene_changes=False)
        gap = [f for f in found if f.kind == "timestamp"]
        self.assertEqual(len(gap), 1)
        self.assertEqual(gap[0].start_frame, 19)
        self.assertIn("5 frame", gap[0].detail)

    def test_audio_missing_only_matters_when_expected(self):
        path = self.clip("mute", fx.moving(30))
        self.assertEqual(self.run_checks(path)[2], [])
        _, _, found = self.run_checks(path, expect_audio=True)
        self.assertEqual(self.kinds(found), ["audio"])

    def test_silent_audio_is_flagged_and_a_tone_is_not(self):
        _, _, found = self.run_checks(
            self.clip("silent", fx.moving(48), audio="silent"))
        self.assertEqual(self.kinds(found), ["audio"])
        self.assertIn("silent", found[0].detail)
        info, _, ok = self.run_checks(
            self.clip("tone", fx.moving(48), audio="tone"))
        self.assertTrue(info.has_audio)
        self.assertEqual(ok, [])

    def test_audio_longer_than_picture_is_flagged(self):
        _, _, found = self.run_checks(self.clip(
            "long-audio", fx.moving(48), audio="tone", audio_seconds=3.5))
        self.assertEqual(self.kinds(found), ["audio"])
        self.assertIn("longer", found[0].detail)

    def test_the_report_reads_plainly(self):
        frames = fx.moving(60)
        frames[20] = np.zeros_like(frames[20])
        info, sig, found = self.run_checks(self.clip("report", frames),
                                           flag_scene_changes=False)
        text = quality.report(found, info, len(sig))
        self.assertIn("320x180", text)
        self.assertIn("black", text)
        self.assertIn("0:00.833", text)
        self.assertIn("not a verdict", text)
        clean = quality.report([], info, len(sig))
        self.assertIn("No problems found", clean)


class Look(unittest.TestCase):
    def test_the_table_matches_what_the_player_shows(self):
        from cinemakit import look
        self.assertTrue(look.neutral(0, 1))
        self.assertFalse(look.neutral(0.1, 1))
        same = look.table(0, 1)
        self.assertTrue(np.array_equal(same, np.arange(256)))
        up = look.table(1, 1)
        self.assertEqual(int(up[64]), 128)
        self.assertEqual(int(up[200]), 255)         # clipped at white
        lifted = look.table(0, 2.0)
        self.assertEqual(int(lifted[0]), 0)
        self.assertEqual(int(lifted[255]), 255)
        self.assertAlmostEqual(int(lifted[64]), 128, delta=1)


class Assistant(Clips):
    """The MCP server an AI assistant talks to."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import cinemakit_assistant as server
        cls.server = server
        bad = fx.moving(60)
        for i in range(20, 32):
            bad[i] = bad[19]
        cls.good = fx.write(cls.root / "good.mp4", fx.moving(60))
        cls.bad = fx.write(cls.root / "bad.mp4", bad)

    def call(self, name, **args):
        reply = self.server.handle({"jsonrpc": "2.0", "id": 7,
                                    "method": "tools/call",
                                    "params": {"name": name,
                                               "arguments": args}})
        result = reply["result"]
        text = result["content"][0]["text"]
        return result["isError"], (text if result["isError"]
                                   else __import__("json").loads(text))

    def test_it_introduces_itself_and_lists_read_only_tools(self):
        hello = self.server.handle({"jsonrpc": "2.0", "id": 1,
                                    "method": "initialize", "params": {
                                        "protocolVersion": "2025-06-18"}})
        self.assertEqual(hello["result"]["serverInfo"]["name"], "cinemakit")
        self.assertIsNone(self.server.handle(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = self.server.handle({"jsonrpc": "2.0", "id": 2,
                                    "method": "tools/list"})["result"]["tools"]
        self.assertEqual({t["name"] for t in tools},
                         {"inspect_take", "compare_takes", "find_shots",
                          "usable_sections"})
        for t in tools:
            self.assertTrue(t["annotations"]["readOnlyHint"])
            self.assertEqual(t["inputSchema"]["type"], "object")
        unknown = self.server.handle({"jsonrpc": "2.0", "id": 3,
                                      "method": "nope"})
        self.assertEqual(unknown["error"]["code"], -32601)

    def test_it_ranks_the_clean_take_first_and_says_what_a_score_is(self):
        error, got = self.call("compare_takes", paths=[self.bad, self.good])
        self.assertFalse(error)
        self.assertEqual(got["ranking"], [2, 1])
        self.assertIn("Take 2", got["summary"])
        self.assertIn("not a judgment", got["note"])
        kinds = {f["kind"] for f in got["takes"][0]["findings"]}
        self.assertIn("frozen", kinds)

    def test_one_take_gets_a_report_and_its_usable_stretches(self):
        error, got = self.call("inspect_take", path=self.bad)
        self.assertFalse(error)
        self.assertLess(got["score"], 100)
        self.assertIn("frozen", got["report"].lower())
        error, parts = self.call("usable_sections", path=self.bad)
        self.assertFalse(error)
        self.assertEqual(parts["last_good_frame"],
                         parts["sections"][0]["end_frame"] - 1)
        error, shots = self.call("find_shots", path=self.good)
        self.assertEqual(len(shots["shots"]), 1)

    def test_it_reads_only_local_video_files(self):
        note = self.root / "notes.txt"
        note.write_text("private")
        for path in ("https://example.com/a.mp4", str(note),
                     str(self.root / "missing.mp4"), "", 5):
            error, text = self.call("inspect_take", path=path)
            self.assertTrue(error, path)
            self.assertNotIn("private", text)
        self.assertTrue(self.server.handle(
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
             "params": {"name": "no_such_tool"}}).get("error"))

    def test_a_root_keeps_it_inside_that_folder(self):
        import os
        inside = self.root / "allowed"
        inside.mkdir(exist_ok=True)
        ok = fx.write(inside / "in.mp4", fx.moving(24))
        self.server.ROOTS[:] = [os.path.realpath(str(inside))]
        try:
            self.assertFalse(self.call("inspect_take", path=ok)[0])
            error, text = self.call("inspect_take", path=self.good)
            self.assertTrue(error)
            self.assertIn("--root", text)
        finally:
            self.server.ROOTS[:] = []

    def test_it_talks_over_standard_input_and_output(self):
        import json
        import subprocess
        import sys
        from pathlib import Path
        script = Path(__file__).resolve().parents[1] / "cinemakit_assistant.py"
        asked = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                  "params": {"name": "inspect_take",
                             "arguments": {"path": self.good}}}]
        done = subprocess.run(
            [sys.executable, str(script)], capture_output=True, text=True,
            input="".join(json.dumps(m) + "\n" for m in asked), timeout=120)
        lines = [json.loads(x) for x in done.stdout.splitlines() if x.strip()]
        self.assertEqual([x["id"] for x in lines], [1, 2])
        self.assertFalse(lines[1]["result"]["isError"])
        printed = subprocess.run(
            [sys.executable, str(script), "report", self.bad, self.good],
            capture_output=True, text=True, timeout=120)
        self.assertEqual(printed.returncode, 0)
        self.assertIn("Take 2 has the fewest measured defects",
                      printed.stdout)


class Library(Clips):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from cinemakit import library, look
        cls.lib = library
        cls.starter = cls.root / "starter"
        (cls.starter / "weather").mkdir(parents=True)
        t = np.arange(24000) / 24000.0
        tone = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)[None, :]
        look.write_wav(tone, 24000, str(cls.starter / "weather" / "thunder_01.wav"))
        look.write_wav(tone[:, :6000], 24000, str(cls.starter / "door.wav"))
        (cls.starter / "weather" / "readme.txt").write_text("not a sound")
        (cls.root / "secret.wav").write_bytes(b"x")
        cls.roots = {"starter": str(cls.starter), "yours": ""}

    def test_sounds_are_listed_by_folder_with_their_length(self):
        got = self.lib.listing(self.roots)
        self.assertEqual([(s["id"], s["group"], s["name"]) for s in got], [
            ("starter/door.wav", "other", "door"),
            ("starter/weather/thunder_01.wav", "weather", "thunder 01")])
        self.assertAlmostEqual(got[1]["seconds"], 1.0, delta=0.01)
        self.assertEqual(len(got[1]["wave"]), 40)
        self.assertEqual(max(got[1]["wave"]), 1.0)

    def test_an_id_never_leaves_the_sound_folders(self):
        ok = self.lib.resolve("starter/weather/thunder_01.wav", self.roots)
        self.assertTrue(ok.endswith("thunder_01.wav"))
        for bad in ("starter/../secret.wav", "starter/weather/readme.txt",
                    "yours/door.wav", "elsewhere/door.wav", "door.wav",
                    "starter//door.wav", "starter/C:/Windows/win.ini",
                    "starter/weather\\thunder_01.wav", "", None, 3,
                    "starter/missing.wav"):
            self.assertIsNone(self.lib.resolve(bad, self.roots), bad)

    def test_cues_are_checked_and_capped(self):
        cues = self.lib.parse_cues(
            '[{"id": "starter/door.wav", "at": -4, "gain": 9},'
            ' {"id": "starter/door.wav", "at": 1.5}]')
        self.assertEqual([(c["at"], c["gain"], c["length"]) for c in cues],
                         [(0.0, 2.0, 0.0), (1.5, 1.0, 0.0)])
        cut = self.lib.parse_cues('[{"id": "a/b.wav", "length": 0.25}]')
        self.assertEqual(cut[0]["length"], 0.25)
        tone = np.ones((2, self.lib.RATE), np.float32)
        short = self.lib.shorten(tone, 0.25)
        self.assertEqual(short.shape[1], self.lib.RATE // 4)
        self.assertEqual(float(short[0, -1]), 0.0)          # eased out
        self.assertEqual(float(tone[0, -1]), 1.0)           # original kept
        self.assertIs(self.lib.shorten(tone, 0.0), tone)
        self.assertIs(self.lib.shorten(tone, 5.0), tone)
        for bad in ("", "nope", "{}", '[{"at": 1}]', None):
            self.assertEqual(self.lib.parse_cues(bad), [])
        many = "[" + ",".join(['{"id": "a/b.wav"}'] * 200) + "]"
        self.assertEqual(len(self.lib.parse_cues(many)), self.lib.MAX_CUES)

    def test_the_mixer_settings_are_checked(self):
        lib = self.lib
        self.assertEqual(lib.track_of("starter/ambience/crickets.mp3"), "ambience")
        self.assertEqual(lib.track_of("yours/boom.wav"), "other")
        mix = lib.parse_mix('{"take": 9, "duck": 0.8, "tracks": '
                            '{"ambience": {"level": 0.4, "duck": true}}}')
        self.assertEqual(mix["take"], 2.0)
        self.assertEqual(mix["tracks"]["ambience"], {"level": 0.4, "duck": True})
        for bad in ("", "x", "[]", '{"tracks": 3}', None):
            self.assertEqual(lib.parse_mix(bad),
                             {"take": 1.0, "duck": 0.6, "tracks": {}})

    def test_ducking_turns_a_track_down_only_while_the_take_is_loud(self):
        lib = self.lib
        r = lib.RATE
        voice = np.zeros((2, r * 4), np.float32)
        voice[:, r:2 * r] = 0.5 * np.sin(np.arange(r) * 0.2)   # speech 1-2 s
        curve = lib.duck_curve(voice, 0.6)
        self.assertEqual(curve.shape[0], r * 4)
        self.assertGreater(float(curve[int(0.5 * r)]), 0.98)   # before
        self.assertAlmostEqual(float(curve[int(1.6 * r)]), 0.4, delta=0.05)
        self.assertGreater(float(curve[int(3.8 * r)]), 0.9)    # back up
        bed = np.zeros((2, r * 4), np.float32)
        lib.add(bed, np.ones((2, r * 4), np.float32), 0.0, 1.0, curve=curve)
        self.assertAlmostEqual(float(bed[0, int(1.6 * r)]), 0.4, delta=0.05)
        self.assertTrue((lib.duck_curve(voice, 0.0) == 1).all())

    def test_a_sound_is_mixed_in_at_its_time_and_never_clips(self):
        lib = self.lib
        sound = lib.load(str(self.starter / "weather" / "thunder_01.wav"))
        self.assertEqual(sound.shape[0], 2)
        self.assertAlmostEqual(sound.shape[1] / lib.RATE, 1.0, delta=0.01)
        bed = np.zeros((2, lib.RATE * 3), np.float32)
        lib.add(bed, sound, 1.0, 0.5)
        self.assertEqual(float(np.abs(bed[:, :lib.RATE - 10]).max()), 0.0)
        self.assertAlmostEqual(float(np.abs(bed).max()), 0.25, delta=0.02)
        lib.add(bed, sound, 2.5)                    # runs past the end: cut
        self.assertEqual(bed.shape[1], lib.RATE * 3)
        for _ in range(6):
            lib.add(bed, sound, 1.0)
        self.assertGreater(float(np.abs(bed).max()), 1.0)
        self.assertLessEqual(float(np.abs(lib.finish(bed)).max()), 0.851)
        mono = lib.fit_rate(np.ones((1, 22050), np.float32) * 0.2, 22050)
        self.assertEqual(mono.shape[0], 2)
        self.assertAlmostEqual(mono.shape[1] / lib.RATE, 1.0, delta=0.02)


class Region(unittest.TestCase):
    SQUARE = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]

    def test_a_marked_shape_becomes_a_mask_at_any_size(self):
        import json
        from cinemakit import region
        marks = region.parse(json.dumps(
            {"take": 2, "frame": 12, "shapes": [self.SQUARE]}))
        self.assertEqual((marks["take"], marks["frame"]), (2, 12))
        for w, h in ((200, 100), (480, 832)):
            m = region.mask(marks["shapes"], w, h)
            self.assertEqual(m.shape, (h, w))
            self.assertEqual(float(m[h // 2, w // 2]), 1.0)
            self.assertEqual(float(m[2, 2]), 0.0)
            self.assertAlmostEqual(float(m.mean()), 0.25, delta=0.02)

    def test_bad_or_empty_marks_are_no_marks(self):
        from cinemakit import region
        for text in ("", "   ", "not json", "{}", '{"take": 9, "shapes": []}',
                     '{"take": 1, "shapes": [[[0, 0], [1, 1]]]}',
                     '{"take": 1, "shapes": "x"}', None, 5):
            self.assertIsNone(region.parse(text), text)
        self.assertEqual(float(region.mask([], 32, 16).max()), 0.0)

    def test_points_outside_the_picture_are_pulled_to_its_edge(self):
        from cinemakit import region
        marks = region.parse(
            '{"take": 1, "shapes": [[[-5, -5], [9, -5], [9, 9], [-5, 9]]]}')
        self.assertEqual(float(region.mask(marks["shapes"], 40, 20).min()), 1.0)


class LineUp(unittest.TestCase):
    RATE = 16000

    def speech(self, seconds=4.0, seed=7):
        """Bursts of noise with gaps, like words."""
        rng = np.random.default_rng(seed)
        out = np.zeros(int(seconds * self.RATE), np.float32)
        t = 0.2
        while t < seconds - 0.4:
            length = rng.uniform(0.08, 0.35)
            a, b = int(t * self.RATE), int((t + length) * self.RATE)
            out[a:b] = rng.uniform(-1, 1, b - a) * rng.uniform(0.3, 0.9)
            t += length + rng.uniform(0.05, 0.3)
        return out[None, :]

    def test_the_same_words_are_found_where_they_sit(self):
        from cinemakit import sync
        take = self.speech()
        line = take[:, int(1.0 * self.RATE):int(3.0 * self.RATE)]
        offset, match = sync.line_up(take, self.RATE, line, self.RATE)
        self.assertAlmostEqual(offset, 1.0, delta=0.011)
        self.assertGreater(match, 0.6)

    def test_audio_that_starts_before_the_take_gets_a_negative_offset(self):
        from cinemakit import sync
        full = self.speech(5.0)
        take = full[:, int(0.75 * self.RATE):]
        offset, _ = sync.line_up(take, self.RATE, full, self.RATE)
        self.assertAlmostEqual(offset, -0.75, delta=0.011)

    def test_a_different_rate_and_a_quieter_voice_still_line_up(self):
        from cinemakit import sync
        take = self.speech()
        line = take[:, int(0.5 * self.RATE)::2] * 0.3      # half the rate
        offset, match = sync.line_up(take, self.RATE, line, self.RATE // 2)
        self.assertAlmostEqual(offset, 0.5, delta=0.011)
        self.assertGreater(match, 0.5)

    def test_unrelated_sound_and_silence_report_no_match(self):
        from cinemakit import sync
        _, match = sync.line_up(self.speech(seed=1), self.RATE,
                                self.speech(seed=99), self.RATE)
        self.assertLess(match, 0.35)
        self.assertEqual(sync.line_up(self.speech(), self.RATE,
                                      np.zeros((1, 8000), np.float32),
                                      self.RATE), (0.0, 0.0))


class Sound(Clips):
    def read(self, path):
        import wave
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / w.getframerate(), w.getnchannels(),                 w.getsampwidth()

    def test_the_sound_is_copied_at_the_clips_length(self):
        clip = self.clip("a_tone", fx.moving(48), audio="tone")
        out = self.root / "a_tone.wav"
        seconds = media.write_wav(clip, str(out))
        self.assertAlmostEqual(seconds, 2.0, delta=0.06)
        length, channels, width = self.read(out)
        self.assertAlmostEqual(length, seconds, places=3)
        self.assertEqual(width, 2)
        self.assertIn(channels, (1, 2))

    def test_a_trim_window_gives_exactly_that_much_sound(self):
        clip = self.clip("a_trim", fx.moving(72), audio="tone")
        out = self.root / "a_trim.wav"
        seconds = media.write_wav(clip, str(out), start=1.0, duration=1.0)
        self.assertAlmostEqual(seconds, 1.0, delta=0.001)

    def test_a_silent_file_writes_nothing(self):
        clip = self.clip("a_none", fx.moving(24))
        out = self.root / "a_none.wav"
        self.assertEqual(media.write_wav(clip, str(out)), 0.0)
        self.assertFalse(out.exists())


class Scenes(Clips):
    def three(self):
        return (fx.moving(30, seed=1) + fx.moving(40, seed=2,
                                                  tint=(0.5, 0.9, 1.3))
                + fx.moving(25, seed=3, tint=(1.3, 0.7, 0.5)))

    def test_three_shots_are_found_at_their_cuts(self):
        path = self.clip("three", self.three())
        sig = signals.measure(path, 24.0)
        got = scenes.detect(sig)
        self.assertEqual([(s.start_frame, s.end_frame) for s in got],
                         [(0, 30), (30, 70), (70, 95)])
        self.assertAlmostEqual(got[1].start_time, 30 / 24, places=2)
        self.assertAlmostEqual(got[-1].end_time, 95 / 24, places=2)

    def test_fast_action_in_one_shot_is_not_a_cut(self):
        path = self.clip("fast", fx.moving(60, speed=10))
        sig = signals.measure(path, 24.0)
        self.assertEqual(len(scenes.detect(sig)), 1)

    def test_scenes_cover_every_frame_once(self):
        path = self.clip("cover", self.three())
        sig = signals.measure(path, 24.0)
        got = scenes.detect(sig)
        self.assertEqual(got[0].start_frame, 0)
        self.assertEqual(got[-1].end_frame, len(sig))
        for a, b in zip(got, got[1:]):
            self.assertEqual(a.end_frame, b.start_frame)

    def test_a_shot_shorter_than_the_minimum_is_not_split_off(self):
        frames = fx.moving(40, seed=1) + fx.moving(3, seed=2,
                                                   tint=(0.5, 0.9, 1.3))
        sig = signals.measure(self.clip("runt", frames), 24.0)
        self.assertEqual(len(scenes.detect(sig, min_scene_frames=8)), 1)

    def blend(self, length, start, count=72):
        a = fx.moving(count, seed=1)
        b = fx.moving(count, seed=2, tint=(0.5, 0.9, 1.3))
        out = []
        for i in range(count):
            w = min(1.0, max(0.0, (i - start) / length))
            out.append((a[i] * (1 - w) + b[i] * w).astype(np.uint8))
        return out

    def through_black(self, other_side=True, count=72):
        a = fx.moving(count, seed=1)
        b = fx.moving(count, seed=2, tint=(0.5, 0.9, 1.3)) if other_side else a
        out = []
        for i in range(count):
            if i < 30:
                out.append(a[i])
            elif i < 40:
                out.append(_scale(a[i], 1 - (i - 30) / 10))
            elif i < 46:
                out.append(a[i] * 0)
            elif i < 56:
                out.append(_scale(b[i], (i - 46) / 10))
            else:
                out.append(b[i])
        return out

    def changes(self, name, frames, **kw):
        sig = signals.measure(self.clip(name, frames), 24.0)
        return [(t.kind, t.frame) for t in scenes.find_transitions(sig, **kw)]

    def test_a_dissolve_is_found_in_its_middle(self):
        (kind, frame), = self.changes("s_dissolve", self.blend(20, 26))
        self.assertEqual(kind, "dissolve")
        self.assertTrue(33 <= frame <= 39, frame)
        (kind, frame), = self.changes("s_quick", self.blend(8, 30))
        self.assertEqual(kind, "dissolve")
        self.assertTrue(32 <= frame <= 36, frame)

    def test_a_fade_through_black_starts_the_new_shot_in_the_black(self):
        (kind, frame), = self.changes("s_fade", self.through_black())
        self.assertEqual(kind, "fade")
        self.assertTrue(40 <= frame < 46, frame)

    def test_one_shot_dipping_to_black_and_back_is_one_shot(self):
        frames = self.through_black(other_side=False)
        self.assertEqual(self.changes("s_dip", frames), [])
        sig = signals.measure(self.clip("s_dip2", frames), 24.0)
        self.assertEqual(scenes.find_cuts(sig), [])     # ramps are not cuts

    def test_gradual_changes_can_be_switched_off(self):
        self.assertEqual(
            self.changes("s_off", self.blend(20, 26), gradual=False), [])

    def test_each_shot_says_how_it_opens(self):
        frames = self.blend(20, 26) + fx.moving(30, seed=3,
                                                tint=(1.3, 0.7, 0.5))
        sig = signals.measure(self.clip("s_opens", frames), 24.0)
        got = scenes.detect(sig)
        self.assertEqual([s.opens_with for s in got], ["", "dissolve", "cut"])
        self.assertEqual(got[-1].start_frame, 72)
        self.assertIn("opens_with", got[1].as_dict())

    def test_a_pan_and_fast_action_are_not_dissolves(self):
        self.assertEqual(self.changes("s_pan", _strip(fx.W, fx.H, 72, 6)), [])
        self.assertEqual(
            self.changes("s_fast", fx.moving(60, speed=10)), [])

    def test_measuring_twice_gives_the_same_answer(self):
        path = self.clip("twice", self.three())
        a = signals.measure(path, 24.0)
        b = signals.measure(path, 24.0)
        self.assertTrue(np.array_equal(a.hist, b.hist))
        self.assertEqual(scenes.find_cuts(a), scenes.find_cuts(b))




class Rescue(Clips):
    def parts(self, frames, name):
        info, sig, found = self.run_checks(self.clip(name, frames),
                                           flag_scene_changes=False)
        return rescue.sections(found, sig.times, info.fps), len(sig)

    def test_a_clean_take_is_one_usable_section(self):
        parts, total = self.parts(fx.moving(60), "r_clean")
        self.assertEqual([(s.start_frame, s.end_frame, s.usable)
                          for s in parts], [(0, total, True)])
        self.assertEqual(rescue.last_good_frame(parts), total - 1)

    def test_a_freeze_splits_the_take_and_every_frame_is_counted_once(self):
        frames = fx.moving(80)
        for i in range(30, 45):
            frames[i] = frames[29]
        parts, total = self.parts(frames, "r_freeze")
        self.assertEqual([(s.start_frame, s.end_frame, s.usable)
                          for s in parts],
                         [(0, 29, True), (29, 45, False), (45, 80, True)])
        self.assertEqual(sum(s.frames for s in parts), total)
        self.assertEqual(parts[1].reasons, ["frozen"])
        self.assertEqual(rescue.last_good_frame(parts), 28)

    def test_the_longest_usable_section_is_the_default_pick(self):
        frames = fx.moving(80)
        for i in range(30, 45):
            frames[i] = frames[29]
        parts, _ = self.parts(frames, "r_pick")
        self.assertEqual(rescue.choose(parts).index, 3)
        self.assertEqual(rescue.choose(parts, 1).index, 1)
        self.assertEqual(rescue.choose(parts, 2).usable, False)
        self.assertEqual(rescue.choose(parts, 99).index, 3)

    def test_edges_move_by_hand_but_never_leave_the_clip_or_go_empty(self):
        frames = fx.moving(80)
        for i in range(30, 45):
            frames[i] = frames[29]
        parts, total = self.parts(frames, "r_trim")
        first = parts[0]
        self.assertEqual(rescue.trim(first, total), (0, 29))
        self.assertEqual(rescue.trim(first, total, 5, 4), (5, 25))
        self.assertEqual(rescue.trim(first, total, -10, -3), (0, 32))
        self.assertEqual(rescue.trim(first, total, 500, 500), (79, 80))
        self.assertEqual(rescue.trim(parts[2], total, 0, -500), (45, 80))

    def test_a_take_that_opens_on_a_defect_has_no_good_frame_before_it(self):
        frames = fx.moving(60)
        for i in range(0, 5):
            frames[i] = np.zeros_like(frames[i])
        parts, _ = self.parts(frames, "r_open")
        self.assertFalse(parts[0].usable)
        self.assertEqual(rescue.last_good_frame(parts), -1)

    def test_a_take_that_is_still_all_the_way_through_is_not_cut_up(self):
        parts, total = self.parts([fx.texture(3)] * 40, "r_still")
        self.assertEqual([(s.start_frame, s.end_frame, s.usable)
                          for s in parts], [(0, total, True)])

    def test_the_report_names_what_is_left_out(self):
        frames = fx.moving(80)
        for i in range(30, 45):
            frames[i] = frames[29]
        parts, total = self.parts(frames, "r_report")
        pick = rescue.choose(parts)
        text = rescue.report(parts, (45, 80), total, pick, 24.0)
        self.assertIn("Output: frames 45-79 (35 frames", text)
        self.assertIn("45 frame(s) are not in the output", text)
        self.assertIn("flagged: frozen", text)
        self.assertIn("was not changed", text)


def _scale(frame, k):
    return np.clip(frame.astype(np.float32) * k, 0, 255).astype(np.uint8)


def _strip(w, h, count, speed=4, seed=1):
    """Moving footage at any size."""
    rng = np.random.default_rng(seed)
    small = rng.integers(40, 220, size=(h // 6 + 1,
                                        (w + count * speed) // 6 + 2, 3))
    big = np.kron(small, np.ones((6, 6, 1)))[:h].astype(np.uint8)
    return [big[:, i * speed:i * speed + w].copy() for i in range(count)]


class Validation(Clips):
    """Controlled clips: what must be reported, and what must not be."""

    def found(self, name, frames, **kw):
        th = kw.pop("th", {})
        return self.run_checks(self.clip(name, frames, **kw), **th)[2]

    def spans(self, found):
        return [(f.kind, f.level, f.start_frame, f.end_frame) for f in found]

    # -- intentional things that are not defects
    def test_a_fade_out_is_one_note_not_black_and_blur_warnings(self):
        frames = [_scale(f, max(0, 1 - max(0, i - 48) / 20))
                  for i, f in enumerate(fx.moving(72))]
        got = self.found("v_fade_out", frames)
        self.assertEqual(self.spans(got), [("fade", "note", 48, 71)])
        self.assertIn("Fades out to black", got[0].detail)
        self.assertEqual(quality.score(got), 97)

    def test_a_fade_in_is_one_note(self):
        frames = [_scale(f, min(1, i / 20))
                  for i, f in enumerate(fx.moving(72))]
        got = self.found("v_fade_in", frames)
        self.assertEqual([(f.kind, f.level) for f in got], [("fade", "note")])
        self.assertEqual(got[0].start_frame, 0)
        self.assertIn("Fades in from black", got[0].detail)

    def test_a_dip_to_black_between_two_halves_is_one_fade(self):
        frames = [_scale(f, min(1, abs(i - 36) / 18))
                  for i, f in enumerate(fx.moving(72))]
        got = self.found("v_dip", frames)
        self.assertEqual([(f.kind, f.level) for f in got], [("fade", "note")])
        self.assertIn("and back in", got[0].detail)

    def test_black_with_no_ramp_is_still_a_warning(self):
        frames = fx.moving(60)
        for i in range(20, 24):
            frames[i] = np.zeros_like(frames[i])
        got = self.found("v_abrupt", frames, th={"flag_scene_changes": False})
        self.assertEqual(self.spans(got), [("black", "warning", 20, 23)])

    def test_a_dissolve_between_two_shots_raises_nothing(self):
        a = fx.moving(72, seed=1)
        b = fx.moving(72, seed=2, tint=(0.5, 0.9, 1.3))
        frames = []
        for i in range(72):
            w = min(1.0, max(0.0, (i - 26) / 20))
            frames.append((a[i] * (1 - w) + b[i] * w).astype(np.uint8))
        self.assertEqual(self.found("v_dissolve", frames), [])

    def test_a_dark_scene_is_not_black_and_a_dim_stretch_is_not_soft(self):
        dark = [_scale(f, 0.12) for f in fx.moving(48)]
        self.assertEqual(self.found("v_dark", dark), [])
        dim = [_scale(f, 0.35) if 20 <= i < 40 else f
               for i, f in enumerate(fx.moving(60))]
        got = self.found("v_dim", dim, th={"flag_scene_changes": False})
        self.assertNotIn("blur", self.kinds(got))
        self.assertNotIn("black", self.kinds(got))

    def test_a_still_shot_and_a_slow_drift_are_not_freezes(self):
        still = self.found("v_still", [fx.texture(3)[:, :fx.W]] * 48)
        self.assertEqual([(f.kind, f.level) for f in still],
                         [("frozen", "note")])
        self.assertEqual(self.found("v_drift", _strip(fx.W, fx.H, 60, 1)), [])

    # -- fast motion is not a cut, a stutter or a blur
    def test_rapid_camera_movement_raises_nothing(self):
        self.assertEqual(
            self.found("v_pan", _strip(fx.W, fx.H, 60, speed=40)), [])
        whip = (fx.moving(30) + _strip(fx.W, fx.H, 12, speed=60)
                + fx.moving(30))
        self.assertEqual(self.found("v_whip", whip), [])

    def test_blur_inside_a_fast_pan_is_still_found(self):
        frames = [fx.blurred(f, 5) if 20 <= i < 40 else f
                  for i, f in enumerate(_strip(fx.W, fx.H, 60, speed=30))]
        got = self.found("v_pan_soft", frames)
        self.assertEqual(self.spans(got), [("blur", "warning", 20, 39)])

    # -- a take that holds, then moves: flagged, because it cannot be told
    #    from a freeze by measurement; the wording says what was measured
    def test_a_hold_before_motion_is_reported_as_frozen_frames(self):
        m = fx.moving(40)
        got = self.found("v_hold", [m[0]] * 30 + m)
        self.assertEqual(self.kinds(got), ["frozen"])
        self.assertIn("frozen for", got[0].detail)

    # -- sizes, lengths and frame rates
    def test_clean_footage_is_clean_at_every_size(self):
        for w, h in ((180, 320), (640, 360), (512, 512), (96, 64),
                     (1280, 720)):
            with self.subTest(size=f"{w}x{h}"):
                self.assertEqual(
                    self.found(f"v_{w}x{h}", _strip(w, h, 36)), [])

    def test_clean_footage_is_clean_at_every_frame_rate(self):
        for fps in (8, 12, 16, 25, 30, 60):
            with self.subTest(fps=fps):
                self.assertEqual(
                    self.found(f"v_fps{fps}", fx.moving(48), fps=fps), [])

    def test_defects_are_found_at_other_frame_rates_and_sizes(self):
        frames = fx.moving(48)
        frames[20] = frames[19]
        got = self.found("v_fps16_dup", frames, fps=16)
        self.assertEqual(self.spans(got), [("duplicate", "warning", 20, 20)])
        tall = _strip(180, 320, 60)
        for i in range(30, 45):
            tall[i] = tall[29]
        got = self.found("v_tall_freeze", tall, fps=30)
        self.assertEqual(self.spans(got), [("frozen", "warning", 29, 44)])
        self.assertAlmostEqual(got[0].start_time, 29 / 30, places=2)

    def test_very_short_and_long_clips(self):
        self.assertEqual(self.found("v_two", fx.moving(2)), [])
        self.assertEqual(self.found("v_five", fx.moving(5)), [])
        long = _strip(fx.W, fx.H, 600, speed=2)
        for i in range(500, 503):
            long[i] = np.zeros_like(long[i])
        got = self.found("v_long", long, th={"flag_scene_changes": False})
        self.assertEqual(self.spans(got), [("black", "warning", 500, 502)])

    def test_audio_does_not_change_what_is_found_in_the_picture(self):
        frames = fx.moving(60)
        for i in range(20, 24):
            frames[i] = np.zeros_like(frames[i])
        th = {"flag_scene_changes": False}
        silent = self.found("v_noaudio", frames, th=th)
        withtone = self.found("v_audio", frames, audio="tone", th=th)
        self.assertEqual(self.spans(silent), self.spans(withtone))

    def test_the_score_is_arithmetic_on_findings_and_says_so(self):
        self.assertEqual(quality.score([]), 100)
        frames = fx.moving(60)
        for i in range(20, 24):
            frames[i] = np.zeros_like(frames[i])
        got = self.found("v_score", frames, th={"flag_scene_changes": False})
        self.assertEqual(quality.score(got), 88)
        self.assertIn("not a verdict", quality.report(got))

    def test_a_fade_does_not_cut_a_take_up_for_rescue(self):
        frames = [_scale(f, max(0, 1 - max(0, i - 48) / 20))
                  for i, f in enumerate(fx.moving(72))]
        info, sig, got = self.run_checks(self.clip("v_fade_rescue", frames))
        parts = rescue.sections(got, sig.times, info.fps)
        self.assertEqual([(s.start_frame, s.end_frame, s.usable)
                          for s in parts], [(0, 72, True)])

if __name__ == "__main__":
    unittest.main()

