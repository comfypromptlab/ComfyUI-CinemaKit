# Security

## What CinemaKit does and does not do

- It makes **one kind of network request**, and only when the user presses
  a button in the sign-in box: the email and password (or emailed code) go
  from the browser to ComfyPromptLab's account service at
  `https://bbsuopvijcpopppesixo.supabase.co/auth/v1/`. The Python side of
  CinemaKit never connects to anything. There is no telemetry, no update
  check and no API key to enter.
- The address and key of the account service in `web/cinemakit_compare.js`
  are public by design (a "publishable" key). The key reads no data: every
  table in that project refuses it.
- After a sign-in the session is ended at the service and **no token or
  password is stored**. Only the email address is kept, in the browser's
  local storage for the ComfyUI page.
- The lock on Sounds, the mixer and Export lives in the open-source player.
  It is a product choice, not a security boundary.
- The **Enhance** button shows a note about ComfyPromptLab Studio with a
  link to `https://comfypromptlab.tech/`. The page opens in the
  user's browser only when they press the link; the pack itself still
  sends nothing.
- **Export video** writes one MP4 to ComfyUI's `output/CinemaKit/` folder
  when the user presses the button and confirms. The file name is made by
  the node with ComfyUI's own counter; no input chooses the path.
- It adds two read-only routes for the sound library:
  `GET /cinemakit/sounds` lists the audio files in the pack's `sounds`
  folder and in `input/cinemakit_sounds`, and `GET /cinemakit/sound?id=...`
  returns one of them. An id is resolved only inside those two folders
  (no `..`, no absolute paths, audio extensions only); anything else is a
  404. Placed sounds are stored in the workflow by id, never by path.
- It adds **one more server route**, `GET /cinemakit/frame?take=<id>&frame=<n>`,
  which returns one full-size JPEG frame of a take that Take Compare has
  just shown. The id is a random name the node made up for that run; it is
  checked against a fixed pattern and looked up in a short in-memory list
  (the newest 16 takes). The route never accepts a path, cannot reach a
  file the node was not given, and writes nothing. Everything else the
  player reads comes through ComfyUI's own `/view` route, from ComfyUI's
  temp folder.
- It runs **no shell commands** and starts no other programs. Video is read
  in-process with PyAV.
- It reads the videos you connect to it, and writes only to ComfyUI's temp
  folder (preview frames, sheets, a WAV copy of a take's sound, and a
  graded copy of a take when you save a look to the output). ComfyUI clears that folder itself.
- It downloads **no models** and installs no packages.

## The assistant script

`cinemakit_assistant.py` is not loaded by ComfyUI and does nothing unless
you start it yourself. It talks only over standard input and output (it
opens no port), reads only local video files (web addresses are refused),
returns measurements and never file contents, and writes nothing. Start it
with `--root FOLDER` to keep it inside chosen folders.

## Reporting a problem

Please email support@comfypromptlab.com with what you found and how to
reproduce it. Do not open a public issue for a security problem. You will
get a reply within a few days.
