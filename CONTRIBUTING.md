# Contributing

Bug reports and small fixes are welcome. For anything larger, open an issue
first so the work is not wasted.

## Running the tests

The core tests need only PyAV, numpy and Pillow:

    python -m unittest tests.test_core

The node tests run inside a real ComfyUI install. Point `CINEMAKIT_COMFY`
at your ComfyUI folder and use ComfyUI's own Python:

    CINEMAKIT_COMFY=/path/to/ComfyUI python -m unittest tests.test_nodes

Every test clip is generated on the fly with a defect planted at a known
frame, so no media files live in the repository.

## Ground rules

- No model downloads, no network calls beyond the existing sign-in, no new server routes, no shell
  commands. See SECURITY.md.
- No new dependencies beyond what ComfyUI ships.
- A check that reports a defect needs a test that plants that defect and a
  test showing clean footage does not trigger it.
- Do not paste code from other projects. If an idea came from one, say so
  in THIRD_PARTY_NOTICES.md.
