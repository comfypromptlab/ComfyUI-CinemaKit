"""CinemaKit for AI assistants: the same checks, without opening ComfyUI.

Two ways to use it, both on your own machine and both read-only:

  python cinemakit_assistant.py report take_1.mp4 take_2.mp4
      Prints a plain report you can read or paste into any chat.

  python cinemakit_assistant.py
      Runs as an MCP server on stdin/stdout, for assistants that can use
      local tools (Claude Desktop, Claude Code, Codex, Cursor and others).
      See docs/ASSISTANTS.md for the few lines of setup.

It opens only local video files, never a web address. It writes nothing,
changes nothing and makes no network requests. With --root FOLDER (may be
repeated) it refuses any file outside those folders.

Run it with the Python that runs ComfyUI, which already has PyAV and numpy.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cinemakit import media, meta, quality, rescue, scenes, signals  # noqa: E402

VERSION = "1.0.0"
VIDEO = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".gif", ".webp")
ROOTS: list[str] = []
NOTE = ("These are measurements, not a judgment of the performance or the "
        "look. A high score means no measured defect was found; it does "
        "not mean the take is good.")


def _file(path) -> str:
    """A local video file the caller may read, or an error."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("Give the path of a video file.")
    if "://" in path:
        raise ValueError("Only files on this computer can be read, "
                         "not web addresses.")
    full = os.path.realpath(os.path.expanduser(path))
    if not os.path.isfile(full):
        raise ValueError(f"No such file: {path}")
    if not full.lower().endswith(VIDEO):
        raise ValueError("That is not a video file CinemaKit reads "
                         f"({', '.join(VIDEO)}).")
    if ROOTS and not any(
            os.path.commonpath([full, r]) == r for r in ROOTS
            if os.path.splitdrive(full)[0].lower()
            == os.path.splitdrive(r)[0].lower()):
        raise ValueError("That file is outside the folders this server "
                         "was started with (--root).")
    return full


def _measure(path: str):
    info = media.probe(path)
    sig = signals.measure(path, info.fps)
    found = quality.inspect(sig, info, media.audio_peak(path),
                            quality.Thresholds(flag_scene_changes=False))
    return info, sig, found


def _facts(path: str, info) -> dict:
    return {"file": path, "width": info.width, "height": info.height,
            "fps": round(info.fps, 3), "duration": round(info.duration, 3),
            "codec": info.codec, "audio": info.audio_codec
            if info.has_audio else "",
            "generation": meta.generation(info.metadata)}


def inspect_take(path: str) -> dict:
    path = _file(path)
    info, sig, found = _measure(path)
    return {**_facts(path, info), "frames": len(sig),
            "score": quality.score(found),
            "warnings": quality.warnings(found),
            "findings": [f.as_dict() for f in found],
            "report": quality.report(found, info, len(sig)),
            "note": NOTE}


def compare_takes(paths: list) -> dict:
    if not isinstance(paths, list) or not 2 <= len(paths) <= 8:
        raise ValueError("Give two to eight video files to compare.")
    takes = []
    for number, path in enumerate(paths, 1):
        full = _file(path)
        info, sig, found = _measure(full)
        takes.append({"take": number, **_facts(full, info),
                      "frames": len(sig), "score": quality.score(found),
                      "warnings": quality.warnings(found),
                      "findings": [f.as_dict() for f in found
                                   if f.level == "warning"]})
    order = sorted(takes, key=lambda t: (-t["score"], t["warnings"],
                                         t["take"]))
    best = order[0]
    tied = [t["take"] for t in order if t["score"] == best["score"]]
    return {"takes": takes, "ranking": [t["take"] for t in order],
            "fewest_measured_defects": tied,
            "summary": (
                f"Take {best['take']} has the fewest measured defects "
                f"(score {best['score']})." if len(tied) == 1 else
                f"Takes {', '.join(map(str, tied))} tie on measured "
                f"defects (score {best['score']}); the choice between "
                "them is a matter of taste."),
            "note": NOTE}


def find_shots(path: str, sensitivity: float = 0.5,
               gradual_transitions: bool = True) -> dict:
    path = _file(path)
    info = media.probe(path)
    sig = signals.measure(path, info.fps)
    found = scenes.detect(sig, float(sensitivity), 8,
                          bool(gradual_transitions))
    return {"file": path, "fps": round(info.fps, 3), "frames": len(sig),
            "shots": [s.as_dict() for s in found]}


def usable_sections(path: str) -> dict:
    path = _file(path)
    info, sig, found = _measure(path)
    parts = rescue.sections(found, sig.times, info.fps)
    if not parts:
        raise ValueError("No frames could be read from this video.")
    pick = rescue.choose(parts)
    return {"file": path, "frames": len(sig),
            "sections": [s.as_dict() for s in parts],
            "longest_usable": pick.as_dict(),
            "last_good_frame": rescue.last_good_frame(parts),
            "note": "Nothing was changed. " + NOTE}


