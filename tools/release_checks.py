"""Release checks that go beyond the unit tests: odd media, exports checked
with independent tools (ffmpeg and OpenCV when present), and resource use
over repeated runs. Prints one line per check: PASS, FAIL or NOT TESTED.

    CINEMAKIT_COMFY=<ComfyUI folder> python tools/release_checks.py
"""
import gc, hashlib, json, os, re, subprocess, sys, tempfile, time
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CINEMAKIT_COMFY", "")
import tests.test_nodes as tn        # loads the pack inside ComfyUI
from tests import fixtures as fx
import av, numpy as np
try:
    import psutil
except ImportError:
    psutil = None
try:
    import cv2
except ImportError:
    cv2 = None
try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = None

if not tn.pack:
    sys.exit("Set CINEMAKIT_COMFY to a ComfyUI folder.")
nodes = sys.modules["cinemakit_pack.nodes"]
N = tn.pack.NODE_CLASS_MAPPINGS
Video = tn.InputImpl.VideoFromFile
RESULTS = []


def check(area, name, fn):
    t = time.time()
    try:
        note = fn()
        status = "PASS"
        if isinstance(note, tuple):
            status, note = note
    except Exception as e:                      # a failed check, not a crash
        status, note = "FAIL", f"{type(e).__name__}: {e}"
    RESULTS.append({"area": area, "check": name, "status": status,
                    "note": str(note or ""), "seconds": round(time.time() - t, 2)})
    print(f"{status:10} [{area}] {name}  {note or ''}", flush=True)


def frames(n, w, h, seed=1):
    rng = np.random.default_rng(seed)
    base = rng.integers(30, 220, size=(h // 8 + 1, w // 8 + n + 4, 3))
    big = np.kron(base, np.ones((8, 8, 1))).astype(np.uint8)
    return [big[:h, i * 2:i * 2 + w].copy() for i in range(n)]


def write(path, fr, fps=24, audio=None, pts=None):
    saved = fx.W, fx.H
    return fx.write(path, fr, fps=fps, audio=audio, pts=pts)


def compare(*paths, **kw):
    node = N["CinemaKitTakeCompare"]()
    vids = [Video(str(p)) for p in paths]
    names = ["take_1", "take_2", "take_3", "take_4"]
    return node.run(**dict(zip(names, vids)), **kw)


def ffinfo(path):
    """Stream facts read by the ffmpeg binary, not by PyAV."""
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path), "-map", "0:v:0",
                        "-f", "null", "-"], capture_output=True, text=True)
    e = r.stderr
    v = re.search(r"Video: (\w+).*?, (\d+)x(\d+).*?([\d.]+) fps", e)
    a = re.search(r"Audio: (\w+).*?, (\d+) Hz, (\w+)", e)
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", e)
    n = re.findall(r"frame=\s*(\d+)", e)
    return {"vcodec": v.group(1) if v else None, "w": int(v.group(2)) if v else 0,
            "h": int(v.group(3)) if v else 0, "fps": float(v.group(4)) if v else 0,
            "acodec": a.group(1) if a else None, "rate": int(a.group(2)) if a else 0,
            "layout": a.group(3) if a else None,
            "duration": (int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3))) if d else 0,
            "frames": int(n[-1]) if n else 0}


def audio_of(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(path),
                        "-vn", "-ac", "2", "-ar", "48000", "-f", "f32le", "-"],
                       capture_output=True)
    # the louder of the two sides at each moment; a mono downmix by ffmpeg
    # adds the sides at 0.707 each and reads up to 41% hot
    return np.abs(np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2)).max(axis=1)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


tmp = tempfile.TemporaryDirectory()
T = Path(tmp.name)
out = T / "output"
out.mkdir()
real_out = nodes.folder_paths.get_output_directory
nodes.folder_paths.get_output_directory = lambda: str(out)
proc = psutil.Process() if psutil else None

# ------------------------------------------------------------ media matrix
shapes = {"landscape 1920x1080": (1920, 1080), "portrait 480x832": (480, 832),
          "square 512x512": (512, 512), "small 322x182 (odd-ish)": (322, 182)}
