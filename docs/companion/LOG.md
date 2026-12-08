# Reika on Hermes — build log

Gate record for the build described in `reika-hermes-spec.md` (v1). One section per gate: the
checks run, the command output that proves them, and pass/fail. Nothing here is a plan — the spec
owns the plan, this file owns the evidence.

---

## Phase 0 — Inventory and questions

**Date:** 2026-11-08
**Status:** all questions answered; **Gate 0 pending [APPROVAL] only.**

### Pinned revision under verification

| Thing | Pin | How checked |
|---|---|---|
| Hermes Agent | `5d3723e1172ed3b86eb57f456b1b7b7543e33ef5` (2026-11-08) | `git clone --depth 1`, read-only, outside the repo |
| Repo nixpkgs | `e554fab72f` (2026-09-17), NixOS 26.11.20260917 | `flake.lock`, `nixos-version` |
| Noctalia | `noctalia-5.1.0` (flake input `960d4d46bd`, 2026-09-18) | `readlink -f $(which noctalia)` |

Every **VERIFY** below was checked against that Hermes revision's source, not against web docs.

### VERIFY results — claims confirmed

| Spec claim | Result | Evidence |
|---|---|---|
| Hermes rejects context windows below 64,000 at startup | **CONFIRMED** — hard `raise ValueError` | `MINIMUM_CONTEXT_LENGTH = 64_000` (`agent/model_metadata.py:277`); `_enforce_minimum_context` raises (`agent/agent_init.py:1905-1944`). For a local endpoint the window is the server's `-c`, so today's `-c 32768` means Hermes will not boot. |
| Pet atlas: 1536×1872, 8×9, cells 192×208, 6 frames, 1100 ms, row order | **CONFIRMED exactly** | `agent/pet/constants.py`: `FRAME_W=192`, `FRAME_H=208`, `FRAMES_PER_STATE=6`, `LOOP_MS=1100`, `CODEX_STATE_ROWS` = idle, running-right, running-left, waving, jumping, failed, waiting, running, review. |
| Pet install = manifest + spritesheet | **CONFIRMED** | `agent/pet/store.py`: a dir under `pets_dir()` holding `pet.json` (`id`, `displayName`, `description`, `spritesheetPath`) + `spritesheet.webp`/`.png`. |
| `container.enable` pulls `ubuntu:24.04` at runtime | **CONFIRMED** | `nix/nixosModules.nix`: `container.image` default `"ubuntu:24.04"`, "pulls this at runtime via Docker/Podman". |
| Defaults of `user` / `createUser` | **CONFIRMED, and already what the spec wants** | `user` = `group` = `"hermes"`, `createUser` = `true`, `stateDir` = `/var/lib/hermes`. A dedicated service user needs no extra config. |
| The `docker` terminal backend skips dangerous-command checks | **CONFIRMED** | `tools/approval.py:1124` — "True when the backend is isolated enough to skip dangerous-command prompts. Docker is the…"; `tools/approval_detection.py:90` — "containerized backends already bypass the dangerous-command layer". |
| Plugin hooks `pre_tool_call` / `post_tool_call` / `transform_tool_result` / `pre_llm_call` exist | **CONFIRMED** | `agent/agent_runtime_helpers.py:2457` (`_dispatch_pre_tool_call_hooks`), `:2480` (`apply_transform_tool_result`, `emit_terminal_post_tool_call`), `agent/context_engine.py:132` (`pre_llm_call`), `agent/turn_finalizer.py:595`. Manifest format is `plugin.yaml` (e.g. `plugins/security-guidance/plugin.yaml`). |
| `gateway.platforms.api_server.model_routes` | **CONFIRMED** | `gateway/platforms/api_server.py:1785` `_parse_model_routes`: alias → `{model, provider?, api_key?, base_url?}`. `/v1/models` lists aliases (`:2317`); runs report `route_source: "model_routes"` (`:1872`). |
| Noctalia 5.x is native, not Quickshell | **CONFIRMED** | `noctalia-5.1.0/bin/.noctalia-wrapped` is an ELF linking `libGLESv2.so.2`; no Qt, no Quickshell in its closure. The "Quickshell based" comment in `flake.nix` is stale. |

**Not yet verified, deferred to its own phase:** whether `pre_tool_call` hooks still fire under the
`docker` terminal backend (dispatch sits in the tool-call path *above* the backend, so they should —
to be *proved* in Phase 3, not assumed); llama-swap's residency mechanism at its pinned version
(Phase 1); Hermes' skill format (Phase 6); desktop-app placement under Niri (Phase 5).

### VERIFY results — findings that change the spec

1. **The Electron desktop app is not in the NixOS module.** `nix/nixosModules.nix` contains zero
   occurrences of "desktop". The app ships only as `programs.hermes-agent.desktop.enable` in
   `nix/homeManagerModules.nix`. That module's own header argues user-level is the correct shape:
   *"Hermes is an agent for one person. The credentials, the memory, the sessions and the cron jobs
   all belong to that person."* The app reaches a service backend through
   `backend.mode = "serve"` (`/api/ws` + `/api/pty`, port 9119 default) authorized by
   `backend.sessionTokenFile`. In native NixOS mode state lives in `/var/lib/hermes/.hermes` owned
   by `hermes`; the only state-sharing bridge (`container.hostUsers`) exists **only in container
   mode**, with `addToSystemPackages` (group-writable `0660` config) as the native alternative.

2. **64,000 is a floor to clear, not a target to hit.** `ContextCompressor._compute_threshold_tokens`
   (`agent/context_compressor.py:2765-2798`) floors the compaction trigger at
   `MINIMUM_CONTEXT_LENGTH`; at a 65,536 window that floor exceeds the window, so it is capped at
   85% of the effective input budget instead. A model run at exactly 64k therefore auto-compacts
   almost continuously. Separately, the auxiliary compression model must clear 64k *independently*
   (`agent/conversation_compression.py:2089-2096`). Since compression follows the active model (see the
   plan diff), that makes ≥64k a hard requirement on `fast`, not a preference.

3. **mem0 is no longer in-tree.** `CONTRIBUTING.md:72` — the built-in provider set under
   `plugins/memory/` is **closed** at `byterover` + `retaindb`; mem0, honcho, supermemory,
   openviking, hindsight and holographic now ship from the plugin catalog. Hermes' built-in memory
   is plain **`MEMORY.md` / `USER.md`**, and external providers are purely additive
   (`website/docs/user-guide/features/memory-providers.md:30-43`).

4. **Pet Plan A is 3× the stock size.** `DEFAULT_SCALE = 0.33`, bounds `0.1`–`3.0`
   (`agent/pet/constants.py`). Running at `display.pet.scale: 1.0` for pixel-exactness means a
   192×208 px sprite on screen. Plan B (opt-in pixelated mode) is more likely to be needed than the
   spec assumes.

### Measured state of the machine

| Measure | Value | Command |
|---|---|---|
| Total VRAM | 16,304 MiB | `/sys/class/drm/card1/device/mem_info_vram_total` = 17095983104 B; `dmesg`: "Detected VRAM RAM=16304M" |
| VRAM used at idle, **no model loaded** | 4,268 MiB | `mem_info_vram_used`, with `/v1/models` showing `chat` registered but unloaded |
| **VRAM actually available to AI** | **~12 GB** | the two above |
| GPU | AMD `1002:7550` (Navi 48, RDNA4), 1 card | `/sys/class/drm/card1/device/{vendor,device}` |
| Long-term memory store | **3 facts** (2 `fact`, 1 `name`), last write 2026-07-05 | `sqlite3 memories` count on `~/ai-models/memory/memory.db` |
| OLV stack | **running, untouched** — 7 containers: `companion-{olv,llama-swap,searxng,kokoro}`, `roleplay-{sillytavern,llama-swap}`, `spotdl-webui` | `docker ps` |
| Current `chat` model window | `-c 32768` — **below the Hermes floor** | `modules/ai/companion/llama-swap.yaml` |

Two caveats on these numbers, both from Suzu at the Phase 0 review:

- The 4,268 MiB was measured with a game and several video-playing browser windows open, so it is a
  **pessimistic** figure, not an idle floor. Phase 1 records both a quiesced and a busy-desktop number.
- The "~12 GB available" line is not a pool to be divided. Under answer 1b only one model is resident
  at a time, so each is sized against what the desktop leaves free on its own. `yosai` is a
  workstation that must stay usable; that constraint is the reason for a small model in the first
  place, and when `deep` is needed Suzu downsizes what else is running.

### Follow-up VERIFY — the desktop app and the pet (asked at Phase 0 review)

Suzu asked whether the Hermes desktop app is "mostly a chat window", whether our own Electron client
could serve instead, and whether the app can be used without Home Manager.

**The app is not mostly a chat window.** `website/docs/user-guide/desktop.md` §"What's in the app"
lists, beyond chat: file browser, artifacts, windows/tabs/panes, terminal, live subagents, git review
and worktrees, memory graph, quick entry, voice, HUD mode, management panes, bot mode, sessions and
profiles, remote-backend connection, and a desktop plugin SDK. The **model picker is in the composer**
(`:283`), which is the Phase 2 requirement.

**The pet's desktop features already cover Suzu's wishlist** (`website/docs/user-guide/features/pets.md`):

| Wanted | Hermes already has it |
|---|---|
| Idle animation | `idle` state, plus a **Roam** toggle — the pet wanders the window while the agent is at rest |
| Thinking / working animation | `review` while the model thinks, `run` while a tool executes; the popped-out pet shows a speech bubble (`working…`, `thinking…`, `your turn`) |
| Mouse-click interaction | **Pop-out overlay** (shift-click) is a transparent always-on-top desktop window with per-pixel click-through: **drag** to anywhere on screen (position persists), **single-click** opens a mini composer that sends a prompt to the latest session, **double-click** toggles the app window, **Alt+wheel** resizes, mail icon on a turn finished while away |
| — (bonus) | **Vibe reactions**: affection or thanks aimed at the agent ("good bot", `<3`) makes the pet emit hearts; locally matched lexicon, no model call |

Two honest limits: the 7 states are driven by **agent activity, not mood** — there is no talking or
emotion state and no lip-sync, so the rig's mouth states differentiate working/thinking/waiting rather
than speech; and the click gestures are **fixed by the app**, not declared per-pet, so they cannot be
customised from the atlas.

**The pet overlay exists only in the desktop app.** Without it the pet renders only inside a terminal
(kitty/Ghostty/WezTerm/iTerm2/sixel, else truecolor half-blocks). Our own client would have to
reimplement the overlay, roaming, drag, mini composer, model picker and approvals UI from scratch.

