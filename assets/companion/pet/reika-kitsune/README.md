# reika-kitsune

Pixel-art pet for Hermes Agent: Reika, a chibi white foxgirl with a chin-length bob and a red bow, in a
pink yukata with a leaf-green obi.
One atlas, nine animation states, in the petdex/Codex layout Hermes reads.

The art is drawn on a **48×52 art-pixel grid** and exported at ×4, so every cell is 192×208 with no
anti-aliasing and no partial alpha.

## Layout

    constants.json       format constants and the pet.json fields. Fill from the pinned Hermes source.
    palette.json         24 named colours (the validator's limit). Every opaque pixel in the atlas is one of these.
    parts.json           layer order, outline groups, and which pose channels move each part
    parts/*.png          55 parts, each a full 48x52 RGBA layer at x1, without outline
    rig/pose.py          Pose and the compositor (adds the outlines)
    rig/states.py        one pure function of loop phase per state
    rig/bake.py          writes spritesheet.png, spritesheet.webp, pet.json
    rig/contact.py       contact sheets and preview GIFs
    tests/test_atlas.py  validator
    dist/                the atlas as baked by the author, with its contact sheets
    style-frame.png      approved idle frame at x1 (and @4x)
    reference/           what the art was drawn from, and the script that first drew the parts

## Use

Needs Python 3 with Pillow. The tests also run under pytest.

    python rig/bake.py --constants constants.json --out build/
    python tests/test_atlas.py                 # or: pytest tests/test_atlas.py
    python rig/contact.py --atlas build/spritesheet.png --out build/contact/

A fresh bake must show the same pixels as `dist/spritesheet.png`; the validator checks that.

To install by hand, copy `pet.json` and `spritesheet.webp` into `<HERMES_HOME>/pets/reika-kitsune/`
and select it (`hermes pets select reika-kitsune`).

## Format, as read from Hermes

Read from `NousResearch/hermes-agent` at `d29961679cdf` (2026-11-10). Check again at the revision
you pin; `constants.json` is the only place these numbers live.

- Atlas 1536×1872, 8 columns × 9 rows, cells 192×208 (`agent/pet/constants.py`).
- 6 frames per state, one loop every 1100 ms. Columns 7 and 8 stay empty.
- Row order: idle, running-right, running-left, waving, jumping, failed, waiting, running, review.
- `pet.json` carries `id`, `displayName`, `description`, `spritesheetPath`. The sheet may be `.webp`
  or `.png` (`agent/pet/store.py`).

## States

| Row | When Hermes shows it | What Reika does |
|---|---|---|
| idle | nothing happening | breathes, tail leans from side to side |
| running | a tool is executing, or a turn is in flight | runs toward the viewer: one foot landing in front, the other kicked back, fists pumping |
| review | reasoning | hand on the chin, eyes drift away and back |
| waiting | blocked on the user (approval, clarify) | eyes wide open, "..." bubble, foot tapping |
| waving | a turn finished cleanly | waves, eyes closed in a smile |
| jumping | a plan's todos are all done | crouches, jumps with both arms up, sparkles |
| failed | a tool or turn failed | slumps, ears down, shakes her head, sweat drop |
| running-right / running-left | the desktop pet strolls (roam) | runs in profile, leaning forward, hair and tail streaming behind |

The desktop app mirrors the whole sprite when the pet sits on the left half of the window, so the
waiting bubble and the waving hand swap sides there.

## Editing the art

- Edit the PNGs in `parts/` (Pixelorama, LibreSprite, Aseprite), then bake and run the validator.
- Keep to the colours in `palette.json`. To recolour, change both the parts and the palette.
- Do not draw outlines into the parts. The rig adds a 1-pixel outline around each group after it
  has moved the layers, which is why the outline always follows the silhouette.
- Leave the outer ring of the cell empty, and keep the feet on art row 50 (the outline's row).
- The `side_*` parts are a second view, a full profile facing right, used only by the two
  directional rows. `running-left` is that view mirrored, so there is nothing to draw twice.
- `side_bow.png` is drawn only in `running-left`, the row that shows her left side.
- `reference/authoring/make_parts.py` draws the flat-chest body by default; `REIKA_BUST=full` gives
  the earlier large-bust drawing (`chest.png` and `side_chest.png` are empty in the flat version).
- Timing and offsets live in `rig/states.py`. Everything moves in whole art pixels.
- `reference/authoring/make_parts.py` is how the parts were first drawn. Running it overwrites
  `parts/` with the original drawing, so do not run it after hand edits.

## Crispness

The desktop app draws the sheet with smoothing on, into a canvas of
`round(192 × scale) × devicePixelRatio` pixels. The pet is pixel-exact only when
`display.pet.scale × devicePixelRatio = 1` (and the pet's zoom is 1): scale 1.0 on a ×1 output,
0.5 on a ×2 output. Hermes' default scale is 0.33, which blurs this art.

## Credits

Drawn pixel by pixel in code by Claude (Anthropic) for Suzu, from his description and a screenshot of
the Reika VRM model (`reference/`). No third-party art or code is included.
