# Quality validation

What the Quality Inspector reports on controlled clips with known content.
Every row is an automated test in `tests/test_core.py` (class `Validation`,
plus `Quality` for the basic defects), so this table cannot drift from the
code without a test failing.

| Clip | Expected | Result |
|---|---|---|
| Frozen frames inside moving footage | warning, exact frames | pass |
| One repeated frame (stutter) | `duplicate` warning, exact frame | pass |
| Black frames, abrupt | `black` warning, exact frames | pass |
| Exposure flicker (one bright frame) | `flicker` warning | pass |
| Soft stretch | `blur` warning, within one frame of the edges | pass |
| Blur inside a fast pan | `blur` warning | pass |
| Missing frames | `timestamp` warning with the count | pass |
| Still shot, nothing moves at all | one note, no warnings | pass |
| Slow drift (1 px per frame) | nothing | pass |
| Fade out, fade in, dip to black | one `fade` note; no black or blur warnings | pass |
| Dissolve between two shots | nothing from the Quality Inspector; Scene Detector splits in the middle of the dissolve | pass |
| Fade through black into another shot | Scene Detector starts the new shot inside the black | pass |
| One shot dipping to black and back | one shot; the ramps are not read as cuts | pass |
| Dark scene (12% brightness) | nothing | pass |
| Dim stretch in a bright clip | not reported as soft or black | pass |
| Rapid pan, whip pan | nothing | pass |
| With and without audio | same picture findings | pass |
| 96x64 to 1280x720, portrait, square | clean footage stays clean | pass |
| 8, 12, 16, 25, 30, 60 fps | clean footage stays clean | pass |
| 2-frame, 5-frame and 600-frame clips | no false findings; defect found in the long clip | pass |

## Known limits

- **A hold cannot be told from a freeze.** A take that sits still for 30
  frames and then moves is reported as frozen frames. The measurement is
  the same either way; only you know which was meant.
- **Dissolves are found by color.** A dissolve between two shots with
  nearly the same colors, a wipe, or a dissolve longer than 2.5 seconds
  is not found.
- **Fades are recognized only into or out of black.** A fade to white is
  not recognized as a fade.
- **A sudden exposure change reads as a scene change** when scene-change
  reporting is on.
- **Blur is relative to the clip.** A take that is soft from the first
  frame to the last has nothing sharper to be compared with and is not
  flagged.
- Detection runs on a 320-pixel-wide copy of each frame. A defect smaller
  than a few pixels at that size is not seen.

## The score

`100 - 12 per warning - 3 per note`, never below 0. It is arithmetic on
the findings above, shown so takes can be sorted at a glance. It does not
measure artistic quality and does not guarantee a take is free of
problems: a clip scoring 100 passed these checks and nothing more.
