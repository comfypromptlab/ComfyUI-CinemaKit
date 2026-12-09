# Changelog

## 1.0.1 (2026-12-09)

No change to the nodes.

- Listed in the Comfy Registry as `comfyui-cinemakit`, with an icon.
- Install section now leads with the Registry command.
- The release-check script no longer puts two statements on one line.

## 1.0.0 (2026-12-08)

First public version.

- **Free ComfyPromptLab account** for the sound library, the mixer and
  Export video. Sign in once per computer; comparing, the quality checks
  and color need no account. Marketing email is an unticked choice.
- GPL-3.0 license. Per-file audio license table (`AUDIO_LICENSES.md`,
  `sounds/manifest.json`).
- Export writes to a temporary name first, so a failed export leaves no
  file; the player says when an export did not finish.
- A long take's frame count is the source's, not the last previewed frame.
- A sound that runs past the end of the picture is eased out, and loud
  mixes are held under full scale after encoding.

- **Sound library** in Take Compare: a Sounds panel to hear, drag onto
  the timeline, move, set the level of and mix sound effects into the
  output video. Reads the pack's `sounds` folder and the user's
  `input/cinemakit_sounds` folder. 69 CC0 starter sounds, a mixer with a
  fader per group, ducking under the take, stacked lanes for overlapping
  sounds, shortening by dragging a sound's edge.
- **Export video** button in Take Compare, with a confirmation that lists
  what will be written.

- **Take Compare**: two to four takes in exact frame sync. Grid, side by
  side, wipe, differences and solo views; a timeline with scenes, a
  filmstrip and clickable quality markers; timeline zoom; each take's
  facts, seed, quality report and score; a window-filling review screen;
  the focused take's sound in step with the picture; full-size frames
  when paused; an `audio` input to audition your own sound and
  optionally put it on the output, with frame nudge and Line up
  (moves the audio only; mouth movement is not regenerated); Mark area, which sends a hand-drawn region out as a mask;
  exposure, gamma and channel view controls, with Save to output
  to grade a copy of the picked take.
  The take you pick is the node's output.
- **Quality Inspector**: black frames, frozen and repeated frames,
  brightness flicker, soft stretches, cuts inside a take, timestamp gaps,
  audio problems. Fades are reported as fades. Timed report, pass/fail,
  findings sheet, JSON.
- **Take Rescue**: splits a take into usable and flagged stretches and
  outputs one of them with its first, last and last good frame. Changes
  no frame and names what it leaves out.
- **Scene Detector**: hard cuts, dissolves and fades through black
  without a model; filmstrip; outputs the
  chosen shot with its first and last frame.
- **For AI assistants**: `cinemakit_assistant.py`, a read-only MCP server
  and report printer with the same checks (inspect, compare, shots,
  usable sections).