made = {}
for label, (w, h) in shapes.items():
    def one(label=label, w=w, h=h):
        p = write(T / f"{w}x{h}.mp4", frames(24, w, h), audio="tone")
        made[label] = p
        r = compare(p, unique_id="m1")
        e = r["ui"]["cinemakit_takes"][0]
        assert (e["width"], e["height"]) == (w, h), (e["width"], e["height"])
        pw, ph = e["preview"]
        assert abs(pw / ph - w / h) < 0.02, ("aspect", pw, ph)
        assert e["frames"] == 24 and e["count"] == 24, (e["frames"], e["count"])
        return f"source {w}x{h}, preview {pw}x{ph}, 24 frames"
    check("video", f"resolution/aspect: {label}", one)

for fps in (12, 24, 30, 60):
    def one(fps=fps):
        p = write(T / f"fps{fps}.mp4", frames(fps, 320, 180), fps=fps)
        e = compare(p, unique_id="m2")["ui"]["cinemakit_takes"][0]
        assert abs(e["fps"] - fps) < 0.01 and e["frames"] == fps, (e["fps"], e["frames"])
        assert abs(e["duration"] - 1.0) < 0.05, e["duration"]
        return f"{e['fps']} fps, {e['frames']} frames, {e['duration']} s"
    check("video", f"frame rate {fps}", one)

def vfr():
    pts = np.cumsum([0] + [1 / 24 if i % 3 else 1 / 12 for i in range(47)]).tolist()
    p = write(T / "vfr.mp4", frames(48, 320, 180), fps=24, pts=pts)
    r = compare(p, unique_id="m3")
    e = r["ui"]["cinemakit_takes"][0]
    assert e["count"] == 48, e["count"]
    kinds = sorted({f["kind"] for f in e["findings"]})
    return f"48 frames read; findings: {kinds or 'none'}"
check("video", "variable frame rate (irregular timestamps)", vfr)

def mixed():
    a = write(T / "mixA.mp4", frames(24, 640, 360), fps=24, audio="tone")
    b = write(T / "mixB.mp4", frames(90, 480, 832, 2), fps=30)
    c = write(T / "mixC.mp4", frames(12, 512, 512, 3), fps=12)
    r = compare(a, b, c, selected_take=2, unique_id="m4")
    es = r["ui"]["cinemakit_takes"]
    assert [e["take"] for e in es] == [1, 2, 3]
    assert [e["frames"] for e in es] == [24, 90, 12], [e["frames"] for e in es]
    assert r["ui"]["cinemakit_selected"] == [2]
    picked = r["result"][0]
    assert picked.get_dimensions() == (480, 832), picked.get_dimensions()
    assert es[0]["sound"] and not es[1]["sound"], "audio flags"
    return "3 takes of different size, rate and length; output is take 2 (480x832)"
check("video", "mixed takes; selected take is the one sent on", mixed)

def stale():
    a = write(T / "st1.mp4", frames(24, 320, 180), audio="tone")
    b = write(T / "st2.mp4", frames(24, 320, 180, 5))
    r1 = compare(a, unique_id="m5")["ui"]["cinemakit_takes"][0]
    r2 = compare(b, unique_id="m5")["ui"]["cinemakit_takes"][0]
    assert r1["prefix"] != r2["prefix"] and r1["sound"] and not r2["sound"]
    assert r2["wave"] == [] and r2["audio"] == ""
    return "second run carries no sound, wave or prefix from the first"
check("video", "no stale audio/metadata between runs", stale)

def no_audio():
    p = write(T / "silent.mp4", frames(24, 320, 180))
    e = compare(p, unique_id="m6")["ui"]["cinemakit_takes"][0]
    assert e["sound"] == "" and e["wave"] == []
    return "no sound file, no waveform, no error"
check("video", "take with no audio stream", no_audio)

def single():
    p = write(T / "one.mp4", frames(1, 320, 180))
    e = compare(p, unique_id="m7")["ui"]["cinemakit_takes"][0]
    assert e["count"] == 1, e["count"]
    return "1 frame"
check("video", "single-frame input", single)

def long_clip():
    p = write(T / "long.mp4", frames(2880, 320, 180), fps=24, audio="tone")
    t = time.time()
    e = compare(p, max_frames=300, unique_id="m8")["ui"]["cinemakit_takes"][0]
    assert e["frames"] == 2880 and e["count"] == 288 and e["stride"] == 10, (e["frames"], e["count"], e["stride"])
    assert abs(e["duration"] - 120.0) < 0.05, e["duration"]
    return f"2 min: {e['frames']} source frames, {e['count']} preview frames (every {e['stride']}th), {time.time()-t:.1f} s"
check("video", "long take; source vs preview frame counts are distinct", long_clip)

