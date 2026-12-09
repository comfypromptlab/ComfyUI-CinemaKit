"""Take Rescue: split a take into usable stretches and flagged ones.

Nothing here changes a frame. A take with a freeze in the middle is cut
into "before", "the freeze" and "after"; the node then hands one stretch
downstream as a trimmed view of the same file. The original is untouched,
and every frame left out is named in the report.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Findings that mark frames as suspect. A scene change is a place, not a
# defect, and audio findings are about the whole clip.
DEFECTS = ("black", "frozen", "duplicate", "flicker", "blur", "timestamp")


@dataclass
class Section:
    index: int              # 1-based, in clip order
    start_frame: int
    end_frame: int          # exclusive
    start_time: float
    end_time: float
    usable: bool
    reasons: list = field(default_factory=list)

    @property
    def frames(self) -> int:
        return self.end_frame - self.start_frame

    def as_dict(self) -> dict:
        d = asdict(self)
        d["frames"] = self.frames
        d["start_time"] = round(self.start_time, 4)
        d["end_time"] = round(self.end_time, 4)
        return d


def sections(findings, times, fps: float) -> list[Section]:
    """Every frame of the clip, once, as alternating usable/flagged runs."""
    total = len(times)
    if not total:
        return []
    why = [None] * total
    for f in findings:
        if f.level != "warning" or f.kind not in DEFECTS:
            continue
        if f.start_frame <= 0 and f.end_frame >= total - 1:
            continue            # about the whole clip: nothing to cut around
        for i in range(max(f.start_frame, 0), min(f.end_frame, total - 1) + 1):
            why[i] = why[i] or set()
            why[i].add(f.kind)
    step = 1.0 / fps if fps else 0.0
    out, a = [], 0
    for i in range(1, total + 1):
        if i < total and (why[i] is None) == (why[a] is None):
            continue
        kinds = set()
        for k in why[a:i]:
            kinds |= k or set()
        out.append(Section(len(out) + 1, a, i, float(times[a]),
                           float(times[i - 1]) + step, why[a] is None,
                           sorted(kinds)))
        a = i
    return out


def choose(found: list[Section], number: int = 0) -> Section:
    """Section `number` (1-based); 0 means the longest usable one."""
    if not found:
        raise ValueError("No frames could be read from this video.")
    if number > 0:
        return found[min(number, len(found)) - 1]
    usable = [s for s in found if s.usable]
    if not usable:
        return max(found, key=lambda s: s.frames)
    return max(usable, key=lambda s: s.frames)      # first wins a tie


def trim(section: Section, total: int, start: int = 0,
         end: int = 0) -> tuple[int, int]:
    """Move the section's edges by hand. Positive values cut inward,
    negative values reach outward. Returns (first frame, end exclusive),
    never empty and never outside the clip."""
    a = min(max(section.start_frame + int(start), 0), total - 1)
    b = min(max(section.end_frame - int(end), a + 1), total)
    return a, b


def last_good_frame(found: list[Section]) -> int:
    """The last usable frame before the first flagged stretch: the frame to
    continue from. With nothing flagged it is the clip's last frame; if the
    clip opens on a flagged stretch there is none, and -1 is returned."""
    if not found:
        return -1
    for s in found:
        if not s.usable:
            return s.start_frame - 1
    return found[-1].end_frame - 1


def report(found: list[Section], kept: tuple[int, int], total: int,
           picked: Section, fps: float) -> str:
    def tc(frame):
        s = frame / fps if fps else 0.0
        return f"{int(s // 60)}:{s % 60:05.2f}"

    a, b = kept
    lines = [f"{total} frames in the take. Output: frames {a}-{b - 1} "
             f"({b - a} frames, {tc(a)} to {tc(b)})."]
    left_out = total - (b - a)
    lines.append(
        "Nothing was left out." if not left_out else
        f"{left_out} frame(s) are not in the output. They are still in the "
        "original, which was not changed.")
    for s in found:
        state = "usable" if s.usable else "flagged: " + ", ".join(s.reasons)
        mark = "  <- output" if s is picked else ""
        lines.append(f"  {s.index}. frames {s.start_frame}-{s.end_frame - 1} "
                     f"({s.frames})  {state}{mark}")
    if (a, b) != (picked.start_frame, picked.end_frame):
        lines.append(f"Edges moved by hand from frames {picked.start_frame}-"
                     f"{picked.end_frame - 1}.")
    lines.append("Flags are measurements. A flagged stretch may be what you "
                 "meant; a usable one is not guaranteed to be good.")
    return "\n".join(lines)
