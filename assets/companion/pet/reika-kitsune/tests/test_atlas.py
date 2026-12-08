"""Validator for the baked Reika atlas. Needs Pillow; runs under pytest or on its own.

    pytest tests/test_atlas.py
    python tests/test_atlas.py            # same checks, plain output

By default it bakes into a temporary folder and checks that. Set REIKA_ATLAS_DIR to check an
existing folder (one holding spritesheet.png, spritesheet.webp and pet.json) instead.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image

PKG = Path(__file__).resolve().parent.parent
K = json.loads((PKG / "constants.json").read_text())
PALETTE = json.loads((PKG / "palette.json").read_text())
FW, FH, COLS, ROWS = K["frame_w"], K["frame_h"], K["columns"], K["rows"]
ART_W, ART_H = json.loads((PKG / "parts.json").read_text())["canvas"]
SCALE = FW // ART_W
MAX_COLOURS = 24
DIRECTIONAL = {"running-right", "running-left"}
AIRBORNE = {"jumping"}


def frame_count(row: str) -> int:
    per = K["frames_per_state"]
    return int(per[row] if isinstance(per, dict) else per)


def bake(out: Path) -> None:
    subprocess.run([sys.executable, str(PKG / "rig" / "bake.py"), "--constants", str(PKG / "constants.json"),
                    "--out", str(out)], check=True, capture_output=True)


@lru_cache(maxsize=1)
def build_dir() -> Path:
    given = os.environ.get("REIKA_ATLAS_DIR")
    if given:
        return Path(given)
    out = Path(tempfile.mkdtemp(prefix="reika-atlas-"))
    bake(out)
    return out


@lru_cache(maxsize=1)
def atlas() -> Image.Image:
    return Image.open(build_dir() / "spritesheet.png").convert("RGBA")


@lru_cache(maxsize=None)
def cell(r: int, c: int) -> Image.Image:
    """One cell reduced to art pixels (48x52)."""
    box = (c * FW, r * FH, (c + 1) * FW, (r + 1) * FH)
    return atlas().crop(box).resize((ART_W, ART_H), Image.NEAREST)


def opaque(im: Image.Image) -> list:
    a = im.getchannel("A").tobytes()
    return [(i % im.width, i // im.width) for i, v in enumerate(a) if v]


def same(a: Image.Image, b: Image.Image) -> bool:
    """Exact equality over all four channels. (getbbox() on an RGBA difference looks at alpha only.)"""
    return a.size == b.size and a.convert("RGBA").tobytes() == b.convert("RGBA").tobytes()


def diff_count(a: Image.Image, b: Image.Image) -> int:
    """Number of pixels that differ in any channel."""
    ra, rb = a.convert("RGBA").tobytes(), b.convert("RGBA").tobytes()
    return sum(ra[i:i + 4] != rb[i:i + 4] for i in range(0, len(ra), 4))


def frames(row: str) -> list:
    r = ROWS.index(row)
    return [cell(r, c) for c in range(frame_count(row))]


# 1
def test_size_and_mode():
    raw = Image.open(build_dir() / "spritesheet.png")
    assert raw.mode == "RGBA"
    assert raw.size == (FW * COLS, FH * len(ROWS)) == (1536, 1872)


# 2
def test_expected_cells_filled_and_others_empty():
    for r, row in enumerate(ROWS):
        for c in range(COLS):
            filled = cell(r, c).getchannel("A").getbbox() is not None
            assert filled == (c < frame_count(row)), f"{row} column {c}: filled={filled}"


# 3
def test_alpha_is_binary():
    hist = atlas().getchannel("A").histogram()
    assert sum(hist[1:255]) == 0, "partial alpha found"


# 4
def test_pixel_grid():
    a = atlas()
    small = a.resize((a.width // SCALE, a.height // SCALE), Image.NEAREST)
    again = small.resize(a.size, Image.NEAREST)
    assert same(a, again), f"not every {SCALE}x{SCALE} block is one colour"


# 5
def test_palette():
    allowed = {(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) for h in PALETTE.values()}
    used = {rgba[:3] for _, rgba in atlas().getcolors(1 << 22) if rgba[3]}
    assert len(used) <= MAX_COLOURS, f"{len(used)} colours"
    assert used <= allowed, f"colours not in palette.json: {sorted(used - allowed)}"
    assert len(allowed) <= MAX_COLOURS


# 6
def test_outer_ring_is_empty():
    for row in ROWS:
        for i, f in enumerate(frames(row)):
            edge = [(x, y) for x, y in opaque(f) if x in (0, ART_W - 1) or y in (0, ART_H - 1)]
            assert not edge, f"{row} frame {i}: opaque pixels on the cell edge {edge[:4]}"


# 7
def test_ground_line():
    lines = {(row, i): max(y for _, y in opaque(f))
             for row in ROWS if row not in AIRBORNE for i, f in enumerate(frames(row))}
    assert len(set(lines.values())) == 1, f"ground line varies: {sorted(set(lines.values()))}"
    ground = next(iter(lines.values()))
    for row in AIRBORNE & set(ROWS):
        assert max(max(y for _, y in opaque(f)) for f in frames(row)) <= ground, f"{row} goes below the ground line"


# 8
def test_feet_stay_put():
    """The character must not slide in its cell.

    Atlas check: in every grounded frame, the pixels on the ground line sit inside the footprint of
    the first idle frame (a lifted foot may leave it; nothing may land outside it).
    Rig check: the root, body and leg channels never move sideways.
    Both skip the two directional rows, which use the profile view and a real stride.
    The tail is allowed to swing, so the silhouette's centre is deliberately not what is measured.
    """
    ground = max(y for _, y in opaque(frames("idle")[0]))
    footprint = {x for x, y in opaque(frames("idle")[0]) if y == ground}
    for row in ROWS:
        if row in AIRBORNE or row in DIRECTIONAL:
            continue
        for i, f in enumerate(frames(row)):
            here = {x for x, y in opaque(f) if y == ground}
            assert here and here <= footprint, f"{row} frame {i}: feet outside the idle footprint {sorted(here - footprint)}"
    sys.path.insert(0, str(PKG / "rig"))
    from states import STATES
    for row in ROWS:
        if row in DIRECTIONAL:
            continue
        n = frame_count(row)
        for i in range(n):
            p = STATES[row](i / n)
            for channel in ("root", "body", "leg_l", "leg_r"):
                assert p.offsets.get(channel, (0, 0))[0] == 0, f"{row} frame {i}: {channel} moves sideways"


def test_left_is_mirror_of_right():
    """running-left is running-right mirrored, plus the bow, which shows only on her left side."""
    if not DIRECTIONAL <= set(ROWS):
        return
    from PIL import ImageOps
    allowed = {(int(PALETTE[n][1:3], 16), int(PALETTE[n][3:5], 16), int(PALETTE[n][5:7], 16), 255)
               for n in ("bow", "accent", "outline")}
    for i, (r, l) in enumerate(zip(frames("running-right"), frames("running-left"))):
        m = ImageOps.mirror(r)
        a, b = m.load(), l.load()
        changed = [(x, y) for y in range(ART_H) for x in range(ART_W) if a[x, y] != b[x, y]]
        assert changed, f"frame {i}: no bow in running-left"
        assert len(changed) <= 40, f"frame {i}: running-left differs from the mirror in {len(changed)} pixels"
        assert all(b[x, y] in allowed for x, y in changed), f"frame {i}: running-left differs by more than the bow"
    assert not any(c[:3] == tuple(int(PALETTE["bow"][k:k + 2], 16) for k in (1, 3, 5))
                   for f in frames("running-right") for _, c in f.getcolors(1 << 12) if c[3]), \
        "the bow shows in running-right, where her left side faces away"


# 9
def test_loop_seam():
    for row in ROWS:
        fs = frames(row)
        steps = [diff_count(fs[i], fs[i + 1]) for i in range(len(fs) - 1)]
        seam = diff_count(fs[-1], fs[0])
        assert seam <= 1.5 * max(steps), f"{row}: last->first changes {seam} px, largest step is {max(steps)}"


# 10
def test_rows_are_animated():
    for row in ROWS:
        distinct = {f.tobytes() for f in frames(row)}
        assert len(distinct) >= 3, f"{row}: only {len(distinct)} distinct frames"


# 11
def test_webp_matches_png():
    webp = Image.open(build_dir() / "spritesheet.webp").convert("RGBA")
    assert same(webp, atlas()), "WebP is not pixel-identical (is it lossless?)"


# 12
def test_pet_json():
    meta = json.loads((build_dir() / "pet.json").read_text())
    for key in ("id", "displayName", "description", "spritesheetPath"):
        assert isinstance(meta.get(key), str) and meta[key], f"pet.json: missing {key}"
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", meta["id"]), "id is not a slug"
    assert (build_dir() / meta["spritesheetPath"]).is_file()


# extra: the package itself
def test_parts_are_clean():
    allowed = {(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) for h in PALETTE.values()}
    for path in sorted((PKG / "parts").glob("*.png")):
        im = Image.open(path).convert("RGBA")
        assert im.size == (ART_W, ART_H), f"{path.name}: size {im.size}"
        colours = im.getcolors(1 << 16)
        assert all(rgba[3] in (0, 255) for _, rgba in colours), f"{path.name}: partial alpha"
        extra = {rgba[:3] for _, rgba in colours if rgba[3]} - allowed
        assert not extra, f"{path.name}: colours not in palette.json: {sorted(extra)}"


def test_bake_is_reproducible():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        bake(Path(a)); bake(Path(b))
        for name in ("spritesheet.png", "spritesheet.webp", "pet.json"):
            assert (Path(a) / name).read_bytes() == (Path(b) / name).read_bytes(), f"{name} differs between bakes"


def test_matches_shipped_dist():
    """A fresh bake must show the same pixels as dist/. Skipped when dist/ is absent."""
    shipped = PKG / "dist" / "spritesheet.png"
    if not shipped.is_file() or os.environ.get("REIKA_ATLAS_DIR"):
        return
    assert same(Image.open(shipped), atlas()), \
        "bake differs from dist/: if the art or rig changed on purpose, re-bake into dist/"


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, "-", e)
    sys.exit(1 if failed else 0)
