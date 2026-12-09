# CinemaKit

Free, open-source video review, quality inspection and audio finishing
tools for ComfyUI, for people making films with AI.

Render four takes, watch them side by side in exact frame sync, see which
ones have a frozen or black frame before you waste time on them, add
sound, and send the one you pick down the line. No model to download, no
API key, nothing to pay.

Comparing takes, the quality checks and color need no account. The sound
library, the mixer and Export video ask for a free ComfyPromptLab account
the first time you open them. See [Your account](#your-account).

![Take Compare: the selected take, four takes in sync, the timeline with quality markers, and the report panels](docs/take-compare-review.jpg)

![The sound library, mixer and placed sounds on the timeline](docs/take-compare-sounds.jpg)

## The nodes

All four take and return ComfyUI's native `VIDEO`, so they sit between the
built-in **Load Video** and **Save Video** nodes.

### Take Compare

Two to four takes in one review screen.

- **Exact sync.** Every take shows the frame for the same moment, always.
  Step one frame at a time and they all step together.
- **Five views.** Grid (2 x 2), Side by side, Wipe (drag the line),
  Differences (orange marks where two versions of a shot differ), Solo.
- **Timeline.** Scenes, a filmstrip, and each take's quality warnings as
  labeled markers. Click a marker to jump to the first affected frame.
  Scroll to zoom, double-click to reset.
- **What each take is.** Seed, model, prompt, resolution and frame rate
  read from the file, a quality report, and a score for sorting.
- **Pick one.** Tick a take and it becomes the node's output on the next
  run. Your choice is saved with the workflow.
- **Sound.** The take in focus plays its audio in step with the picture,
  at 1x, 0.5x and 0.25x. Focus another take to hear that one. M mutes.
- **Your own audio.** Connect any AUDIO (a voice line, music, an effect)
  to the `audio` input and hear it against every take. Switch between it
  and the take's own sound with one button. **Use your audio on the
  output** puts it on the output video in place of the take's sound; the
  picture is copied, not re-encoded, and the original file is not changed.
- **Line it up.** Nudge your audio earlier or later one frame at a time
  (`,` and `.`), or press **Line up** to slide it to where it best matches
  the take's own sound, for example a new voice over a scratch track.
  This moves the audio in time and nothing else. CinemaKit does not
  regenerate mouth movement: if the words were spoken at a different pace,
  the lips will not match however the audio is placed.
- **Sounds.** Press **Sounds** for a library of sound effects. Hear one,
  then drag it onto the timeline or press **+** to place it at the
  playhead. Drag a placed sound to move it, drag its right edge to shorten it, set
  how loud it is, and press
  **Use sounds on the output** to mix them into the output video's sound
  on the next run. Your own sounds go in ComfyUI's
  `input/cinemakit_sounds` folder (wav, flac, ogg, mp3, m4a) and show up
  beside the starter set. The take's file is never changed.
- **Mixer and ducking.** A fader for the take's own audio and one for each
  group of placed sounds. Tick **Duck under the take** and that group
  drops while the take's audio is loud, then comes back. Overlapping
  sounds stack on their own lines.
- **Export video.** One button writes the starred take, with the color
  and sound exactly as they are now, to `output/CinemaKit/`. It asks
  first, and offers a reset.
- **Enhance.** Upscaling is not in this pack. The **Enhance** button says
  so and links to ComfyPromptLab Studio, the paid app it will be part of
  (coming soon). The link opens only if you press it.
- **Starter sounds.** 69 CC0 sounds ship in `sounds/`: ambience, weather,
  foley, action and animals. Authors and sources are in
  [sounds/CREDITS.md](sounds/CREDITS.md).
- **Mark an area.** Press **Mark area** and circle part of the picture, a
  hand that came out wrong for example. The node sends it out as
  `region_mask` (and `region_mask_per_frame` for video tools), with the
  frame you drew on as `region_frame`, for any
  inpainting or image-editing node you already use. CinemaKit marks where;
  it does not repaint anything itself. The marks are saved with the
  workflow.
- **Full size when you stop.** Playback uses light preview frames; a
  paused frame is replaced by the take's own full-size frame, and the
  readout says so.
- **Color view.** Exposure, gamma and single channels (R, G, B, luma) for
  looking into shadows and highlights. It is a view until you press
  **Save to output**: from the next run the node then outputs a graded
  copy of the picked take (exposure and gamma; same frames, same sound).
  The original file is never changed, and with nothing saved the output
  is the original, untouched. Your settings are kept with the workflow.
- **Full screen** fills the ComfyUI window; Esc leaves.

![Grid view](docs/take-compare-grid.jpg)

Keys: Space play, Left/Right one frame (Shift for ten), Home/End,
1-4 focus a take, Enter pick it, G S W D views, P next pair, L loop,
M sound, C color view, F full screen.

### Quality Inspector

Checks one clip and reports, with the time and frame of each finding:

black frames, frozen picture, repeated frames, brightness flicker, soft
stretches, a cut inside what should be one shot, gaps in the timestamps,
missing or silent audio, audio longer or shorter than the picture.

Fades are recognized and reported as fades, not as defects. A shot where
nothing is meant to move is a note, not a warning. Outputs a text report,
pass/fail, a warning count, a contact sheet of the findings, and JSON.

### Take Rescue

A take with a freeze in the middle still has good footage on either side.
Take Rescue splits the take into usable stretches and flagged ones, and
outputs the stretch you choose with its first frame, last frame, and the
last good frame before the first problem, ready to continue from.

![Take Rescue map](docs/take-rescue-map.png)

It does not generate, repair or re-encode anything. The output is a
trimmed view of the same file, the original is not changed, and the report
names every frame that was left out.

### Scene Detector

Finds hard cuts, dissolves and fades through black without a model,
shows every shot on a filmstrip, and outputs the shot you pick with its
first and last frame. Each shot in the JSON says how it opens (cut,
dissolve or fade). Turn `gradual_transitions` off for hard cuts only.

It measures; it does not understand pictures. Model-based detectors can
find transitions it misses, such as wipes or a dissolve between two
shots with the same colors.

## Install

CinemaKit is in the [Comfy Registry](https://registry.comfy.org/publishers/comfypromptlab/nodes/comfyui-cinemakit)
as `comfyui-cinemakit`. With the Comfy command line:

```
comfy node install comfyui-cinemakit
```

Or search for **CinemaKit** in ComfyUI Manager once the Registry has
finished reviewing the current version. Or install it by hand:

```
cd ComfyUI/custom_nodes
git clone https://github.com/comfypromptlab/ComfyUI-CinemaKit
```

Restart ComfyUI. There is nothing to `pip install`: CinemaKit uses only
what ComfyUI already ships with (PyAV, NumPy, Pillow, PyTorch).

## Updating

CinemaKit never updates itself and never checks for updates. To get a new
version:

- **Installed with git:** run `git pull` inside
  `ComfyUI/custom_nodes/ComfyUI-CinemaKit`, then restart ComfyUI and reload
  the browser tab.
- **Installed from a zip:** delete the folder, unpack the new release in its
  place, then restart ComfyUI.

Your sign-in, saved workflows and exported videos are not touched by an
update. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## What it runs on

| | Tested | Not tested |
|---|---|---|
| ComfyUI | 0.39.2 (frontend 1.53.10), including a bare copy with no other node packs | older and newer versions. It needs the native `VIDEO` type (the built-in Load Video node) |
| Operating system | Windows 11 | Linux, macOS. The core tests are set up to run on Ubuntu in GitHub Actions; the ComfyUI side has not been run there |
| Python | 3.12 | 3.10, 3.11, 3.13 |
| Browser | Microsoft Edge (Chromium) | Firefox, Safari |
| Hardware | one workstation, with the graphics card hidden from the tests | low-memory machines. Measured peak use is in [What it costs to run](#what-it-costs-to-run) |

It was tested next to KJNodes, WanVideoWrapper, Frame-Interpolation,
easy-use and others on the same install. VideoHelperSuite and rgthree
were not installed on the test machine.

## Uninstall

Delete the `ComfyUI/custom_nodes/ComfyUI-CinemaKit` folder and restart
ComfyUI. CinemaKit changes no other file. Your exports stay in
`output/CinemaKit/`, and your own sounds in `input/cinemakit_sounds/`.
To forget the account on this computer, press **Account > Sign out**
first.

## Troubleshooting

- **The nodes are missing.** Restart ComfyUI and look for
  `ComfyUI-CinemaKit` in the startup log. `IMPORT FAILED` there means your
  ComfyUI is older than the native `VIDEO` type; update ComfyUI.
- **The player is empty.** Connect at least one video to `take_1` and run
  the workflow. The player fills when the run finishes.
- **No sound in the player.** Check the speaker button in the player and
  the tab's own mute. A take with no audio stream shows no waveform.
- **The sign-in box says it could not reach ComfyPromptLab.** Signing in
  needs the internet once. Everything else works offline.
- **The sign-in email has a link and no code.** Use a password instead:
  press **Create free account**, open the link in that email, then **Sign in**.
- **An export did not finish.** The player says why. No file is written
  on a failed export, and the take is never changed.

## Known limits

- Tested on Windows only, on one machine. See the table above.
- Sign-in was tested up to the account service's answer (a wrong password
  is refused, the form and the lock work). Creating an account and
  receiving the emails was not run by the developers before release.
- The lock on Sounds and Export is in the player. CinemaKit is open
  source, so it is not a security boundary and is not meant to be one.
- The image-AI fix example workflow has never been run by the developers.
- The sounds were chosen by description, length and loudness, not by ear.
- Very long takes are previewed by skipping frames (the player says how
  many). Checks always read every frame.
- Lip movement is never regenerated. Line up moves the audio only.

## Reporting bugs

Open an issue at
https://github.com/comfypromptlab/ComfyUI-CinemaKit/issues with your
ComfyUI version, operating system, and what you did. See
[SUPPORT.md](SUPPORT.md). For a security problem, see
[SECURITY.md](SECURITY.md) instead.

## Example workflows

In `example_workflows/`; drag one onto the ComfyUI canvas.

| File | What it does |
|---|---|
| `compare_takes.json` | Four takes into Take Compare; the picked take is saved |
| `inspect_and_rescue.json` | Inspect a take, save its longest usable stretch and the last good frame |
| `split_into_shots.json` | Cut an edit into shots; save one with its first and last frame |
| `fix_marked_area_video.json` | Circle an area in Take Compare and have the open Wan 2.1 VACE model redraw only that area across the frames. Needs that model on your machine. Run by us on one clip: the rest of the picture stayed as it was. How good the redraw looks depends on the model and your prompt. |
| `fix_marked_frame_image_ai.json` | Send one circled frame to Nano Banana or ChatGPT image through ComfyUI's own partner nodes, with your ComfyUI sign-in and your credits. Fixes one frame, not the video. **Not run by us.** |

## Use it from an AI assistant

`cinemakit_assistant.py` lets Claude Desktop, Claude Code, Codex, Cursor
and other assistants that can use local tools run the same checks: ask
"which of these takes are technically clean?" and get a ranked, timed
answer. For the ChatGPT app and other chat websites it prints a report
you can paste in. Read-only, local files only, no network. Setup is a few
lines: see [docs/ASSISTANTS.md](docs/ASSISTANTS.md).

## What it costs to run

CinemaKit does not use the graphics card at all, so it works the same on
any GPU, or none, and takes no VRAM from the models in your workflow.

Measured on one Windows machine (peak extra system memory, and time):

| Clip | Quality Inspector | Take Rescue | Take Compare, 4 takes |
|---|---|---|---|
| 480 x 832, 81 frames | 165 MB, 0.7 s | 173 MB, 1.2 s | 175 MB, 4.7 s |
| 1920 x 1080, 240 frames | 246 MB, 1.4 s | 262 MB, 2.8 s | 254 MB, 12 s |
| 3840 x 2160, 48 frames | 557 MB, 0.6 s | 634 MB, 1.6 s | 574 MB, 4.3 s |

Memory does not grow with repeated runs (25 runs in a row stayed within
13 MB), and Take Compare deletes its older preview frames as it goes.

## What the checks are, and are not

Every finding is a measurement on the picture: this frame is black, these
frames are identical, brightness jumped and came back. The score is
`100 - 12 per warning - 3 per note`, there so takes can be sorted at a
glance.

Neither is a judgment of the shot. A take that scores 100 passed these
checks and nothing more; a flagged hold may be exactly what you meant.
The limits are written down in
[docs/QUALITY-VALIDATION.md](docs/QUALITY-VALIDATION.md), next to the
controlled clips each check is tested against.

## Your account

The sound library, the mixer and Export video need a free ComfyPromptLab
account. You sign in once per computer, in the player.

- **What is sent:** your email address and password (or the code from the
  email), straight from your browser to ComfyPromptLab's account service,
  over HTTPS, and only when you press a button in the sign-in box.
- **What is never sent:** your videos, workflows, prompts, file names, or
  any record of what you do in CinemaKit. There is no telemetry.
- **Marketing email is a separate, unticked choice** in the sign-in box.
  Without it you get account emails only (confirm, sign-in code).
- **What is kept on your computer:** your email address, in the browser's
  storage for the ComfyUI page, so you are not asked again. No password
  and no sign-in token is stored.
- **Sign out** with the Account button. To delete the account, email
  support@comfypromptlab.com.

[Privacy](https://comfypromptlab.com/privacy) ·
[Terms](https://comfypromptlab.com/terms)

## Privacy and safety

No telemetry and no API key. The only network request CinemaKit ever
makes is the sign-in above, when you ask for it. CinemaKit runs
no shell commands and writes only preview frames, sheets and a WAV copy
of a take's sound to ComfyUI's own temp folder, plus the videos you export
to `output/CinemaKit/`. It adds three local routes:
one returns a full-size frame of a take the player is showing (a take id
and a frame number, never a file path), and two list and play the sounds
in the sound library's two folders. See [SECURITY.md](SECURITY.md).

## Credits

CinemaKit's code was written for CinemaKit. The projects it learned from
are credited in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

GPL-3.0 license, the same as ComfyUI. The starter sounds are CC0 and free
to use in commercial videos; every file's source is in
[AUDIO_LICENSES.md](AUDIO_LICENSES.md).

Made by [ComfyPromptLab](https://comfypromptlab.com). If you want the full
production tool (characters, performance, cutting, upscaling), that is
[ComfyPromptLab Studio](https://comfypromptlab.tech).
