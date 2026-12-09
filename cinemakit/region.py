"""An area marked by hand on a take, as a mask.

The review player lets the user circle part of the picture. The shapes
are stored as text on the node, in fractions of the picture's width and
height, so they fit the take at any size. This turns them into a mask.
Nothing here edits the picture: the mask says where, and whatever is
connected downstream decides what to do there.
"""
from __future__ import annotations

import json

import numpy as np
from PIL import Image, ImageDraw

MAX_SHAPES = 32
MAX_POINTS = 4000


def parse(text) -> dict | None:
    """The stored marks, checked. None when there are none or they are bad."""
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        data = json.loads(text)
        take = int(data["take"])
        frame = max(int(data.get("frame", 0)), 0)
        shapes = []
        for shape in list(data["shapes"])[:MAX_SHAPES]:
            points = [(min(max(float(x), 0.0), 1.0),
                       min(max(float(y), 0.0), 1.0))
                      for x, y in list(shape)[:MAX_POINTS]]
            if len(points) >= 3:
                shapes.append(points)
    except (ValueError, TypeError, KeyError):
        return None
    if not 1 <= take <= 4 or not shapes:
        return None
    return {"take": take, "frame": frame, "shapes": shapes}


def mask(shapes, width: int, height: int) -> np.ndarray:
    """height x width floats: 1.0 inside the marked shapes, 0.0 outside."""
    canvas = Image.new("L", (max(int(width), 1), max(int(height), 1)), 0)
    draw = ImageDraw.Draw(canvas)
    for points in shapes or []:
        draw.polygon([(x * (width - 1), y * (height - 1)) for x, y in points],
                     fill=255)
    return np.asarray(canvas, dtype=np.float32) / 255.0