def _path(text): return {"type": "string", "description": text}


TOOLS = {
    "inspect_take": (inspect_take, "Measure one video take for technical "
                     "defects: black, frozen or repeated frames, exposure "
                     "flicker, soft stretches, timestamp gaps and audio "
                     "problems. Returns a timed report and a score. "
                     "Read-only.",
                     {"type": "object", "required": ["path"], "properties": {
                         "path": _path("Path of a video file on this "
                                       "computer.")}}),
    "compare_takes": (compare_takes, "Measure two to eight takes of the "
                      "same shot and rank them by measured defects. Use it "
                      "to tell the user which takes are technically clean; "
                      "it cannot judge acting or look. Read-only.",
                      {"type": "object", "required": ["paths"],
                       "properties": {"paths": {
                           "type": "array", "minItems": 2, "maxItems": 8,
                           "items": _path("Path of a video file.")}}}),
    "find_shots": (find_shots, "Find where the shots change in a video: "
                   "hard cuts, dissolves and fades through black. Returns "
                   "each shot's frames and times. Read-only.",
                   {"type": "object", "required": ["path"], "properties": {
                       "path": _path("Path of a video file."),
                       "sensitivity": {"type": "number", "minimum": 0,
                                       "maximum": 1, "default": 0.5},
                       "gradual_transitions": {"type": "boolean",
                                               "default": True}}}),
    "usable_sections": (usable_sections, "Split a take into usable "
                        "stretches and flagged ones, and name the last "
                        "good frame before the first defect. Changes "
                        "nothing. Read-only.",
                        {"type": "object", "required": ["path"],
                         "properties": {"path": _path(
                             "Path of a video file.")}}),
}


def handle(message: dict) -> dict | None:
    """One JSON-RPC message in, one out (None for a notification)."""
    mid, method = message.get("id"), message.get("method", "")
    params = message.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def fail(code, text):
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": code, "message": text}}

    if mid is None:
        return None                         # a notification: nothing to say
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion",
                                                 "2025-06-18"),
                   "capabilities": {"tools": {}},
                   "serverInfo": {"name": "cinemakit", "version": VERSION},
                   "instructions": "Video take review. Every tool only "
                                   "reads local video files. " + NOTE})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [
            {"name": name, "description": text, "inputSchema": schema,
             "annotations": {"readOnlyHint": True}}
            for name, (_, text, schema) in TOOLS.items()]})
    if method == "tools/call":
        tool = TOOLS.get(params.get("name", ""))
        if tool is None:
            return fail(-32602, f"No tool named {params.get('name')!r}.")
        args = params.get("arguments") or {}
        try:
            if not isinstance(args, dict):
                raise ValueError("Arguments must be an object.")
            allowed = set(tool[2]["properties"])
            text = json.dumps(tool[0](**{k: v for k, v in args.items()
                                         if k in allowed}), indent=1)
            return ok({"content": [{"type": "text", "text": text}],
                       "isError": False})
        except Exception as error:          # told to the assistant, not raised
            return ok({"content": [{"type": "text", "text": str(error)}],
                       "isError": True})
    return fail(-32601, f"Unknown method: {method}")


def serve(stdin=sys.stdin, stdout=sys.stdout) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line))
        except Exception:
            reply = {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


def report(paths: list) -> str:
    if len(paths) == 1:
        got = inspect_take(paths[0])
        return (f"{got['file']}\nScore {got['score']}\n\n{got['report']}"
                f"\n\n{NOTE}")
    got = compare_takes(paths)
    lines = [got["summary"], ""]
    for t in got["takes"]:
        lines.append(f"Take {t['take']}: score {t['score']}, "
                     f"{t['warnings']} warning(s)  {t['width']}x{t['height']}"
                     f" {t['fps']} fps {t['duration']} s  {t['file']}")
        for f in t["findings"]:
            lines.append(f"    {f['kind']}: frames {f['start_frame']}-"
                         f"{f['end_frame']}  {f['detail']}")
    return "\n".join(lines + ["", NOTE])


def main(argv: list) -> int:
    args = list(argv)
    while "--root" in args:
        i = args.index("--root")
        if i + 1 >= len(args):
            print("--root needs a folder.", file=sys.stderr)
            return 2
        ROOTS.append(os.path.realpath(os.path.expanduser(args[i + 1])))
        del args[i:i + 2]
    if args and args[0] == "report":
        if len(args) < 2:
            print("Usage: cinemakit_assistant.py report VIDEO [VIDEO ...]",
                  file=sys.stderr)
            return 2
        try:
            print(report(args[1:]))
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        return 0
    if args:
        print(__doc__, file=sys.stderr)
        return 2
    serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