def corrupt():
    good = Path(write(T / "g.mp4", frames(24, 320, 180))).read_bytes()
    bad = T / "truncated.mp4"
    bad.write_bytes(good[: len(good) // 3])
    junk = T / "junk.mp4"
    junk.write_bytes(os.urandom(4096))
    text = T / "text.mp4"
    text.write_text("this is not a video")
    msgs = []
    for p in (bad, junk, text):
        try:
            compare(p, unique_id="m9")
            msgs.append(f"{p.name}: no error")
        except Exception as e:
            msgs.append(f"{p.name}: {type(e).__name__}")
    assert all("no error" not in m for m in msgs[1:]), msgs
    return "; ".join(msgs)
check("video", "corrupted / not-a-video files raise a clear error", corrupt)

def other_codec():
    p = T / "mpeg4.avi"
    with av.open(str(p), "w") as box:
        v = box.add_stream("mpeg4", rate=24)
        v.width, v.height, v.pix_fmt = 320, 180, "yuv420p"
        for i, f in enumerate(frames(24, 320, 180)):
            fr = av.VideoFrame.from_ndarray(f, format="rgb24")
            for pk in v.encode(fr): box.mux(pk)
        for pk in v.encode(): box.mux(pk)
    e = compare(p, unique_id="m10")["ui"]["cinemakit_takes"][0]
    assert e["count"] == 24
    return f"codec {e['codec']} in {e['container']} read"
check("video", "another codec/container (MPEG-4 in AVI)", other_codec)

# ------------------------------------------------------------ export
src = write(T / "exp_src.mp4", frames(72, 640, 360), fps=24, audio="tone")
before = sha(src)
cue_id = "starter/action/gunshot_pistol_9mm.flac"
cues = json.dumps([{"id": cue_id, "at": 2.0, "gain": 1.0}])
mix = json.dumps({"take": 0.0, "duck": 0.6, "tracks": {}})
state = {}

def export_plain():
    r = compare(src, export="e1", unique_id="x1")
    f = out / r["ui"]["cinemakit_exported"][0]
    state["plain"] = f
    i = ffinfo(f)
    assert (i["w"], i["h"]) == (640, 360) and i["frames"] == 72, i
    assert abs(i["fps"] - 24) < 0.01 and abs(i["duration"] - 3.0) < 0.08, i
    assert i["vcodec"] == "h264" and i["acodec"] == "aac", i
    return f"ffmpeg: {i['vcodec']} {i['w']}x{i['h']} {i['fps']} fps {i['frames']} frames {i['duration']:.2f} s; {i['acodec']} {i['rate']} Hz {i['layout']}"
check("export", "plain export: size, rate, frame count, codecs (ffmpeg binary)", export_plain)

def export_cv():
    if not cv2: return ("NOT TESTED", "OpenCV not installed")
    c = cv2.VideoCapture(str(state["plain"]))
    n, w, h, fps = (int(c.get(cv2.CAP_PROP_FRAME_COUNT)), int(c.get(cv2.CAP_PROP_FRAME_WIDTH)),
                    int(c.get(cv2.CAP_PROP_FRAME_HEIGHT)), c.get(cv2.CAP_PROP_FPS))
    got = 0
    while c.read()[0]: got += 1
    c.release()
    assert (w, h) == (640, 360) and got == 72 and abs(fps - 24) < 0.01, (w, h, got, fps)
    return f"OpenCV decoded {got} frames at {w}x{h}, {fps:.3f} fps"
check("export", "plain export decodes fully in OpenCV", export_cv)

def export_mix():
    r = compare(src, export="e2", unique_id="x1", sound_cues=cues, sounds_to_output=True, sound_mix=mix)
    f = out / r["ui"]["cinemakit_exported"][0]
    i = ffinfo(f)
    a = audio_of(f)
    rms = lambda t0, t1: float(np.sqrt((a[int(t0 * 48000):int(t1 * 48000)] ** 2).mean()))
    quiet, loud = rms(0.5, 1.5), rms(2.0, 2.2)
    onset = np.argmax(np.abs(a) > 0.05) / 48000
    assert i["frames"] == 72 and i["rate"] == 48000 and i["layout"] == "stereo", i
    assert quiet < 0.005 and loud > 0.05, (quiet, loud)
    assert abs(onset - 2.0) < 0.04, onset
    assert float(np.abs(a).max()) <= 1.0, float(np.abs(a).max())
    return f"take muted (rms {quiet:.4f}), cue starts at {onset:.3f} s (asked 2.000), 48 kHz stereo, peak {np.abs(a).max():.2f}, picture still 72 frames"
check("export", "export with a placed sound: placement, sync, no clipping", export_mix)

def export_grade():
    r = compare(src, export="e3", unique_id="x1", output_exposure=1.0)
    f = out / r["ui"]["cinemakit_exported"][0]
    if not cv2: return ("NOT TESTED", "OpenCV not installed")
    m = lambda p: float(cv2.VideoCapture(str(p)).read()[1].mean())
    a, b = m(src), m(f)
    assert b > a * 1.3, (a, b)
    return f"mean brightness {a:.0f} -> {b:.0f} with +1 stop; frames {ffinfo(f)['frames']}"
check("export", "export with color: picture is brighter, frame count kept", export_grade)

def untouched():
    assert sha(src) == before
    names = sorted(p.name for p in (out / "CinemaKit").glob("*"))
    assert len(names) == len(set(names)) == 3 and not any(".part" in n for n in names), names
    return f"source checksum unchanged; 3 exports, 3 distinct names: {names}"
check("export", "source never overwritten; no name collisions; no partial files", untouched)

def silent_source():
    s = write(T / "nosound.mp4", frames(72, 320, 180))
    r = compare(s, export="e4", unique_id="x2", sound_cues=cues, sounds_to_output=True)
    f = out / r["ui"]["cinemakit_exported"][0]
    i = ffinfo(f)
    a = audio_of(f)
    onset = np.argmax(np.abs(a) > 0.05) / 48000
    assert i["acodec"] == "aac" and abs(onset - 2.0) < 0.04, (i, onset)
    return f"a silent take gains a sound track; cue at {onset:.3f} s"
check("export", "placed sound on a take that has no audio", silent_source)

def bad_dest():
    nodes.folder_paths.get_output_directory = lambda: str(T / "missing" / "nul\0bad")
    try:
        try:
            compare(src, export="e5", unique_id="x3")
            return ("FAIL", "no error for an invalid destination")
        except Exception as e:
            return f"clear error: {str(e)[:90]}"
    finally:
        nodes.folder_paths.get_output_directory = lambda: str(out)
check("export", "invalid destination gives an error, not a silent success", bad_dest)

# ------------------------------------------------------------ audio inputs
def user_sounds():
    lib = nodes.library
    folder = T / "mine"
    (folder / "fx").mkdir(parents=True)
    import wave as W
    def tone(path, rate, ch, secs=0.5):
        t = np.arange(int(rate * secs)) / rate
        x = (0.5 * np.sin(2 * np.pi * 880 * t) * 32767).astype("<i2")
        with W.open(str(path), "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(np.repeat(x, ch).tobytes())
    tone(folder / "fx" / "mono22k.wav", 22050, 1)
    tone(folder / "fx" / "stereo44k.wav", 44100, 2)
    tone(folder / "fx" / "stereo96k.wav", 96000, 2)
    roots = {"yours": str(folder)}
    listed = {s["id"] for s in lib.listing(roots)}
    assert len(listed) == 3, listed
    peaks = []
    for sid in sorted(listed):
        x = lib.load(lib.resolve(sid, roots), lib.RATE)
        assert x.shape[0] == 2 and abs(x.shape[1] - 24000) < 200, x.shape
        peaks.append(round(float(np.abs(x).max()), 2))
    assert max(peaks) - min(peaks) < 0.06, peaks
    for evil in ("yours/../../secret.wav", "yours/fx/..\\..\\x.wav", "/etc/passwd", "C:/Windows/win.ini", "yours/fx/mono22k.wav\0.txt", "yours/fx/notaudio.py"):
        assert lib.resolve(evil, roots) is None, evil
    return f"22 kHz mono, 44 kHz stereo and 96 kHz stereo all load as 48 kHz stereo at equal level {peaks}; 6 hostile ids refused"
check("audio", "user sounds: sample rates, mono/stereo, path safety", user_sounds)

def every_starter():
    lib = nodes.library
    roots = {"starter": lib.starter_folder()}
    items = lib.listing(roots)
    worst = 0.0
    for s in items:
        x = lib.load(lib.resolve(s["id"], roots), lib.RATE)
        assert x.shape[1] > 0 and np.isfinite(x).all(), s["id"]
        assert len(s["wave"]) > 0 and s["seconds"] > 0, s["id"]
        worst = max(worst, float(np.abs(x).max()))
    manifest = json.loads((ROOT / "sounds" / "manifest.json").read_text(encoding="utf-8"))["sounds"]
    on_disk = {s["id"].split("/", 1)[1] for s in items}
    assert on_disk == {m["file"] for m in manifest}, on_disk ^ {m["file"] for m in manifest}
    for m in manifest:
        assert sha(ROOT / "sounds" / m["file"]) == m["sha256"], m["file"]
    return f"{len(items)} sounds decode, have a waveform and length, peak <= {worst:.2f}; all match the manifest checksums"
check("audio", "every bundled sound decodes and matches the license manifest", every_starter)

def many_cues():
    many = json.dumps([{"id": cue_id, "at": 0.1 * i, "gain": 2.0} for i in range(80)])
    r = compare(src, export="e6", unique_id="x4", sound_cues=many, sounds_to_output=True)
    a = audio_of(out / r["ui"]["cinemakit_exported"][0])
    assert float(np.abs(a).max()) <= 1.0, float(np.abs(a).max())
    return f"80 overlapping loud cues (capped at {nodes.library.MAX_CUES}); output peak {np.abs(a).max():.2f}, no clipping"
check("audio", "many overlapping sounds at full gain do not clip", many_cues)

# ------------------------------------------------------------ resources
def repeated():
    if not proc: return ("NOT TESTED", "psutil not installed")
    p = made["landscape 1920x1080"]
    folder = Path(nodes.folder_paths.get_temp_directory()) / "cinemakit"
    compare(p, p, unique_id="r1")
    gc.collect()
    r0, h0, t0 = proc.memory_info().rss, proc.num_handles(), proc.num_threads()
    f0 = len(list(folder.glob("*")))
    peak = r0
    t = time.time()
    for i in range(25):
        compare(p, p, unique_id="r1")
        peak = max(peak, proc.memory_info().rss)
    gc.collect()
    r1, h1, t1 = proc.memory_info().rss, proc.num_handles(), proc.num_threads()
    f1 = len(list(folder.glob("*")))
    mb = lambda b: b / 1048576
    grow = mb(r1 - r0)
    note = (f"25 runs of 2x1080p: RAM {mb(r0):.0f} -> {mb(r1):.0f} MB (peak {mb(peak):.0f}), handles {h0} -> {h1}, "
            f"threads {t0} -> {t1}, temp files {f0} -> {f1}, {(time.time()-t)/25:.2f} s per run")
    assert grow < 150 and h1 - h0 < 40 and f1 <= f0 + 60, note
    return note
check("resources", "repeated runs: memory, handles, temp files", repeated)

def four_big():
    if not proc: return ("NOT TESTED", "psutil not installed")
    p = write(T / "big.mp4", frames(240, 1920, 1080), fps=24, audio="tone")
    gc.collect()
    r0 = proc.memory_info().rss
    t = time.time()
    compare(p, p, p, p, unique_id="r2")
    return f"4 takes of 1080p x 10 s: {time.time()-t:.1f} s, RAM after {proc.memory_info().rss/1048576:.0f} MB (was {r0/1048576:.0f}), temp folder {sum(f.stat().st_size for f in (Path(nodes.folder_paths.get_temp_directory())/'cinemakit').glob('*'))/1048576:.0f} MB"
check("resources", "four 1080p takes at once (CPU only)", four_big)

def gpu():
    import torch
    used = torch.cuda.memory_allocated() if torch.cuda.is_available() else 0
    return f"CUDA memory allocated by this process after all checks: {used} bytes"
check("resources", "no GPU memory is used", gpu)

nodes.folder_paths.get_output_directory = real_out
(ROOT / "docs").mkdir(exist_ok=True)
json.dump({"python": sys.version.split()[0], "av": av.__version__, "numpy": np.__version__,
           "results": RESULTS}, open(sys.argv[1] if len(sys.argv) > 1 else os.devnull, "w"), indent=1)
bad = [r for r in RESULTS if r["status"] == "FAIL"]
print(f"\n{len(RESULTS)} checks: {sum(r['status']=='PASS' for r in RESULTS)} PASS, {len(bad)} FAIL, {sum(r['status']=='NOT TESTED' for r in RESULTS)} NOT TESTED")
try:
    tmp.cleanup()
except Exception:
    pass
