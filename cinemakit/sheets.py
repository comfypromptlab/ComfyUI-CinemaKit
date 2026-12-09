"""Contact sheets drawn with Pillow: a filmstrip of shots, a sheet of findings.

Uses Pillow's built-in font, so no font file ships with the pack.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BG = (17, 17, 19)
PANEL = (28, 28, 32)
INK = (236, 236, 232)
DIM = (150, 150, 146)
ACCENT = (227, 77, 47)
AMBER = (232, 170, 60)
PALETTE = [(227, 77, 47), (72, 149, 239), (110, 190, 120), (232, 170, 60),
           (170, 120, 220), (80, 190, 190)]


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                           # older Pillow
        return ImageFont.load_default()


def _fit(rgb: np.ndarray, w: int, h: int) -> Image.Image:
    img = Image.fromarray(rgb)
    img.thumbnail((w, h), Image.LANCZOS)
    cell = Image.new("RGB", (w, h), (0, 0, 0))
    cell.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    return cell


def _tc(seconds: float) -> str:
    m, s = divmod(max(float(seconds), 0.0), 60.0)
    return f"{int(m)}:{s:05.2f}"


def filmstrip(scenes, thumbs: dict, total_frames: int, title: str = "",
              cell_w: int = 224) -> np.ndarray:
    """scenes: Scene list. thumbs: frame number -> small rgb array."""
    pad, head, label_h = 16, 54, 6
    aspect = 9 / 16
    for t in thumbs.values():
        aspect = t.shape[0] / t.shape[1]
        break
    cell_h = max(40, int(cell_w * aspect))
    cols = 3
    row_h = cell_h + label_h + pad
    width = pad * 2 + cols * cell_w + (cols - 1) * 4 + 150
    height = head + 28 + len(scenes) * row_h + pad
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    f_big, f, f_small = _font(20), _font(14), _font(12)
    d.text((pad, 14), title or "Scenes", font=f_big, fill=INK)
    count = f"{len(scenes)} shot" + ("" if len(scenes) == 1 else "s")
    d.text((width - pad - d.textlength(count, font=f), 18), count,
           font=f, fill=DIM)

    # the whole clip as one ribbon, each shot its own colour
    x0, x1, y = pad, width - pad, head
    span = max(total_frames, 1)
    for s in scenes:
        a = x0 + (x1 - x0) * s.start_frame / span
        b = x0 + (x1 - x0) * s.end_frame / span
        d.rectangle([a, y, max(b - 2, a + 1), y + 12],
                    fill=PALETTE[s.index % len(PALETTE)])

    top = head + 28
    for s in scenes:
        colour = PALETTE[s.index % len(PALETTE)]
        y = top + s.index * row_h
        d.rectangle([pad, y, pad + 4, y + cell_h], fill=colour)
        picks = [s.start_frame, (s.start_frame + s.end_frame - 1) // 2,
                 s.end_frame - 1]
        for k, frame in enumerate(picks):
            x = pad + 10 + k * (cell_w + 4)
            if frame in thumbs:
                img.paste(_fit(thumbs[frame], cell_w, cell_h), (x, y))
            else:
                d.rectangle([x, y, x + cell_w, y + cell_h], fill=PANEL)
            d.text((x + 6, y + cell_h - 18), str(frame), font=f_small,
                   fill=INK, stroke_width=2, stroke_fill=(0, 0, 0))
        tx = pad + 10 + cols * (cell_w + 4) + 8
        d.text((tx, y + 2), f"Shot {s.index + 1}", font=f, fill=INK)
        d.text((tx, y + 24), f"{_tc(s.start_time)} - {_tc(s.end_time)}",
               font=f_small, fill=DIM)
        d.text((tx, y + 42), f"{s.frames} frames", font=f_small, fill=DIM)
        d.text((tx, y + 60), f"{s.end_time - s.start_time:.2f} s",
               font=f_small, fill=DIM)
    return np.asarray(img)


def findings_sheet(findings, thumbs: dict, title: str = "",
                   cell_w: int = 256, limit: int = 24) -> np.ndarray:
    """One card per finding: the frame where it starts, and what was measured."""
    pad, head = 16, 54
    aspect = 9 / 16
    for t in thumbs.values():
        aspect = t.shape[0] / t.shape[1]
        break
    cell_h = max(40, int(cell_w * aspect))
    shown = list(findings)[:limit]
    cols = max(1, min(4, len(shown)))
    rows = max(1, -(-len(shown) // cols))
    card_h = cell_h + 62
    width = max(pad * 2 + cols * cell_w + (cols - 1) * pad, 560)
    height = head + rows * (card_h + pad) + pad
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    f_big, f, f_small = _font(20), _font(14), _font(12)
    d.text((pad, 14), title or "Quality Inspector", font=f_big, fill=INK)
    if not shown:
        d.text((pad, head + 8), "No problems found by these checks.",
               font=f, fill=(110, 190, 120))
        return np.asarray(img)
    more = len(findings) - len(shown)
    tally = f"{len(findings)} finding" + ("" if len(findings) == 1 else "s")
    if more > 0:
        tally += f" (first {len(shown)} shown)"
    d.text((width - pad - d.textlength(tally, font=f), 18), tally,
           font=f, fill=DIM)
    for i, fd in enumerate(shown):
        x = pad + (i % cols) * (cell_w + pad)
        y = head + (i // cols) * (card_h + pad)
        colour = ACCENT if fd.level == "warning" else AMBER
        d.rectangle([x, y, x + cell_w, y + card_h], fill=PANEL)
        if fd.start_frame in thumbs:
            img.paste(_fit(thumbs[fd.start_frame], cell_w, cell_h), (x, y))
        d.rectangle([x, y, x + cell_w, y + 3], fill=colour)
        where = (f"frame {fd.start_frame}" if fd.start_frame == fd.end_frame
                 else f"frames {fd.start_frame}-{fd.end_frame}")
        d.text((x + 8, y + cell_h + 6), fd.kind.upper(), font=f, fill=colour)
        tc = _tc(fd.start_time)
        d.text((x + cell_w - 8 - d.textlength(tc, font=f_small),
                y + cell_h + 8), tc, font=f_small, fill=DIM)
        d.text((x + 8, y + cell_h + 26), where, font=f_small, fill=INK)
        detail = fd.detail
        while detail and d.textlength(detail, font=f_small) > cell_w - 16:
            detail = detail[:-2]
        if detail != fd.detail:
            detail = detail.rstrip() + "..."
        d.text((x + 8, y + cell_h + 42), detail, font=f_small, fill=DIM)
    return np.asarray(img)


GOOD = (70, 192, 120)
FLAG = (229, 72, 77)
KEEP = (240, 140, 42)


def rescue_map(sections, total_frames: int, kept: tuple, fps: float,
               thumbs: dict | None = None, width: int = 1100) -> np.ndarray:
    """The take as one bar: usable stretches green, flagged ones red, and
    an orange frame around what goes to the output."""
    thumbs = thumbs or {}
    pad, bar_y, bar_h = 20, 58, 46
    thumb_h = 120 if thumbs else 0
    height = bar_y + bar_h + 62 + (thumb_h + 34 if thumbs else 0)
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    total = max(total_frames, 1)
    span = width - 2 * pad

    def x(frame):
        return pad + span * frame / total

    a, b = kept
    d.text((pad, 14), "Take Rescue", font=_font(20), fill=INK)
    d.text((pad + 150, 20),
           f"output: frames {a}-{b - 1}  ({b - a} of {total_frames})",
           font=_font(14), fill=DIM)
    for s in sections:
        x0, x1 = x(s.start_frame), x(s.end_frame)
        d.rectangle([x0, bar_y, max(x1 - 2, x0 + 1), bar_y + bar_h],
                    fill=GOOD if s.usable else FLAG)
        label = str(s.index)
        if x1 - x0 > 16:
            d.text((x0 + 6, bar_y + 6), label, font=_font(14), fill=BG)
        if not s.usable and x1 - x0 > 90:
            d.text((x0 + 6, bar_y + 26), ", ".join(s.reasons)[:28],
                   font=_font(11), fill=BG)
    d.rectangle([x(a) - 2, bar_y - 5, x(b), bar_y + bar_h + 5],
                outline=KEEP, width=3)
    seconds = total / fps if fps else 0.0
    d.text((pad, bar_y + bar_h + 12), "0:00.00", font=_font(12), fill=DIM)
    end = _tc(seconds)
    d.text((width - pad - d.textlength(end, font=_font(12)),
            bar_y + bar_h + 12), end, font=_font(12), fill=DIM)
    lx = pad
    for color, text in ((GOOD, "usable"), (FLAG, "flagged"),
                        (KEEP, "goes to the output")):
        y = bar_y + bar_h + 36
        d.rectangle([lx, y + 2, lx + 12, y + 14],
                    fill=None if color == KEEP else color,
                    outline=color, width=2)
        d.text((lx + 18, y), text, font=_font(12), fill=DIM)
        lx += 40 + int(d.textlength(text, font=_font(12)))
    if thumbs:
        y = bar_y + bar_h + 70
        cx = pad
        for caption, rgb in thumbs.items():
            if rgb is None:
                continue
            cell = Image.fromarray(rgb)
            cell.thumbnail((260, thumb_h), Image.LANCZOS)
            img.paste(cell, (cx, y))
            d.text((cx, y + thumb_h + 6), caption, font=_font(12), fill=DIM)
            cx += max(cell.width, int(d.textlength(caption, font=_font(12)))) + 24
    return np.asarray(img)
