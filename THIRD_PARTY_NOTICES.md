# Third-party notices

CinemaKit's code was written for CinemaKit and is released under the GNU General Public
License, version 3 (see LICENSE). **It contains no code copied from other projects.**

## Libraries it runs on

These are installed by ComfyUI, not by CinemaKit, and keep their own terms.

| Library | Use | License |
|---|---|---|
| [PyAV](https://github.com/PyAV-Org/PyAV) (FFmpeg bindings) | reading video and audio | BSD-3-Clause; FFmpeg itself is LGPL/GPL depending on the build |
| [NumPy](https://numpy.org) | per-frame measurements | BSD-3-Clause |
| [Pillow](https://python-pillow.org) | preview frames, contact sheets (built-in font) | MIT-CMU |
| [PyTorch](https://pytorch.org) | handing images to ComfyUI | BSD-3-Clause |
| [ComfyUI](https://github.com/comfyanonymous/ComfyUI) | the host application | GPL-3.0 |

## Prior art

Before writing CinemaKit we read the following projects to learn how others
approach the same problems. Nothing was copied from them; they are listed
because they deserve the credit and because you may prefer one of them.

| Project | License | What we learned from it |
|---|---|---|
| [ComfyUI-KM-VideoReview](https://github.com/KasunMalinda/ComfyUI-KM-VideoReview) | MIT | Playing takes as numbered frames makes sync exact by construction; exposure and gamma as view-only controls |
| [rgthree-comfy](https://github.com/rgthree/rgthree-comfy) | MIT | Keeping a viewer's choice in a widget value so it survives a save |
| [ComfyUI-SceneCut](https://github.com/PedroMarinhoDev/ComfyUI-SceneCut) | MIT | Careful frame-exact reading with PyAV, including variable frame rate |
| [TrentNodes](https://github.com/TrentHunter82/TrentNodes) | MIT | Analysing at thumbnail size; filmstrip presentation of shots |
| [ComfyUI-Majoor-VideoTools](https://github.com/MajoorWaldi/ComfyUI-Majoor-VideoTools) | MIT | Simple measured checks for black, flash and unexpected cuts |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | BSD-3-Clause | Content-difference cut detection; comparing a frame's change with its neighbours; placing a fade's cut inside the black (not used as a dependency, no code copied) |

The audit behind this list, with the commit of each project that was read
and what was decided about it, is in [docs/UPSTREAM-AUDIT.md](docs/UPSTREAM-AUDIT.md).

## Starter sounds

The audio files in `sounds/` are CC0 1.0 (public domain dedication),
from OpenGameArt.org. Each file's author and source page is listed in
[sounds/CREDITS.md](sounds/CREDITS.md).
