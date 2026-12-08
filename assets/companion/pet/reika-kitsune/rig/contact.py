"""Contact sheets and preview GIFs for a baked atlas. Needs only Pillow.

    python rig/contact.py --constants constants.json --atlas build/spritesheet.png --out build/contact/

Per state: <state>.png (frames on light and dark checker, plus a strip showing which pixels change
between neighbouring frames, last-to-first included) and <state>.gif at real speed.
Also all.png (whole atlas with grid and labels) and all.gif (every state at once).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

LIGHT = ((236, 236, 242), (220, 220, 230))
DARK = ((34, 34, 50), (26, 26, 40))
CHANGED = (255, 60, 120)


def checker(w: int, h: int, colours, block: int = 8) -> Image.Image:
    im = Image.new("RGB", (w, h), colours[0])
    d = ImageDraw.Draw(im)
    for y in range(0, h, block):
        for x in range(0, w, block):
            if (x // block + y // block) % 2:
                d.rectangle([x, y, x + block - 1, y + block - 1], fill=colours[1])
    return im


def on(bg: Image.Image, frame: Image.Image) -> Image.Image:
    out = bg.convert("RGBA")
    out.alpha_composite(frame)
    return out.convert("RGB")


def exact_gif(frames, path: Path, duration: int) -> None:
    """One shared colour table for every frame, so no frame can decode with the wrong colours.

    Neighbouring frames that are identical are merged into one longer frame, which is what GIF
    writers do anyway; merging here keeps the check below one-to-one.
    """
    merged, durations = [], []
    for f in frames:
        if merged and ImageChops.difference(merged[-1], f).getbbox() is None:
            durations[-1] += duration
        else:
            merged.append(f)
            durations.append(duration)
    table = {}
    for f in merged:
        for _, colour in f.getcolors(1 << 20):
            table.setdefault(colour, len(table))
    if len(table) > 256:
        raise SystemExit(f"{path.name}: {len(table)} colours do not fit in a GIF")
    flat = [v for colour in table for v in colour] + [0] * (768 - 3 * len(table))
    out = []
    for f in merged:
        raw = f.tobytes()
        im = Image.frombytes("P", f.size, bytes(table[tuple(raw[i:i + 3])] for i in range(0, len(raw), 3)))
        im.putpalette(flat)
        out.append(im)
    out[0].save(path, save_all=True, append_images=out[1:], duration=durations, loop=0, optimize=False, disposal=1)
    back = Image.open(path)
    if getattr(back, "n_frames", 1) != len(merged):
        raise SystemExit(f"{path.name}: wrote {len(merged)} frames, file has {back.n_frames}")
    for i, f in enumerate(merged):
        back.seek(i)
        if ImageChops.difference(back.convert("RGB"), f).getbbox():
            raise SystemExit(f"{path.name}: frame {i} does not decode to its source")


def main() -> None:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--constants", type=Path, default=here / "constants.json")
    ap.add_argument("--atlas", type=Path, default=here / "build" / "spritesheet.png")
    ap.add_argument("--out", type=Path, default=here / "build" / "contact")
    args = ap.parse_args()
    k = json.loads(args.constants.read_text())
    fw, fh, rows = k["frame_w"], k["frame_h"], k["rows"]
    atlas = Image.open(args.atlas).convert("RGBA")
    args.out.mkdir(parents=True, exist_ok=True)
    per = k["frames_per_state"]
    cells = {}
    for r, row in enumerate(rows):
        n = per[row] if isinstance(per, dict) else per
        cells[row] = [atlas.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)) for c in range(n)]

    pad = 6
    for row, frames in cells.items():
        n = len(frames)
        duration = round(k["loop_ms"] / n)
        sheet = Image.new("RGB", (n * (fw + pad) + pad, 3 * (fh + pad) + pad + 14), (128, 128, 136))
        d = ImageDraw.Draw(sheet)
        for i, f in enumerate(frames):
            x = pad + i * (fw + pad)
            sheet.paste(on(checker(fw, fh, LIGHT), f), (x, pad + 14))
            sheet.paste(on(checker(fw, fh, DARK), f), (x, 2 * pad + fh + 14))
            nxt = frames[(i + 1) % n]
            bands = ImageChops.difference(f, nxt).split()      # all four channels, alpha included
            diff = bands[0]
            for band in bands[1:]:
                diff = ImageChops.lighter(diff, band)
            diff = diff.point(lambda v: 255 if v else 0)
            strip = Image.new("RGB", (fw, fh), (18, 18, 24))
            strip.paste(Image.new("RGB", (fw, fh), (70, 70, 84)), (0, 0), f.getchannel("A"))
            strip.paste(Image.new("RGB", (fw, fh), CHANGED), (0, 0), diff)
            sheet.paste(strip, (x, 3 * pad + 2 * fh + 14))
            d.text((x + 2, 2), f"{row} {i}   (bottom: changes {i}>{(i + 1) % n})", fill=(255, 255, 255))
        sheet.save(args.out / f"{row}.png")
        gif = []
        for f in frames:
            both = Image.new("RGB", (2 * fw, fh))
            both.paste(on(Image.new("RGB", (fw, fh), LIGHT[0]), f), (0, 0))
            both.paste(on(Image.new("RGB", (fw, fh), DARK[0]), f), (fw, 0))
            gif.append(both)
        exact_gif(gif, args.out / f"{row}.gif", duration)

    label_w = 104
    grid = Image.new("RGB", (label_w + atlas.width // 2, atlas.height // 2), LIGHT[0])
    grid.paste(on(checker(atlas.width, atlas.height, LIGHT), atlas).resize((atlas.width // 2, atlas.height // 2), Image.NEAREST), (label_w, 0))
    d = ImageDraw.Draw(grid)
    for r, row in enumerate(rows):
        d.text((4, r * fh // 2 + 4), row, fill=(20, 20, 30))
        d.line([0, r * fh // 2, grid.width, r * fh // 2], fill=(150, 150, 165))
    for c in range(k["columns"] + 1):
        d.line([label_w + c * fw // 2, 0, label_w + c * fw // 2, grid.height], fill=(150, 150, 165))
    grid.save(args.out / "all.png")

    counts = {len(f) for f in cells.values()}
    if len(counts) == 1:
        n = counts.pop()
        cols = 3
        tile_h = fh + 14
        gif = []
        for i in range(n):
            im = Image.new("RGB", (cols * fw, -(-len(rows) // cols) * tile_h), LIGHT[0])
            d = ImageDraw.Draw(im)
            for j, row in enumerate(rows):
                x, y = (j % cols) * fw, (j // cols) * tile_h
                im.paste(on(Image.new("RGB", (fw, fh), LIGHT[0]), cells[row][i]), (x, y + 14))
                d.text((x + 4, y + 2), row, fill=(20, 20, 30))
            gif.append(im)
        exact_gif(gif, args.out / "all.gif", round(k["loop_ms"] / n))
    print("contact sheets in", args.out)


if __name__ == "__main__":
    main()
