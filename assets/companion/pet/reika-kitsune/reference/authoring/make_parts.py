"""How the part PNGs were first drawn. Kept for provenance.

The PNG files in ../../parts/ are the source of truth now: edit those (Pixelorama, LibreSprite,
Aseprite) and re-bake. Re-running this script overwrites every part with the original drawing.

Needs Pillow and numpy. Usage:  python make_parts.py <package dir>
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H = 48, 52
BUST = os.environ.get("REIKA_BUST", "flat")   # "flat" (chosen) or "full" (earlier large-bust drawing)
CX = 20        # centre column while drawing the character
OFFSET_X = 3   # shift applied on export, so the character sits mid-cell

PALETTE = {
    "outline":   "#16121e",
    "fur":       "#eceaf3",
    "fur_s":     "#b6b2c9",
    "white":     "#ffffff",
    "skin":      "#ffe6d8",
    "skin_s":    "#f2bdab",
    "blush":     "#f79c9c",
    "yukata":    "#ee7aa6",
    "yukata_s":  "#c84d80",
    "yukata_l":  "#f8aac8",
    "cloth":     "#f8f3ec",
    "cloth_s":   "#cfc6cc",
    "eye":       "#9468d8",
    "eye_d":     "#4b2a86",
    "eye_l":     "#cbb0f4",
    "ear_in":    "#f4a6b4",
    "wood":      "#c08a52",
    "wood_d":    "#865a36",
    "obi":       "#6fa86a",
    "obi_s":     "#4a7d52",
    "accent":    "#a3304f",
    "bow":       "#dc3440",
    "fx_blue":   "#7cc4f0",
    "fx_gold":   "#f3d27a",
}
NAMES = list(PALETTE)
IDX = {n: i + 1 for i, n in enumerate(NAMES)}
RGBA = np.zeros((len(NAMES) + 1, 4), np.uint8)
for _n, _i in IDX.items():
    _h = PALETTE[_n]
    RGBA[_i] = (int(_h[1:3], 16), int(_h[3:5], 16), int(_h[5:7], 16), 255)


class L:
    """One layer of palette indices."""

    def __init__(self):
        self.im = Image.new("L", (W, H), 0)
        self.d = ImageDraw.Draw(self.im)

    def ell(self, x0, y0, x1, y1, c):
        self.d.ellipse([x0, y0, x1, y1], fill=IDX[c]); return self

    def rect(self, x0, y0, x1, y1, c):
        self.d.rectangle([x0, y0, x1, y1], fill=IDX[c]); return self

    def poly(self, pts, c):
        self.d.polygon(pts, fill=IDX[c], outline=IDX[c]); return self

    def line(self, x0, y0, x1, y1, c):
        self.d.line([x0, y0, x1, y1], fill=IDX[c]); return self

    def px(self, pts, c):
        for x, y in pts:
            if 0 <= x < W and 0 <= y < H:
                self.im.putpixel((x, y), IDX[c])
        return self

    def stamp(self, x, y, rows, key, flip=False):
        for j, row in enumerate(rows):
            row = row[::-1] if flip else row
            for i, ch in enumerate(row):
                if ch in key:
                    self.im.putpixel((x + i, y + j), IDX[key[ch]])
        return self

    def arr(self):
        return np.array(self.im)


def mx(pts):
    return [(2 * CX - x, y) for x, y in pts]


# ---------------------------------------------------------------- tail (four segments, base to tip)
def tail_base():
    return (L().ell(14, 39, 26, 48, "fur")
            .px([(15, 46), (16, 47), (24, 47), (25, 46)], "fur_s").arr())


def tail_mid():
    m = L().ell(5, 28, 35, 45, "fur")
    m.px([(4, 35), (36, 35), (6, 42), (34, 42)], "fur")
    m.px([(7, 33), (6, 34), (6, 35), (6, 36), (7, 38), (33, 33), (34, 34), (34, 35), (34, 36), (33, 38)], "white")
    m.px([(9, 40), (10, 41), (11, 42), (31, 40), (30, 41), (29, 42)], "white")
    m.px([(8, 42), (9, 43), (10, 44), (11, 44), (12, 45), (32, 42), (31, 43), (30, 44), (29, 44), (28, 45)], "fur_s")
    return m.arr()


def tail_upper():
    return (L().ell(9, 22, 31, 38, "fur")
            .px([(10, 27), (10, 28), (11, 26), (30, 27), (30, 28), (29, 26)], "white").arr())


def tail_tip():
    t = L().ell(12, 18, 28, 31, "fur").ell(15, 15, 25, 23, "fur")
    t.px([(19, 14), (20, 13), (20, 14), (21, 14)], "fur")
    t.px([(13, 23), (13, 24), (14, 21), (27, 23), (27, 24), (26, 21), (16, 17), (24, 17)], "white")
    return t.arr()


# ---------------------------------------------------------------- body
def hair_back():
    """Inside of the bob, seen behind the neck below the chin."""
    return L().rect(13, 22, 27, 28, "fur_s").arr()


def leg(side):
    g = L()
    if side == "l":
        g.rect(16, 45, 19, 48, "cloth").px([(16, 48)], "cloth_s")
        g.rect(15, 49, 19, 49, "wood").px([(19, 49)], "wood_d")
        g.px([(18, 46), (17, 47), (19, 47)], "accent")
    else:
        g.rect(21, 45, 24, 48, "cloth").px([(21, 48)], "cloth_s")
        g.rect(21, 49, 25, 49, "wood").px([(25, 49)], "wood_d")
        g.px([(23, 46), (22, 47), (24, 47)], "accent")
    return g.arr()


def body():
    b = L()
    b.rect(19, 27, 21, 29, "skin").px([(19, 28), (20, 28), (21, 28)], "skin_s")
    b.poly([(16, 29), (24, 29), (25, 31), (25, 37), (15, 37), (15, 31)], "yukata")
    b.px([(18, 29), (22, 29)], "cloth").px([(19, 29), (20, 29), (21, 29)], "skin")
    if BUST == "flat":
        b.px([(18, 30), (22, 30), (19, 31), (21, 31), (20, 32)], "cloth").px([(19, 30), (21, 30)], "skin")
        b.px([(20, 30), (20, 31)], "skin_s").px([(21, 33), (20, 34), (19, 35)], "yukata_s")
        b.px([(17, 31), (17, 32), (23, 31)], "yukata_l")
    b.rect(15, 38, 25, 41, "obi")
    b.rect(15, 41, 25, 41, "obi_s").px([(15, 38), (15, 39), (15, 40)], "obi_s")
    b.rect(15, 39, 25, 39, "cloth")
    b.poly([(15, 42), (25, 42), (24, 45), (16, 45)], "yukata")
    b.px([(15, 42), (15, 43), (16, 44)], "yukata_s")
    b.line(21, 42, 22, 45, "yukata_s")
    b.px([(17, 43), (18, 44)], "yukata_l")
    return b.arr()


CHEST = [
    ".yyyywkckwyyyy.",
    "yyllyywcwyllyyy",
    "sllyyyywyylyyys",
    "syyyyyysyyyyyys",
    "syyyyyysyyyyyys",
    "syyyyyysyyyyyys",
    "ssyyyysssyyyyss",
    ".sssss...sssss.",
]
CLOTH_KEY = {"y": "yukata", "l": "yukata_l", "s": "yukata_s", "w": "cloth", "k": "skin", "c": "skin_s"}


def chest():
    if BUST == "flat":
        return L().arr()
    return L().stamp(13, 30, CHEST, CLOTH_KEY).arr()


# ---------------------------------------------------------------- arms
def arm_down(side):
    pts = [(15, 29), (12, 31), (10, 39), (14, 40), (15, 34)]
    hand = [(11, 40), (12, 40), (11, 41), (12, 41)]
    shade = [(10, 39), (11, 39), (12, 39), (13, 39), (14, 40), (13, 40)]
    light = [(13, 31), (12, 32), (12, 33)]
    if side == "r":
        pts, hand, shade, light = map(mx, (pts, hand, shade, light))
    return L().px(hand, "skin").poly(pts, "yukata").px(shade, "yukata_s").px(light, "yukata_l").arr()


# Raised arm, drawn for the viewer's right side: upper arm out, forearm up, sleeve hanging.
ARM_RAISED_A = [
    "......kk.",
    "......kk.",
    ".....yyyy",
    ".....ylyy",
    ".....ylyy",
    "....yyyyy",
    "....yyyyy",
    "....yyyys",
    "....yyyys",
    "...yyyyys",
    "yyyyyyyys",
    "yyyyyyyss",
    ".yyyyyss.",
    "..sssss..",
]
ARM_RAISED_B = [
    ".......kk.",
    ".......kk.",
    "......yyyy",
    "......ylyy",
    ".....yylyy",
    ".....yyyyy",
    "....yyyyys",
    "....yyyyys",
    "....yyyys.",
    "...yyyyys.",
    "yyyyyyyys.",
    "yyyyyyyss.",
    ".yyyyyss..",
    "..sssss...",
]
# Running arms, drawn for the viewer's left side: fist pumped up in front, or swung back out of sight.
ARM_PUMP_UP = [
    "....yyy",
    "kk.yyyy",
    "kkyylyy",
    "yyyyyy.",
    "yyyyy..",
    ".sss...",
]
ARM_PUMP_DOWN = [
    "..yyy",
    ".yyly",
    ".yyyy",
    "yyyy.",
    "yyyy.",
    "yyys.",
    "sss..",
]


def arm_pump(rows, side, x):
    a = L().stamp(x, 29, rows, ARM_KEY).arr()
    return mirror(a) if side == "r" else a


# Hand to the chin, viewer's right side.
ARM_CHIN = [
    "..kk...",
    "..kk...",
    ".yyyy..",
    ".ylyyy.",
    "..yyyyy",
    "...yyyy",
    "...yyys",
    "...yyys",
    "...yyss",
    "....ss.",
]
ARM_KEY = {"y": "yukata", "l": "yukata_l", "s": "yukata_s", "k": "skin"}


def arm_stamp(rows, side, x=25, y=19):
    a = L().stamp(x, y, rows, ARM_KEY).arr()
    return mirror(a) if side == "l" else a


def mirror(a):
    out = np.zeros_like(a)
    for x in range(W):
        m = 2 * CX - x
        if 0 <= m < W:
            out[:, m] = a[:, x]
    return out


# ---------------------------------------------------------------- head
def ears():
    e = L()
    for flip in (False, True):
        tri = [(11, 12), (12, 3), (17, 9)]
        inner = [(13, 6), (13, 7), (13, 8), (14, 8), (13, 9), (14, 9), (15, 9), (14, 7)]
        hl = [(12, 4), (12, 5)]
        if flip:
            tri, inner, hl = mx(tri), mx(inner), mx(hl)
        e.poly(tri, "fur").px(inner, "ear_in").px(hl, "white")
    return e.arr()


def head():
    h = L()
    h.ell(10, 9, 30, 27, "fur")
    h.ell(12, 14, 28, 28, "skin")
    h.rect(12, 14, 28, 17, "fur")
    h.px([(x, 18) for x in (13, 14, 15, 17, 18, 19, 21, 22, 23, 25, 26, 27)], "fur")
    # bob: rounded at the sides, ends curling in toward the chin
    left = [(x, y) for y in range(16, 27) for x in (10, 11, 12)] + [(9, y) for y in range(19, 26)]
    left += [(11, 27), (12, 27), (13, 27), (12, 28), (13, 28), (14, 28)]
    h.px(left, "fur").px(mx(left), "fur")
    curl = [(12, 22), (12, 23), (12, 24), (12, 25), (12, 26), (13, 27)]
    h.px(curl, "fur_s").px(mx(curl), "fur_s")
    h.px([(14, 12), (15, 11), (16, 11), (17, 11), (18, 12), (22, 12), (23, 11), (24, 11)], "white")
    h.line(16, 15, 16, 17, "fur_s").line(24, 15, 24, 17, "fur_s")
    h.stamp(26, 10, BOW, BOW_KEY)                                 # red bow at the base of her left ear
    return h.arr()


BOW = ["RR.RR", "RRaRR", ".a.a."]
BOW_KEY = {"R": "bow", "a": "accent"}


# Left eye, outer side on the left; mirrored for the right eye.
EYES = {
    "smug":    [".ccc.", "KKKKK", ".dgWG", ".dgG.", "....."],
    "open":    [".KKK.", "KdgWg", "KdggG", "KdggG", ".dgG."],
    "half":    [".....", "KKKKK", "KdggG", ".dgG.", "....."],
    "closed":  [".....", ".....", "K...K", ".KKK.", "....."],
    "happy":   [".....", ".KKK.", "K...K", ".....", "....."],
    "worried": ["...KK", "KKK..", ".dgWg", ".dgG.", "....."],
}
EYE_KEY = {"K": "outline", "d": "eye_d", "g": "eye", "W": "white", "G": "eye_l", "c": "skin_s"}


def eyes(name):
    rows = EYES[name]
    return L().stamp(13, 19, rows, EYE_KEY).stamp(23, 19, rows, EYE_KEY, flip=True).arr()


def blush():
    return L().px([(13, 23), (14, 23), (26, 23), (27, 23)], "blush").arr()


def mouth(name):
    f = L()
    if name == "smirk":
        f.px([(18, 25), (19, 26), (20, 26), (21, 26), (22, 25)], "outline")
    elif name == "open":
        f.px([(19, 25), (20, 25), (21, 25), (19, 26), (21, 26), (20, 27)], "outline").px([(20, 26)], "accent")
    elif name == "flat":
        f.px([(19, 26), (20, 26), (21, 26)], "outline")
    elif name == "frown":
        f.px([(18, 26), (19, 25), (20, 25), (21, 25), (22, 26)], "outline")
    return f.arr()


# ---------------------------------------------------------------- effects (drawn in final cell coordinates)
def bubble(dots):
    b = L().rect(36, 3, 44, 8, "cloth").rect(35, 4, 45, 7, "cloth")
    b.px([(36, 9), (37, 9), (36, 10)], "cloth")
    for i in range(dots):
        x = 37 + 3 * i
        b.px([(x, 5), (x + 1, 5), (x, 6), (x + 1, 6)], "outline")
    return b.arr()


def sweat():
    return (L().px([(37, 12), (37, 13), (36, 14), (37, 14), (38, 14), (36, 15), (37, 15), (38, 15)], "fx_blue")
            .px([(37, 14)], "white").arr())


def sparkle_a():   # drawn at the cell origin; the pose places it
    return L().px([(1, 0), (0, 1), (2, 1), (1, 2)], "fx_gold").px([(1, 1)], "white").arr()


def sparkle_b():
    return L().px([(0, 0)], "fx_gold").arr()


# ---------------------------------------------------------------- profile view, facing right
# Used by the two directional running rows (running-left is this view mirrored).
# Drawn in final cell coordinates, like the effects. She leans into the run; hair and tail stream back.
def side_tail_base():
    return L().ell(13, 35, 23, 45, "fur").px([(15, 44), (16, 45), (17, 45), (18, 45)], "fur_s").arr()


def side_tail_mid():
    m = L().ell(5, 31, 17, 44, "fur")
    m.px([(4, 36), (6, 43), (10, 30)], "fur")
    m.px([(8, 33), (9, 32), (10, 32), (12, 33), (7, 36)], "white")
    m.px([(7, 42), (8, 43), (9, 43), (10, 44), (11, 44), (12, 44)], "fur_s")
    return m.arr()


def side_tail_tip():
    t = L().ell(2, 29, 10, 40, "fur")
    t.px([(2, 32), (2, 31), (3, 30)], "fur")
    t.px([(4, 32), (5, 31), (6, 31), (4, 34)], "white")
    t.px([(4, 39), (5, 40), (6, 40)], "fur_s")
    return t.arr()


def side_hair_back():
    """Hime cut from the side: one long straight sheet, swept back by the run, cut blunt at the end."""
    h = L().poly([(19, 14), (25, 25), (22, 33), (15, 40), (8, 36), (13, 27), (17, 18)], "fur")
    h.line(20, 21, 12, 35, "fur_s").line(23, 28, 16, 38, "fur_s")
    h.line(9, 36, 15, 39, "fur_s")
    h.px([(18, 20), (17, 22), (16, 24)], "white")
    return h.arr()


def side_body():
    b = L()
    b.rect(28, 26, 30, 28, "skin").px([(28, 27), (29, 27), (30, 27)], "skin_s")
    b.poly([(25, 28), (30, 28), (31, 30), (30, 37), (22, 37), (22, 33)], "yukata")
    b.px([(28, 28), (30, 28)], "cloth").px([(29, 28)], "skin")
    b.px([(23, 33), (23, 34), (22, 35), (22, 36), (22, 37)], "yukata_s")
    b.rect(18, 37, 20, 41, "obi").px([(18, 41), (19, 41), (20, 41), (18, 37)], "obi_s")      # bow at the back
    b.rect(21, 38, 29, 41, "obi")
    b.rect(21, 41, 29, 41, "obi_s").px([(21, 38), (21, 39), (21, 40)], "obi_s")
    b.rect(21, 39, 29, 39, "cloth")
    b.poly([(21, 42), (29, 42), (30, 45), (19, 45)], "yukata")
    b.px([(21, 42), (20, 43), (19, 44)], "yukata_s")
    b.line(26, 42, 27, 45, "yukata_s")
    b.px([(23, 43), (24, 44)], "yukata_l")
    return b.arr()


SIDE_CHEST = [
    "..yyyy...",
    ".ylyyyy..",
    ".yllyyyy.",
    ".yyyyyyyy",
    ".yyyyyyyy",
    ".syyyyyys",
    "..ssssss.",
]


def side_chest():
    if BUST == "flat":
        return L().arr()
    return L().stamp(26, 30, SIDE_CHEST, CLOTH_KEY).arr()


SIDE_ARM = {
    "back": (15, 29, [
        "........yyy",
        "......yylyy",
        "....yyyyyy.",
        "..yyyyyyy..",
        ".yyyyyys...",
        "kyyyyss....",
        "kkyss......",
        "..s........",
    ]),
    "mid": (22, 29, [
        "..yyy",
        ".yyly",
        ".yyyy",
        "yyyy.",
        "yyyy.",
        "yyyy.",
        "yyys.",
        "sss..",
        "kk...",
    ]),
    "fwd": (24, 29, [
        "yyy.....",
        "yyly....",
        "yyyy....",
        ".yyyy...",
        ".yyyy...",
        ".yyyyy..",
        "..yyyyy.",
        "..syyyyy",
        "...ssyyk",
        ".....skk",
    ]),
}


def side_arm(name):
    x, y, rows = SIDE_ARM[name]
    return L().stamp(x, y, rows, ARM_KEY).arr()


def side_leg(name):
    g = L()
    if name == "down":      # planted under the body
        g.rect(23, 45, 26, 48, "cloth").px([(23, 48)], "cloth_s")
        g.rect(23, 49, 28, 49, "wood").px([(28, 49)], "wood_d")
        g.px([(26, 46), (25, 47), (27, 47)], "accent")
    elif name == "fwd":     # reaching forward, heel down
        g.poly([(25, 45), (28, 45), (31, 48), (28, 48)], "cloth").px([(28, 48)], "cloth_s")
        g.rect(28, 49, 33, 49, "wood").px([(33, 49)], "wood_d")
        g.px([(29, 46), (30, 47)], "accent")
    elif name == "back":    # pushing off, toe down
        g.poly([(21, 45), (24, 45), (21, 48), (18, 48)], "cloth").px([(18, 48)], "cloth_s")
        g.px([(17, 47), (17, 48), (18, 49), (19, 49), (20, 49)], "wood").px([(17, 47)], "wood_d")
        g.px([(21, 46), (20, 47)], "accent")
    elif name == "up":      # lifted, swinging forward
        g.rect(25, 45, 28, 46, "cloth").px([(25, 46)], "cloth_s")
        g.rect(25, 47, 30, 47, "wood").px([(30, 47)], "wood_d")
        g.px([(28, 45)], "accent")
    return g.arr()


def side_ears():
    """One ear, tilted forward: steep front edge, long slope at the back."""
    e = L().poly([(28, 12), (34, 3), (35, 12)], "fur")
    e.px([(34, 6), (33, 7), (34, 7), (32, 8), (33, 8), (34, 8), (32, 9), (33, 9), (34, 9),
          (31, 10), (32, 10), (33, 10), (34, 10)], "ear_in")
    e.px([(34, 4), (33, 5)], "white")
    return e.arr()


# Face silhouette per row (first and last skin column). A soft chibi profile with no nose: the line
# comes down from the forehead, curves in at the eye, and rounds out again into the cheek and chin.
PROFILE = {16: (28, 38), 17: (28, 38), 18: (28, 38), 19: (28, 38), 20: (28, 37), 21: (28, 37),
           22: (28, 37), 23: (28, 38), 24: (28, 38), 25: (28, 38), 26: (28, 37), 27: (29, 35)}


def side_head():
    h = L()
    h.ell(19, 9, 39, 27, "fur")
    for y, (x0, x1) in PROFILE.items():
        for x in range(x0, 41):
            h.im.putpixel((x, y), IDX["skin"] if x <= x1 else 0)
    h.rect(26, 14, 37, 17, "fur")                                   # fringe, stops short of the forehead
    h.px([(x, 18) for x in (30, 31, 32, 34, 35, 36)], "fur")
    h.poly([(19, 17), (18, 21), (18, 24), (20, 26), (23, 27), (29, 28), (29, 18)], "fur")   # bob: hugs the nape, longer in front
    h.rect(26, 17, 29, 28, "fur")                                    # front lock, cut level with the rest
    h.line(29, 19, 29, 28, "fur_s")
    h.line(21, 22, 21, 24, "fur_s").line(24, 23, 24, 26, "fur_s").px([(20, 25), (22, 26)], "fur_s")
    h.px([(24, 12), (25, 11), (26, 11), (27, 11), (28, 12)], "white")
    h.line(31, 15, 31, 17, "fur_s")
    return h.arr()


def side_bow():
    """The bow is on her left side, so the profile shows it only when she runs left (the mirrored row)."""
    return L().stamp(24, 10, BOW, BOW_KEY).arr()


def side_face():
    """The idle's heavy-lidded eye and small smile, seen from the side."""
    f = L()
    f.stamp(33, 19, [".ccc", "KKKK", "dgWG", ".dgG"], EYE_KEY)
    f.px([(32, 23), (33, 23)], "blush")
    f.px([(34, 24), (35, 25), (36, 25)], "outline")       # one corner only: the near one, curling up
    return f.arr()


