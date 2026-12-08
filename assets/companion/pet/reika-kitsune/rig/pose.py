"""Pose and compositor for the Reika pet. Needs only Pillow.

A Pose says where each group of parts sits, which variants are showing, and how far the tail leans.
Rig.render(pose) returns one 48x52 RGBA frame. Everything moves in whole art pixels: no rotation,
no scaling, no partial alpha.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

DEFAULT_SELECT = {"view": "front", "mirror": "off", "arm_l": "down", "arm_r": "down",
                  "eyes": "smug", "mouth": "smirk", "blush": "on"}


@dataclass(frozen=True)
class Pose:
    offsets: dict = field(default_factory=dict)   # channel -> (dx, dy)
    select: dict = field(default_factory=dict)    # slot -> variant
    sway: float = 0.0                             # tail lean, -1.0 (left) to 1.0 (right)
    fx: tuple = ()                                # (effect name, dx, dy), drawn last


def pose(sway: float = 0.0, fx=(), **kw) -> Pose:
    """Build a Pose. Tuples are channel offsets, strings are variant choices.

    pose(body=(0, 1), sway=0.5, eyes="happy", arm_r="raised_a")
    An arm or leg can take both: arm_r="raised_a", arm_r_at=(0, -1).
    view="side" switches to the profile view; mirror="on" flips the finished frame.
    """
    offsets, select = {}, dict(DEFAULT_SELECT)
    for key, value in kw.items():
        if key.endswith("_at"):
            offsets[key[:-3]] = tuple(value)
        elif isinstance(value, str):
            select[key] = value
        else:
            offsets[key] = tuple(value)
    return Pose(offsets, select, float(sway), tuple(fx))


def _hex(s: str) -> tuple:
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16), 255)


class Rig:
    def __init__(self, package: Path):
        package = Path(package)
        spec = json.loads((package / "parts.json").read_text())
        palette = json.loads((package / "palette.json").read_text())
        self.size = tuple(spec["canvas"])
        self.channels = set(spec["channels"])
        self.outline = _hex(palette[spec["outline_colour"]])
        self.layers = spec["layers"]
        self.images = {l["file"]: self._load(package / "parts" / l["file"]) for l in self.layers}
        self.effects = {k: self._load(package / "parts" / v)
                        for k, v in spec["effects"].items() if k != "notes"}

    def _load(self, path: Path) -> Image.Image:
        im = Image.open(path).convert("RGBA")
        if im.size != self.size:
            raise ValueError(f"{path.name}: size {im.size}, expected {self.size}")
        return im

    def _placed(self, im: Image.Image, dx: int, dy: int) -> Image.Image:
        out = Image.new("RGBA", self.size, (0, 0, 0, 0))
        out.paste(im, (dx, dy))
        return out

    def _outlined(self, im: Image.Image) -> Image.Image:
        """Add a 1-pixel outline on the four sides of every opaque pixel."""
        alpha = im.getchannel("A")
        grown = Image.new("L", self.size, 0)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            moved = Image.new("L", self.size, 0)
            moved.paste(alpha, (dx, dy))
            grown = ImageChops.lighter(grown, moved)
        ring = ImageChops.subtract(grown, alpha)
        out = Image.new("RGBA", self.size, (0, 0, 0, 0))
        out.paste(Image.new("RGBA", self.size, self.outline), (0, 0), ring)
        out.alpha_composite(im)
        return out

    def render(self, p: Pose) -> Image.Image:
        unknown = set(p.offsets) - self.channels
        if unknown:
            raise ValueError(f"unknown pose channels: {sorted(unknown)}")
        frame = Image.new("RGBA", self.size, (0, 0, 0, 0))
        buffer, buffer_group = None, None

        def flush():
            nonlocal buffer, buffer_group
            if buffer is not None:
                frame.alpha_composite(self._outlined(buffer) if buffer_group else buffer)
            buffer, buffer_group = None, None

        for layer in self.layers:
            if layer.get("view", "front") != p.select.get("view", "front"):
                continue
            slot = layer.get("slot")
            if slot and p.select.get(slot) != layer["variant"]:
                continue
            dx = sum(p.offsets.get(c, (0, 0))[0] for c in layer["follow"])
            dy = sum(p.offsets.get(c, (0, 0))[1] for c in layer["follow"])
            dx += int(round(layer.get("sway", 0) * p.sway))
            dy -= int(round(layer.get("lift", 0) * p.sway))
            placed = self._placed(self.images[layer["file"]], dx, dy)
            group = layer["group"]
            if group is None or group != buffer_group:
                flush()
                buffer, buffer_group = placed, group
            else:
                buffer.alpha_composite(placed)
        flush()
        for name, dx, dy in p.fx:
            frame.alpha_composite(self._outlined(self._placed(self.effects[name], dx, dy)))
        return ImageOps.mirror(frame) if p.select.get("mirror") == "on" else frame
