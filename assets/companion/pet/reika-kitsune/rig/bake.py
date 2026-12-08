"""Bake the atlas and pet.json from parts + states + format constants. Needs only Pillow.

    python rig/bake.py --constants constants.json --out build/

Writes spritesheet.png, spritesheet.webp (lossless) and pet.json. Nothing about the Hermes format
is hard-coded here: grid, row order, frame count and loop length all come from the constants file.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pose import Rig          # noqa: E402
from states import STATES     # noqa: E402


def frames_for(rig: Rig, row: str, count: int) -> list:
    return [rig.render(STATES[row](i / count)) for i in range(count)]


def frame_count(constants: dict, row: str) -> int:
    per = constants["frames_per_state"]
    return int(per[row] if isinstance(per, dict) else per)


def bake_atlas(package: Path, constants: dict) -> Image.Image:
    rig = Rig(package)
    fw, fh, cols = constants["frame_w"], constants["frame_h"], constants["columns"]
    cw, ch = rig.size
    if fw % cw or fh % ch or fw // cw != fh // ch:
        raise SystemExit(f"cell {fw}x{fh} is not a whole multiple of the {cw}x{ch} art grid")
    scale = fw // cw
    rows = constants["rows"]
    missing = [r for r in rows if r not in STATES]
    if missing:
        raise SystemExit(f"no state function for rows: {missing}")
    atlas = Image.new("RGBA", (fw * cols, fh * len(rows)), (0, 0, 0, 0))
    for r, row in enumerate(rows):
        count = frame_count(constants, row)
        if count > cols:
            raise SystemExit(f"{row}: {count} frames do not fit in {cols} columns")
        for c, frame in enumerate(frames_for(rig, row, count)):
            atlas.paste(frame.resize((fw, fh), Image.NEAREST), (c * fw, r * fh))
    return atlas


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--constants", type=Path, default=HERE.parent / "constants.json")
    ap.add_argument("--out", type=Path, default=HERE.parent / "build")
    args = ap.parse_args()
    constants = json.loads(args.constants.read_text())
    atlas = bake_atlas(HERE.parent, constants)
    args.out.mkdir(parents=True, exist_ok=True)
    atlas.save(args.out / "spritesheet.png", optimize=False)
    atlas.save(args.out / "spritesheet.webp", lossless=True, exact=True, quality=100, method=6)
    (args.out / "pet.json").write_text(json.dumps(constants["pet"], indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {atlas.width}x{atlas.height} atlas, {len(constants['rows'])} rows, to {args.out}")


if __name__ == "__main__":
    main()