SIDE = {
    "side_tail_base": side_tail_base, "side_tail_mid": side_tail_mid, "side_tail_tip": side_tail_tip,
"side_body": side_body, "side_chest": side_chest,
    **{f"side_arm_{n}": (lambda n=n: side_arm(n)) for n in SIDE_ARM},
    **{f"side_leg_{n}": (lambda n=n: side_leg(n)) for n in ("down", "fwd", "back", "up")},
    "side_ears": side_ears, "side_head": side_head, "side_bow": side_bow, "side_face": side_face,
}


def shift_x(a, dx):
    out = np.zeros_like(a)
    out[:, dx:] = a[:, :W - dx]
    return out


CHARACTER = {
    "tail_base": tail_base, "tail_mid": tail_mid, "tail_upper": tail_upper, "tail_tip": tail_tip,
    "hair_back": hair_back,
    "leg_l": lambda: leg("l"), "leg_r": lambda: leg("r"),
    "body": body, "chest": chest,
    "arm_l_down": lambda: arm_down("l"), "arm_r_down": lambda: arm_down("r"),
    "arm_l_raised_a": lambda: arm_stamp(ARM_RAISED_A, "l"), "arm_r_raised_a": lambda: arm_stamp(ARM_RAISED_A, "r"),
    "arm_l_raised_b": lambda: arm_stamp(ARM_RAISED_B, "l"), "arm_r_raised_b": lambda: arm_stamp(ARM_RAISED_B, "r"),
    "arm_r_chin": lambda: L().stamp(22, 26, ARM_CHIN, ARM_KEY).arr(),
    "arm_l_pump_up": lambda: arm_pump(ARM_PUMP_UP, "l", 9), "arm_r_pump_up": lambda: arm_pump(ARM_PUMP_UP, "r", 9),
    "arm_l_pump_down": lambda: arm_pump(ARM_PUMP_DOWN, "l", 11), "arm_r_pump_down": lambda: arm_pump(ARM_PUMP_DOWN, "r", 11),
    "ears": ears, "head": head, "blush": blush,
    **{f"eyes_{n}": (lambda n=n: eyes(n)) for n in EYES},
    **{f"mouth_{n}": (lambda n=n: mouth(n)) for n in ("smirk", "open", "flat", "frown")},
}
EFFECTS = {
    "bubble_1": lambda: bubble(1), "bubble_2": lambda: bubble(2), "bubble_3": lambda: bubble(3),
    "sweat": sweat, "sparkle_a": sparkle_a, "sparkle_b": sparkle_b,
}


def main(pkg):
    pkg = Path(pkg)
    (pkg / "parts").mkdir(exist_ok=True)
    for name, fn in CHARACTER.items():
        Image.fromarray(RGBA[shift_x(fn(), OFFSET_X)], "RGBA").save(pkg / "parts" / f"{name}.png")
    for name, fn in {**EFFECTS, **SIDE}.items():
        Image.fromarray(RGBA[fn()], "RGBA").save(pkg / "parts" / f"{name}.png")
    (pkg / "palette.json").write_text(json.dumps(PALETTE, indent=2) + "\n")
    print(len(CHARACTER) + len(EFFECTS) + len(SIDE), "parts,", len(PALETTE), "colours")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2])