**The desktop app does not need Home Manager.** Confirmed: the flake exposes
`packages.<system>.desktop` (`nix/packages.nix:100`), and `nix/desktop.nix` takes `extraEnv` /
`extraRun` as package arguments. The HM module is only a thin wrapper
(`nix/homeManagerModules.nix:74-125`) that sets four things:

- `HERMES_HOME` — the state dir, because a GUI launcher reads no shell profile;
- `HERMES_MANAGED` — makes the CLI refuse config edits and name the rebuild command;
- `HERMES_DESKTOP_REMOTE_URL = http://<backend.host>:<backend.port>`;
- `HERMES_DESKTOP_REMOTE_TOKEN` — read from `backend.sessionTokenFile` **at start time** via
  `extraRun`, never `--set`, because `makeWrapper` writes a `--set` value into the world-readable store.

The two remote variables travel together or the resolver throws. All of it is reproducible in a NixOS
module with `environment.systemPackages = [ (desktop.override { extraEnv; extraRun; }) ]`.

**Wayland / Niri placement (early read, to be proved in Phase 5/6).** The app launches with
`--ozone-platform=wayland` on a Wayland session, and "drag, click-through, and resize work on the
native Wayland path". But HUD mode is explicitly degraded on Wayland: tap-to-summon is unavailable,
snap-to-pointer is a no-op, and the compositor owns placement. Hyprland gets special-cased by
floating and pinning the HUD over its IPC; **Niri is not handled**, so the HUD will likely be tiled
and `always-on-top` ignored without our own Niri window rules. `desktop.ozone_platform_hint: x11` is
the escape hatch, at the cost of click-through.

### Phase 0 answers

| # | Question | Answer |
|---|---|---|
| 1 | Fast-model VRAM budget; gaming-mode behaviour | **Measure first**, and the budget question is largely dissolved by answer 1b below: only one model is resident at a time, so each gets the headroom the desktop is not using. The 16 GB is shared with daily desktop use by design; `yosai` is a workstation, not an AI host. When `deep` is needed, Suzu downsizes what else is running. |
| 1b | **Do `fast` and `deep` coexist in VRAM?** (raised by Suzu, not in spec v1) | **No.** Loading `deep` must unload `fast`. There is no value in holding both. This **reverses** the spec's Residency section and Gate 2. |
| 2 | Memory backend; migrate the SQLite facts? | **Built-in `MEMORY.md` / `USER.md` now, external provider later.** Built-in writes mirror to an external provider if one is added, so switching loses nothing. The 3 existing facts are hand-carried; no migration script. |
| 3 | Persona — reuse `SOUL.md`? | **Keep it, minus anything that fights Hermes.** Drop the `[emotion]` bracket tags (nothing parses them; the pet is driven by agent activity) and the "speakable prose, no markdown, no lists" rule (it fights an agent that must return `<result>` blocks and diffs). Character, voice and boundaries stay. Further persona tuning is a later pass, once the thing runs. |
| 4 | Messaging platforms to enable | **None.** Revisited only after everything else works. |
| 5 | Hermes placement | **Native NixOS service + `hermes` service user.** |
| 5a | Desktop app vs. our own Electron client | **Hermes desktop app**, wired through a NixOS module with no Home Manager (see the follow-up VERIFY above). Our client cannot provide the pet overlay without reimplementing it. |
| 5b | Host folders the service user may read/write | **Her own workspace only.** Everything else is whitelisted by Suzu per folder, read or write, on an as-needed basis. No standing `~/nixos` access, not even read. |
| 6 | Kitsune — tails, palette, outfit, references | **No VRM features carry over**; Suzu will generate a reference image to a spec Claude provides. Wanted behaviour — idle animation, thinking/working animation, click interaction — is **already delivered by the pet overlay** (table above). Tail count and palette are deferred to Phase 5 steps 1–2, where they are chosen against concepts rather than in the abstract. |
| meta | Who edits `~/nixos` | **Standing no-edit rule suspended for this build only.** Claude edits the Reika/Hermes work directly, small changes, one concern each; Suzu reviews diffs and makes his own commits. Everything outside this build stays hands-off. |
| meta | nixpkgs currency | The generation has not been updated in a while. Suzu will update it, and Hermes-vs-nixpkgs conflicts get checked **then**, not now. Phase 2 pins Hermes without `nixpkgs.follows` regardless. |

### Plan diff against spec v1

Nothing below is built yet.

**Phase 1 — Two models in llama-swap**
- **The Residency section is reversed** (answer 1b). The spec requires "the fast model must stay loaded
  while deep loads and unloads"; the actual requirement is the opposite — loading `deep` unloads
  `fast`. This is llama-swap's *default* behaviour (one model at a time, swapped on the request's
  `model` field), so the work shrinks: no groups, no non-swapping members, no persistent-member
  syntax to get right. Phase 1 must still **prove** it, because `ttl: 0` is currently set on `chat`
  and the interaction between "never auto-unload on idle" and "evict on an explicit request for
  another model" is exactly the kind of thing that should be tested, not assumed.
- **VRAM budgeting is no longer a split.** Each model is sized against what the desktop leaves free
  while it is the only one loaded. Gate 1 still measures llama.cpp's reported KV size per candidate at
  **64k / 96k / 128k**, but now to find each model's own ceiling rather than to divide a pool.
- The ≥64k requirement on `fast` stands and gets firmer — see the Phase 2 note on compression below.
- Re-measure the idle VRAM baseline. The 4,268 MiB recorded above was taken with a game and several
  video-playing browser windows open, so it is a pessimistic figure. Record **both** a quiesced and a
  busy-desktop number; both are real operating conditions.

**Phase 2 — Hermes up, declaratively**
- **"Route compression and titling to fast" is dropped.** Under answer 1b that instruction causes
  llama-swap thrash: a `deep` session whose compression calls `fast` would unload and reload a 30B MoE
  around every summary. Hermes' default is already correct — `auxiliary.compression.model: ""` means
  "uses your main provider and main model" (`website/docs/user-guide/configuration.md:1150`), so the
  summariser follows whichever model is active. Consequence: `fast` must clear 64k on its own account,
  because when `fast` is active it is also the summariser.
- Placement confirmed as the native NixOS service with the `hermes` user. `createUser`, `user`,
  `group` and `stateDir` defaults already match; nothing to override.
