# Upstream audit (2026-12-08)

Read-only audit. Nothing from these repos was executed or installed.
Clones are shallow, under `upstream/`. Target: ComfyUI 0.39.2, frontend 1.53.10,
PyAV 18.1, OpenCV 5.0, numpy 2.5 (already in the ComfyUI environment).

## Repos and licenses (checked against the LICENSE files in each clone)

| Repo | Commit | License as found | Notes |
|---|---|---|---|
| guchendesigndog/comfyui-video-edit | 9c6aec5 | MIT © 2026 guchendesigndog | no third-party code |
| KasunMalinda/ComfyUI-KM-VideoReview | 4be9607 | MIT © 2026 Kasun Malinda | no third-party code, no routes |
| PedroMarinhoDev/ComfyUI-SceneCut | eedeec1 | MIT © 2026 PedroMarinhoDev | detection downloads models (OmniShotCut 164 MB; DINOv3 1.2 GB, Meta license; SSCD TorchScript); HTTP routes can read any video on disk |
| rgthree/rgthree-comfy | bc48c6a | MIT © 2023 Regis Gaughan III | comparer is images-only, heavy coupling |
| MajoorWaldi/ComfyUI-Majoor-VideoTools | c911e54 | MIT © 2026 Ewald ALOEBOETOE (original code) | bundles GSAP (GreenSock licence), yue2 vendor, references GPL/NC models — none of that is touched |
| TrentHunter82/TrentNodes | a2099dd | MIT © 2025 Trent | fonts/FreeMono.ttf has no licence file; Apache-2.0 vendored voice code; chop_cuts "based on FL_VideoCut" (unverified); KJNodes-derived helper |
| GENKAIx/Genkai-ComfyUI-Nodes | 8c183fc | **no license** | reference only, no code copied |
| Kosinkadink/ComfyUI-VideoHelperSuite | not cloned | GPL-3.0 | interoperability testing only |

## v0.1 scope (founder decision 2026-12-08)

Take Compare, Quality Inspector, Scene Detector. Loader/Trim/Join/Export are
dropped: ComfyUI core already ships LoadVideo, VideoTrim, VideoSlice,
ConcatenateVideo and SaveVideo on the native VIDEO type. CinemaKit takes and
returns native VIDEO so it plugs into those.

## Reuse matrix

| Need | Source | Verdict | Reason |
|---|---|---|---|
| Compare player: transport, frame queue, wipe/difference/side-by-side draw, scrubber, keys | KM-VideoReview `web/js/videoReviewPlayer.js`, `videoReview.js` | INDEPENDENT (decided during build) | a 4-take player with lanes, findings and a starred output differs enough that it was written from scratch; KM's frame-sequence approach is credited as prior art |
| Frame-sequence preview encode to temp | KM-VideoReview `nodes.py::_save_batch` | INDEPENDENT | frames come straight from PyAV at preview size, not from IMAGE batches |
| Exposure/gamma view shader | KM-VideoReview `videoReviewColor.js` | INDEPENDENT | idea only (exposure in stops, then gamma, view-only). KM uses a WebGL shader; CinemaKit uses an SVG filter on its 2D canvas and adds single-channel views. No code taken |
| "Selected take" saved in a widget value | rgthree comparer (concept) | INDEPENDENT | idea only; no examined repo outputs the selection |
| Master-clock drift sync for real `<video>` | Genkai (concept) | not used | unlicensed; frame sequences make it unnecessary |
| Probe: fps, codec, duration, VFR, audio | SceneCut `media.py::probe`; Majoor `media_probe.py` | INDEPENDENT | small; written against PyAV directly, technique credited |
| Small-frame streaming decode | SceneCut `_iter_pyav`; TrentNodes `load_video_shots` pattern | INDEPENDENT | ~40 lines on PyAV |
| Cut detection without a model | TrentNodes `utils/scene_detect.py`; SceneCut `_Signals`/`snap_cuts`; Majoor `merge_short_shots` | INDEPENDENT | histogram + difference with adaptive threshold, runt merge |
| PySceneDetect backend | Majoor `adapters/pyscenedetect.py` | INDEPENDENT | read at commit 30337dd (BSD-3-Clause, © 2014 Brandon Castellano). Not a dependency (it needs OpenCV). Two ideas reused in our own numpy code: judge a frame against its neighbours (AdaptiveDetector), and start the new shot inside the black of a fade (ThresholdDetector). Its detectors do not find dissolves; ours is original |
| Neural detectors (OmniShotCut, TransNetV2), DINOv3/SSCD | SceneCut, TrentNodes | REJECT | model downloads; restricted licence |
| Filmstrip contact sheet | TrentNodes `cut_detect/filmstrip.py` | INDEPENDENT | upstream depends on an unlicensed font file |
| Black/white/noise, flash, unexpected cut checks | Majoor `take_check.py`, `energy.py`, `delivery_review.py` | INDEPENDENT | heuristics are simple; ours run on one shared signal pass |
| Duplicate/frozen frames | TrentNodes `improved_animation_processor.py` | INDEPENDENT | upstream needs the full IMAGE tensor |
| Blur, audio-stream checks | — | INDEPENDENT | not found upstream |
| File browse/serve routes | SceneCut `routes.py`, TrentNodes `server.py` | REJECT | filesystem exposure; CinemaKit adds no HTTP routes |
| comfyui-video-edit decode/save | — | REJECT | loads whole clips, drops audio, O(n²) decode |

"INDEPENDENT" = written from scratch for CinemaKit; the upstream project is
credited in THIRD_PARTY_NOTICES.md as prior art, no code copied.
As built on 2026-12-08, CinemaKit contains no copied upstream code. Upstream
projects are credited as prior art in THIRD_PARTY_NOTICES.md.

## Added 2026-12-08 (evening): sound, full-size stills, gradual transitions

| Need | Source | Verdict | Reason |
|---|---|---|---|
| Sound in the review player | Genkai `web/compare_transport.js` (NO LICENSE) was the only upstream with it | INDEPENDENT, not read for code | the take's audio is written to a WAV with PyAV and the standard `wave` module, and an HTML audio element follows the frame clock |
| Full-size frame on pause | none found upstream | INDEPENDENT | one route keyed by a random take id; see SECURITY.md |
| Dissolve detection | none found (PySceneDetect, TrentNodes and Majoor detect cuts; SceneCut uses models) | INDEPENDENT | steady change between two settled, different pictures |
| Take Rescue | none found upstream | INDEPENDENT | sections come from the Quality Inspector's own findings |
| Neural transition detectors (TransNetV2, OmniShotCut) | PySceneDetect `transnet_v2.py`, SceneCut | REJECT for the free pack | model download; breaks the no-model promise |
| Example: redraw a marked area | ComfyUI's own `video_wan_vace_inpainting` template was read for how `WanVaceToVideo` takes `control_video` and `control_masks` | INDEPENDENT | our graph is built from scratch with core nodes and composites the result back over the take so only the marked area changes; no template JSON copied. The partner-node example (Nano Banana, GPT Image) was built from the nodes' input definitions and not run (no paid testing for the free pack) |