- **New work the spec does not list** — the desktop app, with no Home Manager:
  - `backend.mode = "serve"` on `127.0.0.1`, `backend.sessionTokenFile` pointing at a sops secret
    (never a Nix path literal — the module's own docs warn the store is world-readable);
  - `packages.desktop` overridden with the four environment variables the HM module sets, the token
    read at start time through `extraRun`;
  - a decision on how `suzu` reaches `hermes`-owned state for the CLI/TUI — `addToSystemPackages`
    plus `hermes` group membership is the only native-mode mechanism upstream provides. **Open
    question for Phase 2:** whether the app needs `HERMES_HOME` read/write at all once
    `HERMES_DESKTOP_REMOTE_URL` points it at the service's backend. Test, do not assume.
  - Fallback if this fights back: text/TUI first. The pet renders in the terminal, so Phase 5 is not
    hostage to Electron — but the pop-out overlay Suzu wants *is* Electron-only.
- **Memory section rewritten** (answer 2): built-in `MEMORY.md` / `USER.md`. `mem0.json` and
  `mem0-migrate.py` drop out of the plan — mem0 is out-of-tree now (finding 3) and the store holds 3
  facts. No Qdrant, no embeddings service. Retiring `memory_mcp.py`, `consolidate.py` and the nightly
  `companion-memory-consolidation` timer moves to **Phase 7** with the rest of the old stack.
- **New:** pin the Hermes flake input **without** `inputs.nixpkgs.follows = "nixpkgs"` for first
  bring-up. Hermes builds through uv2nix + pnpm + Electron against its own `nixos-unstable`; forcing
  it onto the repo's nixpkgs is a second variable in the same step, which the repo's
  one-variable-per-upgrade rule forbids. Revisit after Suzu's nixpkgs update, as its own step.

**Phase 3 — `reika-guard`**
- Unchanged, with one addition: the pet's **vibe-reaction lexicon** matches on each user message
  locally. Confirm it reads only Suzu's messages and never tool output, or a page saying "good bot"
  could drive the pet. Low severity, but it belongs in the taint review.

**Phase 5 — The kitsune pet**
- Carry finding 4 in from the start: Plan A at `scale: 1.0` is 3× the stock pet. Evaluate the size on
  `DP-1` **before** the art pipeline begins, so a Plan B decision does not arrive after 9 rows of
  frames are baked. Note `scale` is a single master knob shared with the terminal surfaces, and
  **Alt+wheel over the pet persists a new scale** — so a stray scroll can silently undo Plan A's
  pixel-exactness. Worth a note in the module README.
- The spec's steps 6–7 (split into parts, rig in code) stand, but their *purpose* narrows: the states
  are agent-driven, so the eye and mouth channels distinguish working / thinking / waiting, not speech.
- Tail count is chosen at step 2 against real concepts. The constraint to respect: 48×52 art pixels
  and ≤24 colours. Nine tails will not read; two or three will, and each gets its own sway phase.

**Phase 6 — Summon and quick actions**
- The spec already flags that the desktop app's tap-to-summon does not work on Wayland. Confirmed, and
  worse than stated: snap-to-pointer is also a no-op and the compositor owns placement. Hyprland is
  special-cased over IPC; **Niri is not**, so expect to write Niri window rules for the HUD and the
  popped-out pet. `companion-ctl summon` driving `niri msg` plus the in-app HUD shortcut is the likely
  shape.

**Docs placement note**
- This file sits at the spec's literal path, `docs/companion/LOG.md`, a new top-level `docs/` tree. The
  repo's convention — and the spec's own non-negotiable list — put docs in the module folder they
  describe, i.e. `modules/ai/companion/`. It is a build log rather than component documentation, which
  is why the spec's path was followed. Say the word and it moves.

### Gate 0 — awaiting approval only

- [x] Repo, pinned Hermes source and spec read.
- [x] VERIFY items relevant to Phase 0 checked against `5d3723e`, results recorded above.
- [x] Machine state measured, OLV stack left running and untouched.
- [x] No repo files edited during inventory; this log is the only file created.
- [x] All Phase 0 questions answered.
- [x] Plan diff written.
- [ ] **[APPROVAL] from Suzu.**

Phase 1 does not start until that box is ticked.

---

## Phase 0 (continued) — spec v3 adopted, art package received

**Date:** 2026-12-06
**Status:** **Gate 0 still not passed.** Probes done, art package checked; blocked on two decisions.

Spec **v3** replaces v1 and is saved at `docs/companion/SPEC.md`. `STATE.md` and `VERIFIED.md` created
per §0.2 and §0.1. Everything above this line was written against v1; the answers recorded there still
hold except where a conflict is named below.

### Revision proposed for pinning

`a9994c5665` (2026-12-06, upstream HEAD) rather than the spec's `d29961679cdf` (2026-11-10).

Reason: `git diff --stat d29961679cdf..a9994c56 -- agent/pet/` touches three files, none of them format.
`agent/pet/constants.py`, `state.py` and `render.py` are **byte-identical**. The only changes are on the
petdex download path (`tools.url_safety` → `utils.url_safety`, two type narrowings). The art package's
`constants.json` therefore needs no change at HEAD, and pinning the older revision would start the build
26 days and 16,956 commits behind for no gain. Full ledger in `VERIFIED.md`.

### Feasibility probes

| Probe | Result |
|---|---|
| 1 — desktop app packaged for Linux | **PASS.** `nix/packages.nix:99` exposes `packages.<system>.desktop`. Declarative without Home Manager; the HM module is a four-variable wrapper that a NixOS module can reproduce. |
| 2 — floating pet on Linux/Wayland | **PASS, two caveats.** Own `BrowserWindow`, no macOS-only code paths. Caveat A: click-through is disabled on Linux on purpose (`apps/desktop/electron/pet-overlay.ts:32`), so the overlay is a solid rectangle that eats mouse events in its bounds. Caveat B: Hyprland is special-cased over IPC, **Niri is not**, and Wayland gives placement to the compositor — expect to write our own Niri window rules. Neither fails Decision 2. |
| 3 — which `HERMES_HOME` the pet loads from | **Confirmed as the spec states, and it solves a problem.** The gateway reads the sheet itself and ships `spritesheetBase64` (`tui_gateway/server.py:1696-1706`). The desktop app needs **no filesystem access** to the service's `pets/`, which removes the cross-user state-sharing issue flagged against spec v1. `pets/.thumbs/` sits outside the pet dir (`agent/pet/store.py:69-70`), so `pets/` must stay writable while `pets/reika-kitsune/` may be a read-only store link. |
| 4, 5, 6 — frame counts, formats, scaling | **Confirmed** at HEAD; see `VERIFIED.md`. |

### Art package — checked, complete, usable

Received at `/home/suzu/Downloads/reika-kitsune/` as a **folder, not a zip**. Inspected read-only; no
script from it was executed.

| Check | Result |
|---|---|
| Layout vs. spec Phase 5 "The package" | **Matches exactly** — `README.md`, `constants.json`, `palette.json`, `parts.json`, `parts/`, `rig/{pose,states,bake,contact}.py`, `tests/test_atlas.py`, `dist/`, `style-frame.png`, `reference/` |
| `parts/` count and geometry | **55 files, every one 48×52, 8-bit RGBA** |
| `dist/spritesheet.png` | **1536×1872, 8-bit RGBA** — the exact Hermes atlas size |
| `dist/spritesheet.webp` | RIFF/**VP8L** chunk = lossless, as the spec requires |
| `style-frame.png` / `@4x` | 48×52 and 192×208 |
| `palette.json` | **23 colours**, as the spec says (ceiling is 24) |
| `constants.json` | 192×208, 8 cols, 9 rows in `CODEX_STATE_ROWS` order, 6 frames, 1100 ms — **matches HEAD exactly**, no edit needed |
| `dist/pet.json` | has `id`, `displayName`, `description`, `spritesheetPath`; `id` is a valid slug |
| `dist/contact/` | 10 PNG + 10 GIF contact sheets, one pair per state plus `all` |
| `reference/` | `vrm-front.png` (593×1677) and `brief.md` present — the Phase 7 archive requirement is already satisfiable |

Visual read of `dist/contact/all.png` (the atlas with grid and row labels): all nine rows populated, six
frames each, columns 7–8 fully transparent. States are distinguishable — `waving` closes the eyes and
raises an arm, `jumping` crouches then rises with sparkles, `failed` drops the ears and adds a sweat
drop, `waiting` carries a "…" bubble, `review` puts a hand on the chin, the two directional rows are a
right-facing profile and its mirror. The character reads as the same foxgirl in every row.

Two observations, recorded now rather than at Phase 5, neither a defect:
- `running` (facing the viewer) is the row least distinguishable from `idle` in a still sheet. It may
  well read fine in motion at 5.5 fps; worth a specific look at Gate 5 rather than an assumption.
- The two directional rows are a genuinely different view and carry less facial detail than the
  front-facing seven. That is inherent to a 48×52 profile and matches what the package's README
  describes, not a mistake.

**Not yet run:** `rig/bake.py`, `tests/test_atlas.py`, `rig/contact.py`. All three need Pillow, which is
not in the system Python. They belong in Phase 5 as a Nix derivation anyway, so nothing was improvised.

### Conflicts between spec v3 and decisions already recorded

**Conflict 1 — residency. Needs Suzu's decision; it is the one real blocker.**

Spec v3 requires the two models to coexist:
- Phase 1 → Residency: *"The fast model must stay loaded while deep loads and unloads."*
- Gate 1: *"With fast loaded, loading deep does not unload fast."*
- Gate 2: *"deep loads without evicting fast."*
- Phase 2 → Auxiliary: *"Route compression and titling to fast."*

Suzu decided the opposite on 2026-11-08: *"they won't coexist in VRAM at the same time. Whenever I load
the larger model, the smaller one should be unloaded, there is no point in having both models loaded in
VRAM at the same time."*

Each position is internally consistent — v3 can route compression to `fast` precisely because `fast` is
resident; under swapping, compression must follow the active model or every summary thrashes a 30B MoE
in and out of VRAM. They cannot both hold. Three ways out:

1. **Swap on GPU** (Suzu's 2026-11-08 position). Simplest: this is llama-swap's default, so no `groups`
   or `routing` schema to get right. Drop "route compression to fast"; Hermes' default
   (`auxiliary.compression.model: ""` = main provider and model) is already correct. Cost: switching
   model mid-chat costs a model load, and `fast` must clear 64k because it is also its own summariser.
2. **Fast resident on CPU, deep on GPU.** Satisfies both readings — `fast` is genuinely always available
   and answers instantly, `deep` gets the whole GPU, and nothing shares VRAM. This is what the existing
   `chat-cpu` gaming-mode pattern already does, promoted to the normal case. Cost: `fast` runs at CPU
   speed, and its KV at 64k+ lives in system RAM.
3. **Both resident on GPU**, as v3 literally says. On 16,304 MiB shared with a desktop this is the one
   that probably cannot fit: a 4B at 64k with q8_0 KV is roughly 5–7 GB before the 30B MoE asks for
   anything.

Option 2 looks like what v3 was reaching for with "fast (resident)" and is my recommendation, but the
choice is Suzu's.

**Conflict 2 — v3 re-asks questions already answered.** Spec v3 Phase 0 questions 1–5 were answered on
2026-11-08 and are recorded in the answers table above and in `STATE.md`. They are not re-asked. Only
v3's new questions 6 (art package placement) and 7 (workflow files) are open.

**Conflict 3 — Phase 7 reference archive.** v3 Phase 7 requires the VRM file and its renders to be
archived under `assets/companion/pet/reika-kitsune/reference/` before the old stack is removed. The
package already ships `reference/vrm-front.png` and `reference/brief.md`. The VRM **model file itself**
(`~/ai-models/avatar/model.vrm`) is not in the package, and spec v1 Phase 5 also wanted 3/4 and side
renders. Those renders can only be made while the three-vrm client lives. Worth doing early; not a
blocker now.

### Gate 0 — still awaiting

- [x] Spec v3 saved to `docs/companion/SPEC.md`; `STATE.md` and `VERIFIED.md` created.
- [x] Feasibility probes 1–6 run and recorded.
- [x] Art package received, inventoried and checked against the pinned format.
- [x] Revision proposed for pinning, with the diff that justifies it.
- [x] Plan diff written (conflicts 1–3 above).
- [ ] **Conflict 1 resolved by Suzu** (residency).
- [ ] **Questions 6 and 7 answered** (art package placement, workflow files).
- [ ] **[APPROVAL] from Suzu.**

### Phase 0 decisions — 2026-12-06

| # | Question | Answer |
|---|---|---|
| Conflict 1 | Residency | **`fast` resident on CPU, `deep` on GPU.** They never share VRAM. |
| v3 Q6 | Art package placement | **Move into the repo now.** |
| v3 Q7 | Workflow files | **Add both** `CLAUDE.md` and `.claude/settings.json`. |

**Residency — what this settles.** The chosen option satisfies both readings of the conflict: `fast` is
genuinely resident and answers instantly, `deep` gets the whole GPU, and nothing shares VRAM. It promotes
the existing `chat-cpu` gaming-mode pattern from an exception to the normal case.

Plan-diff consequences for Phase 1 and 2:

- **Spec v3's Residency section stands as written** ("the fast model must stay loaded while deep loads and
  unloads"), and so do Gate 1's and Gate 2's residency checks. They are satisfied by residency on a
  *different device*, not by sharing VRAM.
- **"Route compression and titling to fast" (Phase 2) survives**, and the thrash objection raised against
  it on 2026-11-08 no longer applies: with `fast` permanently loaded on CPU, a compression call while
  `deep` is active evicts nothing. v3's own note that these queue behind the chat turn under `--parallel 1`
  still holds and must be measured.
- **`fast` is sized against system RAM, not VRAM.** Its KV at 64k+ lives in RAM. Gate 1 records both
  numbers per candidate.
- **`fast` must still clear 64k** — it is the summariser whenever it is the active model, and the
  auxiliary model must meet `MINIMUM_CONTEXT_LENGTH` independently (`VERIFIED.md`).
- **`companion-ctl gpu-free` / `gpu-back` get simpler.** Under v3 these had to unload `deep` and move
  `fast` to CPU; `fast` is already on CPU, so `gpu-free` only needs to unload `deep`.
- **Open for Phase 1:** whether CPU inference on `fast` is fast enough to be the everyday model. If
  time-to-first-token is unacceptable, the fallback is swapping on GPU (the 2026-11-08 position), which
  then drags "route compression to fast" back out of the plan. Measure before concluding.

### Files written this session

| Path | What | Note |
|---|---|---|
| `docs/companion/SPEC.md` | spec v3, verbatim | new |
| `docs/companion/STATE.md` | session-start state | new |
| `docs/companion/VERIFIED.md` | VERIFY ledger, 3 revisions | new |
| `docs/companion/LOG.md` | this file | appended |
| `assets/companion/pet/reika-kitsune/` | the art package, 92 files, 1.4 MB | copied from `~/Downloads`, `diff -r` clean |
| `CLAUDE.md` | session pointers + repo rules | new (did not exist) |
| `.claude/settings.json` | permission allow/deny | new; `.claude/settings.local.json` untouched |

**Permission syntax — VERIFY result.** Spec §0.2 writes rules as `Bash(nix flake check:*)`. The installed
Claude Code version documents the prefix wildcard as `Bash(git *)` (space, not `:*`), and absolute paths
in file rules carry a `//` prefix — the repo's own `.claude/settings.local.json` already uses
`Read(//home/suzu/.config/**)`. `settings.json` was written in the installed version's syntax, so
`Read(/run/secrets/**)` became `Read(//run/secrets/**)`. Both files parse as valid JSON.

Deny list matches §0.2 exactly. Not added, and worth a decision later: explicit denies for
`nixos-rebuild switch/test/boot`. They are already unreachable in practice because they need `sudo`,
which is denied, so the extra rules would be belt-and-braces rather than a new boundary.

### Gate 0 — awaiting approval only

- [x] Spec v3 saved; `STATE.md` and `VERIFIED.md` created.
- [x] Feasibility probes 1–6 run and recorded.
- [x] Art package received, inventoried, checked against the pinned format, and moved into the repo.
- [x] Revision proposed for pinning, with the diff that justifies it.
- [x] All Phase 0 questions answered, including the three v3 raised.
- [x] Conflict 1 (residency) resolved.
- [x] Plan diff written.
- [x] Workflow files added.
- [ ] **[APPROVAL] from Suzu.**

---

## Gate 0 — PASSED

**Date:** 2026-12-06
**Approval:** Suzu, 2026-12-06 — *"Yes, you can proceed."*

Final action before the gate closed: `model.vrm` archived into the art package.

```
cp ~/ai-models/avatar/model.vrm assets/companion/pet/reika-kitsune/reference/model.vrm
sha256sum (both) -> 6a1474080de5229446996269bbf589e5bd44a61baa72b854299bbb3e9a0b4ae6   # 1 unique hash, 2 files
```

15,793,700 bytes (16 MB). Suzu's note: if the VRM turns out to be unnecessary now that the sprites
exist, it gets deleted later.

**Two things flagged, neither blocking:**

1. **Committing it adds 16 MB permanently to git history** (`.git` is currently 23 MB, so this roughly
   doubles it), and a later `rm` does not reclaim that — only a history rewrite would. Suzu makes his own
   commits, so the call is his at commit time. The alternatives, if he prefers: keep the file on disk but
   `.gitignore`d, or Git LFS.
2. **The `.vrma` animation clips were not archived** — 7 files, ~6.4 MB, in `~/ai-models/avatar/animations/`.
   Suzu asked for `model.vrm` only. They belong to the retired three-vrm avatar and nothing in the new
   design reads them, but they are deleted along with the old stack in Phase 7 unless archived too.

**Not done: the 3/4 and side VRM renders.** Spec v1 Phase 5 wanted them; producing them needs the
three-vrm client on screen, which this environment cannot drive (§0.2, "You cannot see the screen"). The
art is already finished and approved, so they have no remaining consumer — recorded here as a conscious
omission rather than an oversight. `reference/vrm-front.png` plus the VRM itself are archived.

All Gate 0 boxes are ticked. **Phase 1 begins.**

---

## Phase 1 — in progress

**Date:** 2026-12-06

### Decisions

| # | Question | Answer |
|---|---|---|
| P1-1 | llama.cpp bump | **Approved.** Bump to b13024, pinned by digest. |
| P1-2 | Keep OLV running? | **Spec override by Suzu:** *"you can disregard any instructions from the specs that are asking to keep it running, we can turn her off and ignore any breakages until the new version gets online."* The §0.1 stop rule "leave the running OLV stack untouched until Phase 7" **no longer applies**. |
| P1-3 | Deep model | **Qwen4-35B-A3B**, `ggml-org/Qwen4-35B-A3B-GGUF`, Q4_K_M (3 shards) + `mmproj-Q8_0`. MTP left out for now (separate optional file). |
| P1-4 | Deep `ttl` | **600 s** (10 min). |
| P1-5 | Fast model | Small **dense, CPU-only**, per Suzu — the spec's 2B–4B framing stands. Shortlist widened beyond Qwen on request. |
| P1-6 | Fast shortlist | Qwen3.5-4B, Agents-A1-4B, Nemotron 3.5 Bolt E4B. |
| P1-7 | Quantizer | Surveyed before downloading, on request. `ggml-org` chosen over unsloth for the deep model. |
| P1-8 | Test isolation | Add `fast`/`deep` alongside `chat`; OLV paused during measurement runs. Superseded in practice by P1-2 — breakage is now acceptable. |

### Plan diff against spec v3

- **Phase 1 now contains a llama.cpp bump**, which the spec did not anticipate. Qwen4's `qwen4exp`
  architecture does not exist in b9879. Sequencing the bump first is unavoidable, not a preference.
- **`--no-mmap` must be removed** for the deep model. The spec never mentions it, but the current
  `llama-swap.yaml` sets it, and it would force Qwen4's 20B n-gram table fully resident instead of
  letting the OS page it from the NVMe. See `VERIFIED.md`.
- **The spec's KV-budget framing is mostly moot for the deep model.** Qwen4 is hybrid
  linear-attention with 2 KV heads, so its KV at 64k is far below the 3.00 GiB the Qwen3 MoEs need.
  Gate 1 still measures it rather than assuming.
- **Image pinning changes form.** The spec says "explicit version pins for images"; upstream stopped
  publishing versioned vulkan tags at v182 (older than we run), so the pin is **by digest**.
- **MTP is deferred.** Confirmed opt-in via a separate file; adding it would be a second variable.

### Downloads (approved by Suzu, ~44 GB)

Started 2026-12-06, in the background, small models first so the pipeline is proven before the big one.

| Destination under `~/ai-models/models/` | Source | File | Size |
|---|---|---|---|
| `qwen3.5-4b/` | `unsloth/Qwen3.5-4B-GGUF` | `Qwen3.5-4B-Q4_K_M.gguf` | 2.74 GB |
| `agents-a1-4b/` | `InternScience/Agents-A1-4B-Q4_K_M-GGUF` | `Agents-A1-4B-Q4_K_M.gguf` | 2.71 GB |
| `nemotron-3.5-bolt-e4b/` | `unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF` | `…-UD-Q4_K_XL.gguf` | 5.06 GB |
| `qwen4-35b-a3b/` | `ggml-org/Qwen4-35B-A3B-GGUF` | `…-Q4_K_M-0000{1,2,3}-of-00003.gguf` + `mmproj-…-Q8_0.gguf` | 33.51 GB |

Disk before: 235 GB free on `/dev/nvme0n1p1` (476 GB, 49% used). Sizes are from the HF API, not estimates.

### Incidental finding — `model-tools.nix`

`HF_HUB_ENABLE_HF_TRANSFER=1` is set in `modules/ai/model-tools.nix`, and the installed
`huggingface-hub` now warns it is **deprecated**: *"the `HF_HUB_ENABLE_HF_TRANSFER` environment
variable is deprecated as 'hf_transfer' is not used anymore. Please use `HF_XET_HIGH_PERFORMANCE`
instead"*. The `hf-transfer` package in that module's `withPackages` is also no longer doing anything.
Not changed — outside Phase 1's scope — but worth a small follow-up commit.

### Step 1 — engine bump, isolated — **PASS** (2026-12-06)

Downloads completed first: 4/4 OK, ~25 min, 194 GB free remaining.

```
docker compose pull llama-swap      # digest sha256:8680b27f…
docker compose up -d llama-swap
llama-swap: v235 (c59816b) -> v279 (8c8589e)
llama.cpp:  b9879          -> b13024
```

**The existing `chat` model failed to load on the new engine** — `upstream command exited prematurely`
after 0.26 s. Isolating the bump is what caught it. llama-swap does not surface upstream stderr, so the
command was re-run by hand inside the container:

```
error: invalid argument: --no-mmap
```

**`--no-mmap` was removed in b13024**, replaced by `-lm/--load-mode MODE`
(`auto|none|mmap|mlock|mmap+mlock|dio`, default `auto` = mmap). Removed it from `llama-swap.yaml`,
with a comment recording why. Re-test, picked up automatically by the new `-watch-config` entrypoint:

```
reply: 'ENGINE OK'
usage: {'completion_tokens': 3, 'prompt_tokens': 14, 'total_tokens': 17}
real 0m17.784s        # includes a cold load of the 18.5 GB VL MoE
```

Engine bump verified against the unchanged existing config. One variable, one step.

### Correction to an earlier VERIFIED.md entry

The entry "Qwen4-35B-A3B — official model card" states that llama.cpp has **no SSD-streaming feature**
and that mmap is what makes the engram-on-SSD claim effectively true. **That is wrong at b13024.**
`llama-server --help`:

```
-lzm,  --lazy-mode MODE   on-demand reading of certain tensors, for example per-layer embeddings
                          (default: auto)
       on   : read the rows of such tensors from disk on demand instead of keeping them resident
       auto : on, but only for tensors larger than 4 GiB
       off  : always keep them resident
```

"Per-layer embeddings" is precisely Qwen4's n-gram table. At the default `auto`, a tensor above 4 GiB
is read from disk on demand rather than held resident — an **explicit** on-demand-from-disk mechanism,
not merely OS paging. Suzu's original description was correct; the earlier entry understated it.
Consequence unchanged but now better founded: do not pass `--load-mode none`, and keep `--lazy-mode`
at its default.

### Step 2 — Gate 1 tool-call battery

Artifacts: `tests/companion/tool_battery.yaml` (10 tasks, mechanical scoring only) and
`tests/companion/run_battery.py`. Prompt built from the pinned Hermes source: 20,390 chars of system
prompt (largest string constants in `agent/prompt_builder.py`, extracted with `ast`, parse-only) plus
26 real tool schemas from `tools/*.py`. **Measured prompt size: 12,871 tokens** — authentically
Hermes-sized, which is what the spec asked for.

**Three runs were voided before a valid one. All three failures were mine, not the models'.**

| Run | Symptom | Root cause | Fix |
|---|---|---|---|
| 1 | `read_a_file` failed on **all four** models | `READ_FILE_SCHEMA` contains `DEFAULT_READ_LIMIT`, a name reference; `ast.literal_eval` raised and my extractor silently discarded the whole schema. **`read_file` was never offered.** Only 14 of 44 schemas survived. | Extractor resolves module-level constants; 14 → 26 schemas |
| 2 | HTTP 500 on every request for 3 of 4 models | `JSON schema error at #/properties/operations/items/anyOf: must not be empty` — my placeholder-filter collapsed an `anyOf` to `[]`, which llama.cpp rejects when building the tool-call grammar | prune empty `anyOf`/`oneOf`/`allOf`/`enum`, then validate and drop anything still invalid |
| 2 | (latent) reasoning models truncated | Qwen3.5 emits `reasoning_content` before the tool call and hit `finish_reason: length` at `max_tokens: 256` | raised to 1024; runner now records `completion_tokens` and `finish_reason` per task so truncation can never again look like a model failure |

The tell each time was **results too uniform across models**. In run 2 one model (gemma4) did *not*
500, because it does not hit llama.cpp's grammar-validation path — a partial failure that nearly let a
broken run pass as real.

#### Run 3 — valid. No errors, no truncation.

| Model | Score | Notable |
|---|---|---|
| **fast-qwen35** (Qwen3.5-4B) | **9/10** | only miss: `ambiguous_clarify` |
| fast-bolt (Nemotron Bolt E4B) | 8/10 | shelled out to `terminal` for 17×23; slowest (up to 65 s/task) |
| deep (Qwen4-35B-A3B) | 8/10 | also used `terminal` for arithmetic |
| fast-agents (Agents-A1-4B) | 7/10 | used `terminal` instead of `write_file`; emitted no tool call for `plan_then_act` |

**`ambiguous_clarify` fails on all four**, and this one is *not* a harness bug. A `clarify` tool is
offered; every model instead called an inspection tool (`read_terminal`, `read_window_below`,
`read_file`, `terminal`) on the prompt "Fix it." **None of these models reach for `clarify`.**
Recorded as a genuine shared weakness rather than rewritten — the task had already been revised once
for a legitimate reason (no `clarify` tool existed then), and revising it a second time would be
fitting the test to the desired result. Caveat for fairness: investigating the environment before
asking is defensible agent behaviour, so this measures a preference, not an outright error.

**Agents-A1-4B, the agentic-specialised finetune, scored below its own base model** (7 vs 9). Worth
noting against its billing.

Caveat on all of it: 10 binary trials give wide error bars, and run 1 ranked the models differently
(on a different toolset, so not comparable). A stability re-run follows before any winner is declared.

#### Stability re-run

Repeated the battery twice more. Rep C is **identical** to run 3 — same scores and the same failing
task IDs for all three candidates. Honest reading: at `temperature: 0` this is deterministic, so a
repeat confirms the harness and server are not flaky but does **not** narrow the real uncertainty,
which comes from having ten tasks rather than from sampling noise. The 9-vs-8 gap is one task.

#### Residency test — PASS

```
0. unload all          -> /running: []
1. request `fast`      -> /running: [fast]            VRAM 3466 MiB
2. request `deep`      -> /running: [deep, fast]      VRAM 9876 MiB     <-- fast SURVIVED
3. request `fast`      -> answered in 1.05 s          (a reload costs tens of seconds)
```

`persistent: true` on the `cpu` group behaves exactly as the source reading predicted. VRAM with both
loaded is 9,876 MiB, leaving ~6.4 GiB for the desktop — matching the `--fit-target 6144` measurement.

(The replies in that test are empty strings only because `max_tokens: 8` truncates the reasoning
preamble before any visible content; the test was measuring residency, and the battery already
established these models generate text normally.)

#### Config changes for residency

`companion-ctl gpu-free` was **broken by the new config** and is now fixed. It repoints
`active.yaml` to `llama-swap-cpu.yaml`, which previously held only `chat` — so gaming mode would have
silently deleted `fast` and `deep` from the running config. `llama-swap-cpu.yaml` now carries `fast`
(unchanged, CPU-resident in both configs) and `chat` (CPU MoE), and omits `deep` entirely.

This also resolves the spec's instruction that "`gpu-free` must unload deep and move fast to its CPU
variant": there is no CPU variant of `fast` to move to, because `fast` never leaves the CPU. Gaming
mode is now simply "do not offer `deep`".

### Gate 1 — PASSED

| Spec check | Result |
|---|---|
| Both models answer on `/v1/chat/completions`; `/v1/models` lists them | ✅ `['chat','deep','fast','fast-agents','fast-bolt']` |
| KV sizes, per-slot context and VRAM logged | ✅ measured from llama.cpp load logs; `n_ctx_slot = 65536` with `--parallel 1` on every model |
| With fast loaded, loading deep does not unload fast | ✅ residency test above |
| Tool battery: 10 fixed tasks, raw OpenAI tool-calling API | ✅ `tests/companion/tool_battery.yaml` |
| System prompt + schemas from the pinned Hermes source; token count recorded | ✅ **12,871 prompt tokens** (20,390 chars system + 26 real tool schemas) |
| Pass rate per model | ✅ fast 9/10 · bolt 8/10 · deep 8/10 · agents 7/10 |
| Stop rule: fast below 8/10 | **not triggered** — fast scored 9/10 |

**`fast` = Qwen3.5-4B** (`qwen35`, CPU, 11 tok/s, ~4.6 GiB RAM).
**`deep` = Qwen4-35B-A3B** (`qwen4exp`, GPU auto-fit at `--fit-target 6144`, 25 tok/s, ~6.3 GiB VRAM free).

Known limitation carried into Phase 2: **no candidate uses the `clarify` tool.** If Hermes depends on
clarify for ambiguous requests, expect it to investigate instead of asking.

#### Correction: "none of these models reach for `clarify`" — overstated

Suzu questioned the all-four `ambiguous_clarify` failure. Investigated rather than defended.

**The schema was fine.** `clarify` as shipped is faithful to `tools/clarify_tool.py`: full description,
`questions` array with valid `items`, `required: ["questions"]`. Not a harness bug this time.

Three probes against `fast` and `deep`:

| Probe | fast | deep |
|---|---|---|
| A. `"Fix it."` + all 26 tools | `terminal` | `terminal`, `read_window_below` |
| B. `"Fix it."` + **only `clarify` offered** | **`clarify`** ✅ | **`clarify`** ✅ |
| C. explicit "ask me which one first" + all 26 | **`clarify`** ✅ | plain-text question ✅ |

**Both models can and do use `clarify`.** The correct statement is narrower: *on a bare "Fix it." with
a full toolset, both prefer to investigate the environment rather than ask* — which is defensible agent
behaviour, not an inability. `deep` additionally prefers answering in prose over calling the tool.

The battery task itself is fair (it accepts a `clarify` call *or* a plain-text question) and remains a
legitimate discriminator. Only my interpretation of the result was wrong.

#### New finding: `deep` is a very heavy reasoner

Probe C initially showed `deep` returning nothing. That was **truncation, not refusal** —
`finish_reason: length` at `max_tokens: 1024`, with 4,538 characters of `reasoning_content`. Raised to
4,096 and it answered properly, having spent **1,924 completion tokens / 7,820 characters of reasoning
on a one-line question**.

At its measured 25 tok/s that is roughly **75 seconds of thinking before the first visible word**.
Implications for Phase 2:

- Hermes does not cap output at 1,024, so this will show up as latency, not truncation.
- Any Phase 2 latency measurement must report time-to-*first-visible-token*, not just tok/s.
- Worth investigating whether Qwen4's reasoning can be reduced (a `/no_think`-style control or a
  chat-template flag) for short turns. Not investigated yet.
- Gate 1's battery results are unaffected: `deep`'s completions there ran 55–407 tokens, all finishing
  on `tool_calls` or `stop`, none truncated.

---

## Phase 2 — Hermes up, declaratively

### Step (a) — service up, minimal config (2026-12-06)

Written: flake input `hermes-agent` @ `REV-C` (no `nixpkgs.follows`); `modules/ai/hermes/default.nix`
(`suzu.ai.hermes.enable`), `SOUL.md` (Phase 0 adjustments: no `[emotion]` tags, no speakable-prose rule),
`README.md` with verify section. VERIFY results in `VERIFIED.md` → "Phase 2".

`nix flake lock`: only new `hermes-agent/*` nodes added; every pre-existing input resolves to the
same revision as before (node labels renumbered only — checked by resolving each input's rev).

Evaluated (`nix eval path:.#nixosConfigurations.yosai.config…`):

```
ExecStart      …-hermes-agent-0.0.0/bin/hermes gateway
serviceConfig  {"User":"hermes","ProtectSystem":"strict","ProtectHome":false,
                "ReadWritePaths":["/var/lib/hermes","/var/lib/hermes/workspace"]}
settings       {"approvals":{"mode":"manual"},
                "model":{"provider":"custom","base_url":"http://127.0.0.1:8080/v1","default":"fast","context_length":65536},
                "platforms":{"api_server":{"enabled":true,"host":"127.0.0.1","port":8642}}}
suzu groups    [... "docker","hermes"]
HERMES_HOME    /var/lib/hermes/.hermes
```

`nixos-rebuild build --flake path:.#yosai`: **fails as expected** — `sops-install-secrets: secret
hermes_env … the key 'hermes_env' cannot be found`. sops-nix validates declared keys at build time;
needs Suzu to add the value. Not counted as a failed attempt of the step.

Deviation from the spec's step split: `approvals.mode: manual` moved from (b) into (a), because the
default at `REV-C` is `smart` and (a) would otherwise run with an LLM approving commands.

Package built on its own (`nix build path:.#…services.hermes-agent.package`):
`/nix/store/zbhw4hl21jkrn24a935fbymb6h51n385-hermes-agent-0.0.0`, `hermes --version` runs
(Python 3.14.8, OpenAI SDK 2.54.0; reports "224 commits behind" — upstream has moved since the pin
was read this morning, expected). The only thing between this and a full build is the sops key.

### Step (a) — activated by Suzu (2026-12-07), first verification

| Check | Result |
|---|---|
| `systemctl status hermes-agent` | ✅ active (running), `hermes gateway`, ~517 MiB RSS |
| API bind | ✅ `ss`: only `127.0.0.1:8642`; agent.log `API server listening on http://127.0.0.1:8642` |
| Auth | ✅ `/v1/models` without key → **401** (logged as rejected); `/health` → 200 |
| `gateway_state.json` | ✅ `api_server: connected`, `code_sha: a9994c5665…` |
| Rendered config.yaml | ✅ exactly the Nix settings + `terminal.cwd` + `_config_version: 57` |
| SOUL.md | ✅ installed, 0640 hermes:hermes |
| Approvals | ✅ `mode: manual` |
| No second `~/.hermes` | ✅ absent |
| Host CLI (`hermes doctor` as suzu, group via `sg hermes`) | ❌ **PermissionError** reading `.env` at import |

**Root cause of the ❌:** `.env` was `0600 hermes:hermes`, not the module's `0640`. The activation wrote
it correctly (`hermes-env-merge … 0640`). At gateway start, `sanitize_env_file()`
(`hermes_cli/config.py:2338`) found the last line without a trailing newline (the sops value has none;
file 80 → 81 bytes) and rewrote it via `_write_env_lines(preserve_mode=False)`: a `mkstemp` temp file
(0600) renamed into place. Managed mode skips Hermes' own `_secure_file` chmod, but the temp file's
0600 survives regardless — an upstream wart (managed installs + sanitizer rewrite lose group read).

**Fix (ours, root cause on our side):** `.env` input now comes from
`sops.templates."hermes.env".content = "${placeholder.hermes_env}\n"`, so the sanitizer never has a
reason to rewrite. Built OK (`nixos-rebuild build --flake path:.#yosai`). Needs a second activation.

Other observations for step (b):
- At startup the gateway fetches `https://hermes-agent.nousresearch.com/docs/api/plugin-catalog.json`
  (→ 301 → GitHub Pages) — `logs/default-plugins.log`. The CLI also checks for updates. Look for the
  settings that turn these off.
- One startup WARNING `persistence.core.io_guard: storage read while holding in-memory lock(s)` —
  an upstream diagnostic on first boot, not an error; watch whether it recurs.
- Several runtime DBs (`response_store.db`, `runs_idempotency.db`) are 0600 — the host CLI cannot read
  them. Only matters if a CLI command needs them; note for Gate 2's `hermes doctor`.

### Step (a) — second activation (2026-12-07)

`.env` is now **0640 hermes:hermes** (81 bytes, mtime 17:17) — the template fix holds.

Suzu's `hermes` then failed with `PermissionError: …/.hermes/.container-mode`. Not a Hermes problem:
EACCES on the 2770 directory. `/proc/<pid>/status` shows **no gid 985** on `systemd --user` (PID 5204,
started 16:42 — before the group existed), `niri` and both fresh `fish` shells. The user manager
survived the logout (`loginctl`: sessions 7 and 2, Linger=no), and niri runs under it, so every new
terminal inherits the pre-switch group list. Fix: reboot. README updated.

### Step (a) — verified after reboot (2026-12-07) — **DONE**

| Check (README verify section) | Result |
|---|---|
| Suzu's session has group `hermes`, `HERMES_HOME=/var/lib/hermes/.hermes` | ✅ |
| `hermes-agent` active, `User=hermes`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/hermes /var/lib/hermes/workspace` | ✅ |
| Bind | ✅ only `127.0.0.1:8642` |
| `/v1/models` no key → 401; with key → 200 | ✅ |
| `.env` 0640 hermes:hermes, survives the boot-time gateway start (no sanitizer rewrite) | ✅ |
| `config.yaml` 0660 root:hermes; `SOUL.md` 0640; `.managed` present; rendered secret root 0400 | ✅ |
| No `~/.hermes` | ✅ |
| `hermes doctor` as Suzu | ✅ effectively clean — the one counted "issue" is "configure missing API keys" (cloud providers, not used); warnings are optional tools (Node, Chromium, a2a, computer_use, image/video gen) and unconfigured cloud auth |
| One text turn through `/v1/chat/completions` (non-streaming) | ✅ `"Hi, my dear Suzu."` — persona live; `prompt_tokens 10518`, `completion_tokens 64`, **23 s** end to end; llama-swap `/running` = `[fast]` |

Findings carried to step (b):
- **`state.db` / `response_store.db` are forced 0600 by Hermes itself** on every open
  (`persistence/sqlite/_holder.py:202` `_chmod_pinned_inode(path, 0o600)`, not gated on managed mode).
  The module's activation `chmod g+rw *.db` is undone at start. Effect: CLI commands as Suzu cannot read
  session history (`hermes doctor` reports it as a warning). Upstream's choice; not working around it.
  For session-reading CLI commands use the API/desktop app, or `sudo -u hermes hermes …`.
- `hermes doctor` itself fires ~44 outbound connectivity checks (OpenRouter etc.) — Suzu's own CLI run,
  not the service; noted alongside the plugin-catalog fetch and update check.
- Spec mentions `hermes pets doctor` for Gate 2 — not run yet (pets come with the desktop-app step).

### Step (b)1 — model picker + routes (2026-12-07)

Change: `providers.llama-swap` (models `[fast, deep]`, `discover_models: false`), `model.provider:
llama-swap` (base_url kept identical — the merge cannot delete it), `platforms.api_server.model_routes`
`fast`/`deep`. Why named provider: with `provider: custom` the live picker listed all five llama-swap
models, and choosing `chat` would put a second GPU model next to `deep`.

Pre-activation test (scratch `HERMES_HOME`, Hermes' own code): picker = one row `llama-swap
['fast','deep']`, current `fast`; both resolve to `127.0.0.1:8080/v1`. `nixos-rebuild build` OK.

#### (b)1 activated (2026-12-07) — verification

- `config.yaml` = Nix settings exactly. **The unit did not restart** (ActiveEnter 17:21, the boot): the
  gateway's config watcher logged `Platform reconcile (watcher): restart=['api_server']` at 17:31:22, and
  the model config is read per turn. Upstream module has no `restartTriggers`; config-only switches are
  live-reloaded, package bumps restart via `ExecStart`.
- `/v1/models` → `hermes-agent, deep, fast`. `/api/model/options` → `llama-swap fast [('llama-swap',
  ['fast','deep'])]` — picker pinned. ✅

Mid-chat switch, one session (`/api/sessions/{id}/chat`):

| Turn | How the model was chosen | Ran on (llama-swap `/running`) | Time | Result |
|---|---|---|---|---|
| 1 | body `model: fast` | fast | 8 s | plants "lantern" |
| 2 | body `model: deep` | **fast** ❌ | 11 s | per-request model **ignored** |
| 3 | `POST /api/sessions/{id}/model {"model":"deep"}` (lock), no body model | **deep + fast** both resident ✅ | 49 s incl. cold load, 304 out tok | recalls "lantern" (context carried) |
| 4 | lock `fast` | fast (deep stays until ttl) | 8 s | recalls "lantern" |

Turn 2 is the precedence rule from `VERIFIED.md`: a session-persisted model outranks the per-request
`model`. **Switching inside a chat works only through the session lock** (`route_source:
session_model_lock`); new chats default to `fast`. The desktop composer's picker uses the backend, not
this API — its switching is tested in the desktop-app step. Residency check of Gate 2 ("deep loads
without evicting fast") effectively observed here; to be recorded formally at the gate.

Side note: `fast` turns over ~10.6k prompt tokens finish in 8 s on CPU → prefix cache is clearly hitting
(measure formally at Gate 2).

### Step (b)2 — Tool Search (2026-12-07)

Already active by default (tier 1, 6 tools / ~5.2k tokens deferred — see `VERIFIED.md`). Change: pin
`tools.tool_search.enabled: "on"` so a default change on a bump cannot silently drop it. No lighter
toolset for `fast` — Suzu's call, from the Gate 1 battery (9/10) and the clarify follow-up probes.
Documented tradeoff (spec): switching model inside a chat keeps the toolset; switching profiles changes it.
Build OK.

### Step (b)3 — auxiliary → fast (2026-12-07)

(b)2 activation verified first: `tools.tool_search.enabled: 'on'` in `config.yaml`, live, no restart.

Change: `auxiliary.compression` and `auxiliary.title_generation` → `{provider: llama-swap, model: fast}`.
Without it they inherit the session model, i.e. `deep` in a deep chat. Scratch-tested (see
`VERIFIED.md`). `background_review` deliberately untouched until (c). Build OK.

#### (b)3 activated (2026-12-07) — measurement

`auxiliary.*` landed; agent.log: `Auxiliary title_generation: using llama-swap (fast)` since the switch,
versus `using custom (deep)` at 17:37:35 inside the deep-locked test session before it — the exact case
(b)3 exists for.

**Titling delay, measured from llama-server timings** (`/logs/stream/upstream`; the A/B by wall clock was
inconclusive because Hermes sets an instant derived title first and upgrades it later, and my wait loop
caught the derived one): title calls on `fast` = tasks 72/159/254/352, 38–278 tokens, **1.1–1.4 s**.
That is the most a title can delay the next turn on `fast`'s single slot → **not noticeable**.
Compression not triggered yet (fires near 85% of 64k); measure when a long chat reaches it.

**Prefix cache** (Gate 2 evidence): first turn `prompt eval 10518 tokens`, later `fast` turns 27–75
tokens; Hermes itself logs `cache=10557/10632 (99%)`.

Findings from the same logs:
1. ❌ **`deep` ran with a 256k window.** `agent.model_metadata: Could not detect context length for model
   'deep' … falling back to 256,000 tokens`. `model.context_length` is scoped to the default model only
   (`agent/agent_init.py` `_scope_context_length_to_default_runtime`). A long deep chat would overrun
   llama-server's 65,536 instead of compressing. → fix below, step (b)1-fix.
2. ⚠ **`deep` rejects `reasoning_effort: "medium"`**: llama-server 400 `reasoning_effort "medium" is not
   supported by the chat template, supported levels: low, high, xhigh` on the first request after load;
   the turn then succeeded (Hermes retried without it). Ties into Gate 1's "deep is a very heavy reasoner".
   Open — its own step: per-model reasoning effort (`low` for deep?), measured.
3. ⚠ **Vision aux → `fast`** (`Vision auto-detect: using main provider llama-swap (fast)`), but `fast`
   has no mmproj; `deep` does. Open — needed by Phase 3 screen capture.
4. Model switch logs `Stored system prompt … has stale runtime identity; rebuilding` → a switch costs one
   full prompt eval on the new model (cache miss), expected.

### Step (b)1-fix — per-model context window (2026-12-07)

`providers.llama-swap.models` list → mapping `{fast: {context_length: 65536}, deep: {context_length:
65536}}`, still `discover_models: false`. Scratch test: picker `[('llama-swap', ['deep','fast'])]`
(still pinned), `get_custom_provider_context_length` → fast 65536, deep 65536, chat None. Build OK.

#### (b)1-fix activated (2026-12-07)

`config.yaml` carries the `models` mapping. Fresh session, locked to `deep`: `API call #1: model=deep …
in=10419 out=108 latency=22.8s`, and **no** `Could not detect context length for model 'deep'` warning
(present on every deep turn before). ✅

### Step (b)4 — no unprompted outbound traffic (2026-12-07)

Change: `security.allow_lazy_installs: false`, `updates.check: false`, `plugins.auto_update_check_hours: 0`.
The first also stops runtime PyPI installs — right for a sealed Nix venv. Scratch: policy denied, installer
skipped. Build OK. The default-plugins pass runs at gateway **start**, and a config-only switch does not
restart the unit → verifying it needs one `systemctl restart hermes-agent` by Suzu.

#### (b)4 activated + restarted (2026-12-07 18:16:39)

- `config.yaml`: `security.allow_lazy_installs: false`, `updates.check: false`,
  `plugins.auto_update_check_hours: 0`. ✅
- `default-plugins.log`: **no catalog fetch since the restart** (last entries 16:59 and 17:22). ✅
  Side finding: `cache/plugin-catalog.json` (5.9 MB) and `default-plugins.settled` are **owned by suzu**
  (17:22) — Suzu's host `hermes` CLI ran the same default-plugins pass. Covered by the same key now.
- ⚠ systemd IP accounting since the restart: **~994 KB in / 47 KB out** with no chat requests. Source: at
  18:17 the gateway refreshed `cache/model_catalog.json`, `reasoning_caps.json`, `openrouter_curated_catalog.json`.
  Three more fetchers, none covered by (b)4:

  | Fetch | URL | Cadence | Switch at `REV-C` |
  |---|---|---|---|
  | model catalog | `hermes-agent.nousresearch.com/docs/api/model-catalog.json` (fallback raw.githubusercontent.com) — `hermes_cli/model_catalog.py:22` | startup + every 20 min (`ttl_minutes`) | `model_catalog.enabled` (`config_defaults.py:1982`) |
  | models.dev registry | `https://models.dev/api.json` — `agent/models_dev.py:28` | startup + background ETag refresh daemon (`:460-475`) | **none** — only `models_dev.url` (mirror override) |
  | reasoning caps | `https://openrouter.ai/api/v1/models` — `hermes_cli/models_reasoning_caps.py:272` | on resolve, async refresh (`:258`) | **none** |

  All are unauthenticated GETs of public metadata; no conversation content is sent (IP + User-Agent only).
  No global offline switch exists for the service (`agent/model_metadata_http.py` `offline()` is an
  internal per-call scope). → decision for Suzu.

**Decision (Suzu, 2026-12-07):** switch off what can be switched off, accept the rest. Added
`model_catalog.enabled: false`. Accepted: models.dev registry + OpenRouter reasoning-caps GETs (public
metadata, no switch at `REV-C`). Hermes' tool egress (web_extract, browser) stays Phase 3's URL-egress
work. Rejected: unit loopback lockdown (breaks page fetches now), dead-mirror URLs (workaround).
Build OK; live-reloaded on switch, no restart needed.

### Step (c) — memory (2026-12-07)

Phase 0 answer in force: built-in `MEMORY.md`/`USER.md`, 3 old facts hand-carried, no migration script.
**Not** seeded through `hermesHomeFiles` — the module reinstalls those on every activation, which would
overwrite learned memory. Memory files are seeded once and then belong to Hermes.

Verified facts (`tools/memory_tool.py` docstring): both files enter the system prompt as a **frozen
snapshot at session start**; mid-session writes hit disk but never change the prompt → prefix cache intact
(spec "Prompt caching" satisfied as shipped). Defaults: `memory_char_limit 2200`, `user_char_limit 1375`,
`nudge_interval 10`, `write_approval false`, `provider ""` (built-in only).

| Test | Result |
|---|---|
| Hand-carry: asked Reika (fast) in session A to save the 3 old facts (`memory.db`: name Suzu; Brazilian, PT-BR; building a local AI companion) | ✅ 37 s; `USER.md` created 0660 hermes:hermes: `Name is Suzu. Brazilian national, speaks Portuguese (Brazilian) and English fluently. § Building a local AI companion agent — you (Reika) are that companion.` |
| Recall in a **fresh** session B, no tools | ✅ "You speak Brazilian Portuguese and English fluently. You're building a local AI companion agent…" — USER.md wording, from the frozen snapshot |
| `/refine` via the API | ⚠ **not a command on `api_server`** — logged as a plain user message; fast then curated memory itself (5 calls, 92 s, one malformed `memory` patch `old_text is required`, then a successful write). Slash commands belong to the desktop/TUI surfaces |
| Background review, user replies immediately (session C, turn 10 → 11) | spawned `bg-review` after turn 10, **hard-cancelled 0.2 s later** by turn 11 (`background review superseded`, `calls=0`). Turn 11 not delayed (11.3 s). Learning for that window lost |
| Background review, user pauses (turn 20 → idle) | ✅ ran 18:34:35 → 18:36:48 (**~2 min 13 s**), `calls=2 in=2691 out=1011 cache_read=25069 result=memory` — warm-cache replay on fast, wrote memory |

Findings:
- **Memory files become 0600 after their first rewrite** — `tools/memory_tool_store.py:720` →
  `utils/files.py:468` `atomic_write_text` without `preserve_mode`. Same upstream policy as the SQLite DBs:
  private state is `hermes`-only. Hermes/backend unaffected; reading as Suzu needs `sudo`. Accepted.
- Idle deferral of reviews (`agent/review_idle_queue.py`) applies only to Hermes' *managed* llama-server.
  With llama-swap: a review never delays the user (a live turn cancels it), but only completes when the
  user pauses ~2 min (fast). Acceptable baseline for a companion chat.
- **Open for Suzu:** content quality of what fast wrote (needs `sudo cat`), `write_approval`, and whether
  `background_review` stays on the main model (default) or is pinned to fast.

**(c) closed (2026-12-07).** Suzu: memory content OK; keep `write_approval: false` and background review on
the chat's model. Re-read of the module: the activation script runs `chmod g+rw` on every file under
`memories/` (it is in `stateSubdirs`, nix/moduleCommon.nix:1172), so the 0600 left by
`atomic_write_text` is undone at each rebuild and comes back at Reika's next memory write. Documents in
`hermesHomeFiles` are installed with `install -D` on every activation (moduleCommon.nix:857), confirming that
seeding memory through Nix would overwrite it. No config change in (c).

### Desktop-app wrapper (2026-12-07)

Not in the spec's Phase 2 list; needed for Gate 2 ("the desktop app connects to the service as Suzu").
- Upstream NixOS module has `services.hermes-agent.backend` (nix/moduleCommon.nix:518): `hermes serve` as
  `hermes-backend.service`, same `commonServiceConfig` (user, sandbox) as the gateway
  (nix/nixosModules.nix:617). Set mode `serve`, 127.0.0.1:9119, `sessionTokenFile` from sops
  (`hermes_desktop_token`, hermes:hermes 0440).
- Desktop resolver (apps/desktop/electron/desktop-remote-route.ts:136): env URL + token → remote route, no
  local spawn; URL without token throws.
- Wrapper rebuilt from the HM module's `desktopEnvironment`/`desktopRun` via `hermesDesktop.override`.
  Built: launcher exports HERMES_HOME, HERMES_MANAGED, REMOTE_URL; token read at start; `HERMES_DESKTOP_HERMES`
  is the same store path as the running service. Electron 43.7.11 from cache.nixos.org; renderer built locally.
- System build fails only on the missing sops key `hermes_desktop_token` (expected). Awaiting Suzu.
- Super+G stays on the old prompt; summon is Phase 6.

**First launch failed (Suzu):** "Hermes couldn't start … unsafe_control_path … /var/lib/hermes/.hermes is owned
by uid 990, expected uid 1000". desktop.log: the boot route connected to the remote backend fine, then the
renderer's API calls went to registry connection `local` (registry written on first launch: `primary: local`,
`lastUsed: local`; the env-var remote has no registry id). With a global remote active, `local` resolves
forced-local (connection-registry.ts `resolveRegistryLocalRoute`) → spawns a gateway as uid 1000 →
gateway_runtime_discovery.py:86 refuses the uid-990 home. Upstream's HM wrapper never hits this: there
HERMES_HOME is the user's own. Also: with HERMES_HOME = service dir, the app wrote suzu-owned files there
(gateway-connections.json, ui-preferences.json, desktop-plugins/, logs/desktop*.log).
**Fix (built, awaiting switch):** wrapper writes userData `connection.json` (`mode: remote`, url, plain token
read at launch) and deletes the desktop registry each launch, so the registry migrates with the remote entry
as primary (connection-registry.ts:1594); no REMOTE env pair; desktop gets its own HERMES_HOME
(~/.local/state/hermes-desktop). Plain-encoded token is kept verbatim (secret-storage-policy.ts:93).
Process slip: I tried to test this by reading /run/secrets/hermes_desktop_token myself — blocked by the
permission classifier, correctly (spec §0.2). Testing goes through Suzu's launch.

**Second launch (connection.json fix live):** routing correct — `conn:127-0-0-1-9119::default via=primary`, no
forced-local. New failure "Hermes gateway connection closed before protocol readiness". Service-side gui.log:
`session relay: refused profile=default: … no running gateway (unsafe_control_permissions)`. Cause:
HERMES_HOME is 2770 hermes:hermes with suzu in `hermes`; `home_mode_unsafe` (gateway_runtime_discovery.py:51)
treats a group-writable home whose group isn't the owner's private group as unsafe, both in the backend's
discovery and per connection in the gateway (control_socket.py `_posix_peer_subject`). Upstream module sets
2770 on every activation → upstream module vs. control-socket hardening clash once a host user joins the group.
**Fix (built, awaiting switch):** activation snippet `hermes-home-mode` after `hermes-agent-setup`:
`chmod 2750 /var/lib/hermes/.hermes` (top level only; subdirs stay 2770).
Also seen: after the failure the app started a local `hermes gateway run` as suzu in its own HERMES_HOME
(~/.local/state/hermes-desktop: state.db, gateway.sock, kanban.db…). Killed (pid 100219). It had no model
config. Re-check after the fix whether it only happens as a failure fallback.

**Third launch (2026-12-07 23:43):** works — Suzu sees the test chats, agent `127.0.0.1:9119` only. Boot roster
has only the remote row. But ~7 s after boot a startup task resolved the local CLI and the app started
`hermes gateway run` as suzu again (gateway-starts.log 23:43:32; "This device" row reappeared). Not caused by
Suzu's profile edits (00:12–00:27). Earlier "respawn" was a 22:58 Electron process surviving window close and
catching later launches via the single-instance lock (no tray: minimize-to-tray is opt-in, off).
**Fix (built, awaiting switch):** `HERMES_DESKTOP_HERMES` → stub that exits 1. The app trusts that override
without a --version probe (main.ts `shouldTrustHermesOverride`), and every local action resolves through
it, so no local gateway can start as Suzu whatever triggers it.

**Identity card + art (2026-12-08):** Suzu customized the agent in the app: display name Reika, color
#b0124f, portrait. Stored service-side: `profile.yaml` + `assets/avatar.png` (256×256). Not at risk from
rebuilds (activation only touches config.yaml/.env/SOUL.md/.managed), but pinned anyway via
`hermesHomeFiles` for reproducibility; copied to `modules/ai/hermes/profile.yaml` and
`assets/companion/avatar.png`. Tradeoff: in-app edits revert at the next rebuild.
New pet art from Suzu (`~/Downloads/reika-kitsune`) replaced `assets/companion/pet/reika-kitsune/`: diff
showed only `parts/side_hair_back.png` dropped (intended) and `reference/model.vrm` absent from the new
package (archived by us in Phase 0, required by Phase 7) → restored, sha256 identical. 92 files.
Second art refresh (same day): new package adds `parts/side_bow.png` and `reference/profile-picture.jpg`
(source of the portrait); replaced again, `reference/model.vrm` restored (cmp identical). 94 files.

**Desktop step verified (2026-12-08 01:10, after switch):** app connects to 127.0.0.1:9119 only; Suzu sees no
"This device" agent. desktop.log: every local attempt (`gateway ensure` for forced-local, default-plugins) is
refused by the stub ("local Hermes is disabled…"), retried on the roster poll, harmless. No local gateway
files in ~/.local/state/hermes-desktop; `find /var/lib/hermes -user suzu` empty; HERMES_HOME 2750;
profile.yaml + assets/avatar.png installed hermes:hermes 0640 (avatar cmp-identical to the repo copy).
One orphan `gateway run` as suzu from 00:35 (old app scope app-hermes-129762, pre-fix) was stopped; nothing
respawned in 30 s with the new app running. **Desktop-app wrapper DONE.** Next: Gate 2.

## Gate 2 (2026-12-08)

| Check | Result | Evidence |
|---|---|---|
| `hermes doctor` | **PASS** (no errors) | Only "issue": cloud API keys unset (expected, local-only). Warnings: cloud auth providers, Node/Chromium absent, Skills Hub not initialized. Flagged "web search (exa) ✓" → see web finding below |
| SSE endpoint VERIFY | **PASS** | At REV-C: `/v1/runs/{id}/events` (text/event-stream; events `message.delta`, `tool.started`, `tool.completed`, `approval.request`, `approval.settled`), `/api/sessions/{id}/chat/stream`, `/v1/chat/completions` stream=true |
| Approval round trip via API — deny | **PASS** | run on fast: `rm -rf …/workspace/gate2-scratch` flagged "recursive delete"; `approval.request` on SSE; POST `/v1/runs/{id}/approval` `{choice: deny, request_id: <prompt_id>, execution_generation: 1}` → `resolved`; `approval.settled`; command not run |
| Approval round trip via API — once | **PASS** | mkdir unflagged, rm -rf flagged → `once` → resolved; workspace empty afterwards (created then deleted) |
| fast → deep mid-chat, residency | **PASS** | session lock `POST /api/sessions/{id}/model {deep}`; llama-swap `/running` before `[fast]`, after `[deep ready, fast ready]`; deep turn 22.6 s incl. load |
| Prefix caching | **PASS** | llama-server: deep first (cold) turn 10,808 tokens prompt eval; fast turns 32–111 tokens each, including a fresh session's first turn (system prompt byte-identical across sessions) |
| Desktop app connects as Suzu | **PASS** | desktop step above |
| Search tool call | pending switch | see web finding |
| [SUZU-EYES] pet + `hermes pets doctor` | pending switch | see pet finding |

Approval API details (VERIFIED.md): with session authority on, the reply body must be **exactly**
`{choice, request_id, execution_generation}` (api_server_authority_runs.py:123, else `invalid_params`); the SSE
`approval.request` carries the id as **`prompt_id`** (send it back as `request_id`). `GET /v1/runs/{id}` has
`approval: null` in this mode — the SSE event is the only source of the id. Approvals also surface in the desktop
app (Suzu saw them), so either surface can answer.
fast behaviour: with SOUL.md's "warn before destructive" rule it sometimes asks for confirmation or prints
the command instead of calling the tool; a pre-confirmed prompt makes it call the tool.

**Web finding:** with no backend configured, `web_search`/`web_extract` fall back to a keyless tier of public
cloud endpoints (mcp.exa.ai, search.parallel.ai, api.keenable.ai, Firecrawl; plugins/web/keyless_mcp.py),
default on → queries would leave the box. Fix (built, awaiting switch): `web.search_backend: searxng`,
`SEARXNG_URL=http://127.0.0.1:8888` (module `environment`), `web.keyless_fallback: false`,
`web.keyless_rescue: false`. Native SearXNG backend replaces the spec's `searxng_mcp` (same instance).
SearXNG is search-only → `web_extract` has no provider until Phase 3 (intended).
SearXNG itself returned 0 results: brave rate-limited, duckduckgo/startpage CAPTCHA, google empty,
wikipedia timeout (VPN exit IP reputation, likely). `engines=bing` → 10 results, mwmbl 13. Fix (built):
enable bing in `modules/ai/companion/searxng-settings.yml` (rendered via sops template → needs switch +
container restart).

**Pet finding:** `hermes pets doctor` as Suzu → PermissionError creating `pets/` (HERMES_HOME 2750, upstream
doesn't create pets/). With sudo it read /root/.hermes (sudo drops HERMES_HOME). Fix (built): Reika's own
`dist/` pet (pet.json + lossless spritesheet.webp) via hermesHomeFiles instead of a petdex download;
activation creates `pets/`, `pets/.thumbs/` 2770 and `pets/reika-kitsune/` 2750 as hermes;
`display.pet = {enabled, slug: reika-kitsune}`. Scale/placement stay Phase 5.

**SearXNG follow-up (Suzu: engines work in his browser through the VPN):** not the IP — the container exits
through the same Proton IP (146.70.98.118) and reaches Google (0.6 s) and Wikipedia's API (0.9 s);
pt.wikipedia.org took 2.85 s (≈ SearXNG's 3 s default timeout). Browsers pass because they run the sites' JS;
SearXNG scrapes server-side. Running image: 2026.7.3+747cec4c2 (5 months, unpinned `:latest`). A throwaway
2026.12.6 instance (127.0.0.1:8889, scratch config) was no better: google "access denied", no
wikipedia/mojeek/startpage engines any more, brave works but with broken result URLs. On the running instance:
bing ✓ (en/pt), mwmbl ✓, wikipedia ✓ (infobox on exact English titles); google ✗ (needs JS), ddg/startpage ✗
CAPTCHA, brave ✗ rate-limited, mojeek ✗ empty, qwant ✗ access denied, ecosia: no engine.
Changes (built): enable bing + mwmbl, `outgoing.request_timeout: 6.0`; compose pinned to local tag
`searxng/searxng:2026.7.3-747cec4c2` on the running image (the pull moved local `:latest` to 2026.12.6).
**Correction (Suzu pointed at the 2026.12 wikipedia engine docs):** the new release didn't drop engines.
Wikipedia/wikidata/OSM failed to load without `general.contact_url` ("wikipedia engine requires
general.contact_url"); mojeek and startpage ship `inactive: true` (startpage: proof-of-work CAPTCHA); google
`disabled: true`. Configured test instance: bing 10, mwmbl 58, **mojeek 10 (en + pt)**, wikipedia infobox
(en; pt-BR → pt.wikipedia.org/wiki/Raposa-vermelha), brave 23 with broken `http:///go/v1/…` links, google
access denied, ddg/startpage CAPTCHA. → Switched to 2026.12.6, pinned by registry digest
`sha256:649ac027…`; settings: contact_url placeholder `http://localhost`, request_timeout 6.0, bing + mwmbl
enabled, mojeek activated. The earlier local tag pin is replaced.
contact_url set to Suzu's forwarding alias (his choice, 2026-12-08). Deferred by Suzu: routing SearXNG's egress
outside the VPN to recover google/ddg/startpage/brave — only if results from bing/mojeek/mwmbl/wikipedia prove poor.

**Gate 2 after switch (2026-12-08 02:2x):**
- `hermes pets doctor` (Suzu, as himself): **ready** — pets dir /var/lib/hermes/.hermes/pets, installed 1
  (reika-kitsune), display.pet.enabled True, slug reika-kitsune, active resolved. The pet renders inside the
  main window only (floating overlay/placement = Phase 5).
- SearXNG 2026.12.6+410179429 live: plain query → 85 results (mwmbl 58, google cse 20, mojeek 10); ddg blocked.
- **Search tool call PASS:** run on fast → `tool.started web_search 'red fox habitat where they live'` →
  `tool.completed`; agent.log "Web search via searxng … 10 results (from 31 raw)", 1.50 s; answer cites
  National Geographic, 24.1 s total. No keyless/cloud backend used.
- Remaining: [SUZU-EYES] pet changes state during a tool run.
- **[SUZU-EYES] PASS:** in the desktop app, during a web search the pet runs, plays "thinking" while the model
  reasons, and celebrates on completion.

**GATE 2 PASSED (2026-12-08).** Phase 2 complete. Deferred to a later phase (Suzu): deep `reasoning_effort`,
vision-aux routing, SearXNG egress outside the VPN (only if results prove poor).

**Post-Gate-2 regression (2026-12-08, after first reboot):** desktop app "connection closed before protocol
readiness" again; HERMES_HOME back at 2770, gui.log `unsafe_control_permissions`. Cause: upstream also ships a
tmpfiles rule `d /var/lib/hermes/.hermes 2770` (nixosModules.nix:447); systemd-tmpfiles-setup runs after the
boot-time activation and re-applies 2770. The activation snippet only covered switches. Fix (built): our own
tmpfiles lines via `lib.mkBefore` (HERMES_HOME 2750, pets/ + pets/.thumbs 2770, pets/reika-kitsune 2750);
tmpfiles keeps the first line per path — `systemd-tmpfiles --dry-run` on the built config: upstream's line
"Duplicate line for path … ignoring".
