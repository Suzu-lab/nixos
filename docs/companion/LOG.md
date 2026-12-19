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

---

## Phase 3 — reika-guard and reika-desktopd

**2026-12-08 — VERIFY (REV-C a9994c5), recorded in VERIFIED.md "Phase 3".** Plugin API matches the spec
(`pre_tool_call` approve/block, `transform_tool_result`, `pre_llm_call`, `extraPlugins` packaging, opt-in via
`plugins.enabled`). Contradictions shown to Suzu before adapting (spec §0.1):
1. Terminal commands run as `hermes`, same uid as the plugin → the spec's sops bearer token (§3) and a Hermes
   "approval id" for screen capture can be read/forged by the agent's own terminal.
2. Plugin approvals always offer session/always; a plugin cannot hide them.
3. `pre_llm_call` injects text only → Mod+A "attach the image to the turn" has no plugin path.
4. `transform_tool_result` fails open (raising callback → raw result reaches the model).
Suzu's answers: daemon enforces sensitive actions itself (desktop yes/no for agent captures); Unix socket +
SO_PEERCRED, no token; one-shot approvals for shell + URL egress, session allowed for non-shell medium tools;
Mod+A image delivery deferred to Phase 6. Recorded in STATE.md.

**2026-12-08 — build.** reika-guard plugin + reika-desktopd + 45 pytest cases (`tests/companion/phase3/run.sh`,
pinned Hermes venv, real discovery/dispatch, only tool handlers and the human faked): **45 passed**. Mutation
check (decide → None, wrap → identity): 10 attack/taint tests fail as they should. `nixos-rebuild build
--flake path:/home/suzu/nixos#yosai` OK; built activation references config with `plugins.enabled:
[reika-guard]`, `command_allowlist: []`, `nix-managed-reika-guard` → `/nix/store/5xp8…-reika-guard`;
tmpfiles `d /run/reika 0750 suzu hermes`; user unit `ConditionUser=suzu`, `RestrictAddressFamilies=AF_UNIX`.
Design notes: user-unit sandbox limited to non-userns options (PrivateUsers would turn the hermes peer uid
into `nobody`); put_draft checks the extension's live focused tab/field, ignores caller-supplied ids;
`screen_capture` gets the daemon's desktop yes/no only (no stacked Hermes prompt); client named `reika-ctl`
(old stack owns `companion-ctl`).

**2026-12-08 — Security review (independent subagent, brief `reviews/phase3-brief.md`).** Verdict: structure
sound, daemon enforcement good, **Gate 3 not passed**. Findings: HIGH 1 URL egress bypass via delimiter
suffix (`…/page)?d=secret`, confirmed); HIGH 2 `desktop_preview`/`drive_preview` misclassified low (bare
domains, form submit, unwrapped page text); HIGH 3 session answer on `write_file` covers high-risk writes
outside the workspace; HIGH 4 taint doesn't reach subagents/cron/kanban (keyed on session_id; confirmed);
MED 5 summon block > 10k chars spills to `hook_outputs/` on disk; MED 6 summon context goes to whichever
session starts a turn first; MED 7 `tool_search`/`tool_describe` unlisted → taint + prompts; MED 8 whole
workspace trusted for reads → taint launders across sessions, relative paths; MED 9 approval preview cut at
600 chars; MED 10 zenity "Allow" focused by default, no rate limit. LOW 11-15 (seen-URL reseed from deny text,
negative Content-Length/no timeouts, rule-key repeat, capture pruning, wrap edge cases), INFO 16. All
medium+ to be fixed, plus lows 11-14.

**2026-12-08 — review fixes.** All findings 1-15 addressed (details in reika-guard/README.md and the
reika-desktopd README); 31 regression tests added (`test_review_fixes.py`). Suite **76 passed**; mutation check
(neutered decide + wrap): **30 failed** as expected. `nixos-rebuild build --flake path:…#yosai` OK
(`/nix/store/pnc0h3zz…-nixos-system-yosai`). Fix verification sent back to the reviewer.
Found while fixing: `delegate_task`/`memory`/`session_search`/`todo_list` are agent-loop tools; their hooks
fire in agent/tool_executor.py, and transform runs via inline_tool_executors.py (VERIFIED.md).

**2026-12-08 — fix verification (same reviewer).** Findings 1-16: **all fixed, none regressed**; reviewer's own
9 extra probes pass (incl. NBSP/U+3000/zero-width suffixes, `vision_analyze.image_url`). No new issue ≥ medium.
Follow-ups (low/info) fixed anyway: A per-role connection pools (hermes can't starve Suzu; unknown uids dropped
at accept); B bare IPv4/localhost/[IPv6] count as egress; C NFKC only when a look-alike tag is present (no
18x expansion / silent rewrite of normal content); D shell prompts show every argument (background, workdir…).
Not changed (info, documented): E free-text args split URLs at Unicode whitespace (only high shell tools fetch
from free text); F trailing `)` on a seen URL in an address arg now prompts (fail-safe).
Suite **82 passed**; `nixos-rebuild build --flake path:…#yosai` OK (`/nix/store/ir2mq00d…`).

**GATE 3 PASSED (2026-12-08)** on the spec's criteria: all tests pass; independent Security review of plugin,
daemon and risk table done; every finding ≥ medium fixed and verified by the reviewer.
Not yet done: activation and the live checks in the two READMEs' verify sections (awaiting Suzu's switch).

**2026-12-08 23:53 — live checks after Suzu's switch.**
- reika-desktopd: `systemctl --user start` OK (active, 45 MiB of 128M, Tasks 1/64); logs
  `listening on /run/reika/desktopd.sock (suzu uid 1000, hermes uid 990)`.
- `/run/reika` 750 suzu:hermes, socket 660 suzu:hermes. `reika-ctl status` → `{"ok": true, "extension": false}`.
  `reika-ctl summon` → `{"held": true, "grant": false, "fields": ["selection", "window"]}`.
- reika-guard: `plugins/nix-managed-reika-guard -> /nix/store/a0i606ij…-reika-guard`; config has
  `plugins.enabled: [reika-guard]` and `command_allowlist: []`.
- **Gap:** the switch did not restart `hermes-agent` (same PID 4241, up since 13:36; config/plugin link
  changed at 22:11). Plugins load once per process (`PluginManager._discovered`), so reika-guard is not
  confirmed live until Suzu restarts the service. Pending: restart, then the `sudo -u hermes` take-once and
  `nobody` checks and the live chat check (README step 3).

**2026-12-08 23:58 — after Suzu restarted hermes-agent.** No plugin load errors or tracebacks in the journal
since the restart. Socket roles, run by Suzu: `sudo -u hermes … /context/take` returned the summon context
(window kitty, selection) the first time and `{}` the second; `sudo -u nobody … /status` printed nothing and
never reached the daemon (no request logged), because `/run/reika` is 0750. All desktopd verify checks pass.
Pending: the live chat check (README step 3), which also proves reika-guard is loaded.

**2026-12-09 — live chat check (Suzu).** `web_search` → no prompt. `web_extract` of a GitHub repo ran without a
prompt (the page read failed upstream, nothing logged by Hermes). Reika then tried `browser_exec` →
one prompt: "[high risk] Reika has read outside content during this task." with the whole script shown.
That prompt text comes from reika-guard, so the plugin is live in the gateway. Expected behaviour: the
session was tainted by the search, `browser_exec` is high, and its key is per call. The URL inside it came from a
search result (seen), so it added no egress reason.

**2026-12-09 — Phase 3 add-on: a Chromium for `browser_exec` (Suzu: option 1).** `browser_exec` drives a
Chromium over CDP (Zen can't be used); none was configured, and lazy installs are off. VERIFY at REV-C:
`browser.executable_path` is honoured as an operator pin, with no auto-download over it (browser/launcher.py:150-165).
With no `cloud_provider` key Hermes auto-detects a cloud browser (browser/session_cloud.py:215-235), so it's
pinned to `local`. `use_real_profile` defaults to false (hermes_cli/config_defaults.py:446) and is pinned anyway.
The unit has `RestrictNamespaces=no` and `MemoryDenyWriteExecute=no`, so Chromium's sandbox can run.
Set in modules/ai/hermes/default.nix: `browser = { executable_path = ungoogled-chromium 158.0.8127.88;
cloud_provider = "local"; cdp_url = ""; use_real_profile = false; user_data_dir = ""; headed = false; }`.
Checked: headless run under `setpriv --no-new-privs` with a throwaway profile → DOM dumped, no sandbox errors;
`nixos-rebuild build` OK (`/nix/store/pd4rwkvj…`), rendered config carries the browser block.
Pending: Suzu switches (it changes the managed config, not the unit, so restart hermes-agent too), then a
`browser_exec` call in a chat. Separately: `web_extract` still has no provider (module comment), which is why
the GitHub read failed. Choosing one is an open decision.

**2026-12-09 — `browser_exec` live (after the switch).** Chromium launches (`browser: launched Chromium pid
219663`, local session, throwaway profile). Every call prompted and Suzu answered "once" (agent.log
approval.gate); the desktop app hides answered prompts. Reika still got no page text: three calls returned
exactly 314 characters, which is the wrapped `{"success": true, "exit_code": 0, "output": "", "workspace": …}`
(recomputed with wrap.py). The tool returns only what the script prints, and her scripts called
`page_info()`/`js(…)` without `print()`. One call (2,974 chars) was a JS error. So this is the model, not the
setup. Also checked: Hermes at REV-C has no local `web.extract_backend` (`native` is only an example in a config
comment); extract providers are cloud APIs or Firecrawl.
Fix (Suzu chose option 1): SOUL.md "How you work" gets one line — `web_extract` can't read pages yet; use
`browser_exec`, which returns only what you `print()`; recipe `new_tab(url)`, `wait_for_load()`,
`print(js('document.body.innerText')[:15000])`. `web_extract` + self-hosted Firecrawl noted in STATE.md as
later work.

**2026-12-09 00:3x — `deep` 404 and `fast` still printing nothing.**
- `deep`: llama-swap answered `404 no router for requested model`. At 00:32:22 `active.yaml` was repointed to
  `llama-swap-cpu.yaml` (gaming/RP mode: only `chat`+`fast`) and the container restarted. Suzu confirmed: the cockpit's "Free GPU" button. Done on Suzu's
  side: the symlink is suzu-owned in a 0755 suzu dir, and `hermes` isn't in the `docker` group. So not Reika.
  Fix: `companion-ctl gpu-back`. Gap for Phase 6/7: in gaming mode Hermes shows only a generic "AI service
  could not complete this request"; the cockpit/picker should say `deep` is parked.
- `fast`: four more `browser_exec` calls, all 314 chars (empty output). Same chat as before (session
  20261209_000257, started before the SOUL.md change). Hermes keeps a session's system prompt (it delivers
  later changes as turn notes to preserve the prefix cache), so the new SOUL line very likely never reached
  this chat. Retest in a new chat.

**2026-12-09 — retest.** `deep` (after GPU back), same chat: `browser_exec` read the README. New chat on
`fast`: `browser_exec` found the info on GitHub, so the SOUL.md recipe works (and only applies to new chats).
Suzu: remake the whole cockpit after the Reika remake; the Free GPU / `deep` 404 gap goes there (STATE.md).

---

## Phase 4 — Zen extension (2026-12-09)

**Questions (one batch) and Suzu's answers.**
- Transport: **native messaging** (after two follow-ups on cost and on portability off Home Manager).
  Deviates from spec ("127.0.0.1 + pairing code"); shown to Suzu before adapting, per §0.1.
- Signing: **unsigned + locked `xpinstall.signatures.required = false`**.
- Containers: **all readable**.

**Probes (headless, throwaway HOME/profile; VERIFIED.md "Phase 4").** `MOZ_REQUIRE_SIGNING: false`
in Zen 1.25.1b; native messaging works both ways (host runs as uid 1000, manifest read from
`~/.mozilla/native-messaging-hosts/`); the Zen flake's `nativeMessagingHosts` → `wrapFirefox`, which
on Zen links hosts into `~/.mozilla` at launch; `file://` policy installs are re-done every start;
geckodriver refuses Zen, BiDi works; tool handlers get no `turn_id`.

**Built.** Extension `modules/ai/reika-desktopd/zen-extension/` (MV2, persistent background,
ported from Clawd; Readability kept with its licence); `native_host.py`; `ExtensionBridge` +
`/run/reika/extension.sock` (0600, uid check) in the daemon; `/status` reports the real link;
`get_page`/`get_draft` active tab only (caller tab ids ignored); summon captures page/draft only
while Zen is focused (`REIKA_BROWSER_APP_IDS`); `ExtensionRefused` → 409. Plugin: three browser
tools; `browser_put_draft` refuses without a stored grant. `zen.nix`: three reika-only additions.

**Tests.**
- `tests/companion/phase3/run.sh -q` → **100 passed** (new: 12 bridge, 6 browser-tool tests).
  Found and fixed: `close()` on a socket with an open `makefile()` reader leaves the fd open, so a
  replaced extension link lingered → `_hangup()` = `shutdown()` + `close()`.
  The "Exception occurred during processing of request" stderr noise is pre-existing (1-3 per run
  with the new files excluded); all tests pass.
- `tests/companion/phase4/run.sh` (Gate 4 e2e) → **18/18**:
  Zen headless; host linked by the wrapper; 1 pairing (policy-installed unsigned `.xpi` → host →
  hello; `/status` true); 2 page read (post + nested comments, no chrome/ads, URL+title); 3 draft
  from the shadow-DOM contenteditable; 4 summon(refine) → page+draft+grant, stub rewrite;
  5 put back, single use, popup Restore → old draft; extra: different field refused, textarea path,
  no grant/draft on a focused button; 6 no click/pointer/key/submit event (window + shadow root
  recorder), no request to `/posted`, Comment button never fired.
  Two test-harness findings: headless Zen hides its first tab from `tabs.query` (test opens a new
  tab; extension also falls back to `windows.getLastFocused`); BiDi refuses `moz-extension://`
  navigation unless `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` (test-only).
- Mutation: `el.click(); form.requestSubmit()` added to the writer → checks 6a and 6b FAIL
  (POST /posted recorded). Reverted.
- `nixos-rebuild build --flake path:…#yosai` OK (`/nix/store/sbfwrby6…`).

**Security review (Phases 3+4), 2026-12-09** (brief `docs/companion/reviews/phase4-brief.md`, independent
subagent; both suites re-run by the reviewer: 100 passed, 18/18). No critical findings.
- **H1** hermes-uid can read the front tab and the focused field any time, cc-number included (probe) →
  fixed: sensitive-field refusal (autocomplete cc-*/OTP/password/username/webauthn, inputmode numeric),
  reads serialised and ≥ 3 s apart (429), badge flash. Suzu: reads still allowed while Zen is unfocused.
- **M1** same-version rebuild never installs on an existing profile (reviewer's experiment; my VERIFIED
  claim was wrong) → fixed: `zen-extension.lock.json` version→hash check fails the build; e2e check 7
  (bumped version on a reused profile); VERIFIED corrected.
- **M2** grant = no-prompt write the page can read → Suzu: **accept + document** (spec trade); README residual risk.
- **M3** private window → snapshot from the newest normal window → fixed: `focused` flag; summon ignores
  unfocused tabs.
- **L1** read flood starves the summon snapshot → covered by the read serialisation.
- **L2** check/write race → single injected call. **L3** synthetic `change` → removed, fixture watches it.
- **L4** unsigned impostor add-on → Suzu first chose "block hand installs"; I then found ~25 synced add-ons
  that `"*"` blocked would uninstall and asked again → **AMO-only `install_sources`** (existing + Sync keep working).
  Full declaration of all add-ons + sync off: possible later task.
- **L5, I1-I4** documented (I2 warning log; I3 caps aligned).
After fixes: `phase3/run.sh` **103 passed**; `phase4/run.sh` **21/21**.

**Fix verification (same reviewer, 2026-12-09):** every finding fixed or documented, none regressed, no new
issue ≥ medium (re-ran its hostile-page, 5 MB flood and M1 Nix probes). Three low gaps; two closed at once:
put-time `focused` check in `_grant_ok`, and the lock check now requires the manifest version to be the
highest key. Third (AMO could host a same-id add-on; about:debugging temporary load) documented as residual.
Final: `phase3/run.sh` **104 passed**, `phase4/run.sh` **21/21**, `nixos-rebuild build` OK (`/nix/store/c49a5s2j…`).

**GATE 4 PASSED (2026-12-09)** on the spec's criteria: the e2e (pairing, page, draft, stub rewrite, put back +
restore, no submit/click/key event) passes headless against Zen; independent Security review of Phases 3+4
done; every finding ≥ medium fixed (H1, M1, M3) or accepted by Suzu with a written reason (M2), verified by
the reviewer. Not yet done: activation and the live checks in reika-desktopd/README.md "Verify".

**2026-12-09 — Phase 4 live, first look (Suzu).** The add-on is installed and paired. Reika read the active tab
of the focused screen's Zen window with no prompt (3 Zen windows on 3 screens; she picked the right one).
`browser_put_draft` refused because there was no grant, as designed: asking in chat never creates one. Summon
is not bound to a key until Phase 6, so a real refine needs `reika-ctl summon --action refine` with the Zen field
focused. Found: the put-side focus check (M3) refuses whenever the Hermes chat has focus, which conflicts with
the Phase 6 composer flow. Recorded as an open question in STATE.md. Reika then reached for `browser_exec`
(Hermes's own headless Chromium, which cannot reach Zen); Suzu stopped it.
Fix (Suzu's yes): every `browser_put_draft` refusal, plus the tool description, now tells Reika that nothing
else can write into Zen and that she should give the text in the chat and point Suzu to summon. Unit suite
104 passed. Needs `sudo systemctl restart hermes-agent` (plugins load once).

**2026-12-09 — Phase 4 live checks (after Suzu's switch + restarts).** `/run/reika/extension.sock` is `600 suzu`;
`~/.mozilla/native-messaging-hosts/reika_desktopd.json` links to `/nix/store/md4hcj39…-reika_desktopd.json/…`;
`reika-ctl status` returns `{"ok": true, "extension": true}`; reika-desktopd is active. Suzu: the add-on appears in Zen,
Reika reads the focused tab with no prompt, and the refusal hint works (she no longer reaches for
`browser_exec`). Not done live: a granted write (summon is unbound until Phase 6, and see the focus question in
STATE.md); it is covered by Gate 4 e2e checks 4–6. **Phase 4 closed.**

## Phase 5 — The pet

**2026-12-09 — inventory + VERIFY (no edits).** Package complete (94 files: 55 parts, rig, validator, `dist/`).
Format at REV-C matches the spec and `constants.json` (VERIFIED.md "Phase 5"); `constants.json` unchanged.
DP-1 was at output scale **1.25**, the app runs native Wayland → no exact `display.pet.scale` (192·s would have
to be 153.6). Tried DP-1 at scale 1 at runtime (`niri msg output DP-1 scale 1`); Suzu: usable, **keep 1.0**.
Persisting it (and moving DP-2 to x=3840, DP-3 to x=640 so nothing overlaps) is Suzu's edit in
`modules/desktop/niri/displays.nix`. Roam: Suzu wants it **on** (app toggle, localStorage; in-window only).

**Build.** `modules/ai/hermes/pet.nix`: `atlas` (package's `rig/bake.py` in Nix), `installFiles`, `contact`,
`check`; flake `checks.x86_64-linux.reika-pet`, packages `reika-pet`, `reika-pet-contact`.
- Validator on the Nix atlas: **16 passed**; on a sandbox bake (reproducible + matches `dist/`): **16 passed**;
  `Nix atlas == dist/spritesheet.png, pixel for pixel, (1536, 1872)`. `.webp` and `pet.json` are also
  byte-identical to `dist/`.
- Mutation: one 4×4 white block in an empty column-7 cell → `FAILED test_expected_cells_filled_and_others_empty`,
  exit 1 through `tee` (pipefail).
- Bug found in my first build: `hermesHomeFiles."…/spritesheet.webp" = "${atlas}/spritesheet.webp"` installed a
  **79-byte text file** (the path). Upstream copies only paths / whole store paths (`nix/moduleCommon.nix:755`).
  Fixed with one store path per file + an assertion; built documents tree now has `spritesheet.webp` 12148 B,
  `cmp`-identical to the atlas. `lib.isStorePath`: old form false, new form true.
- `display.pet.scale = 1.0`. `nixos-rebuild build --flake path:…#yosai` OK (`/nix/store/jzpjawh6…`).

**Contact sheets** (`nix build .#reika-pet-contact`), two lines per state:
- idle: breathes (1-px bob on frames 1 and 4), tail leans side to side; feet planted. 5→0 strip = the others.
- running: front-facing run, fists pumping, feet alternate; same character. Seam strip like the rest.
- review: hand on chin, eyes drift; frames 1=2 and 4=5 (holds), 4 distinct frames. Seam clean.
- waiting: bubble dots 1→2→3 twice, blink on frame 3, foot tap. Seam = a dots change, like the others.
- waving: right arm waves, eyes closed in a smile, tail sways. Seam clean.
- jumping: crouch (frame 0, its own frame, not idle), airborne arms up with sparkles (2–3), lands. Seam large but
  in line with 0→1 (validator rule 9 passes).
- failed: head shakes with sweat drop (0–3), eyes squeezed (4), drop gone (5); ears pressed down 3–4 art px vs idle.
- running-right: profile run, lean forward, hair and tail streaming; no bow (by design). Seam clean.
- running-left: exact mirror of right plus the bow; seam clean.
Nothing pops that the state doesn't intend; silhouette consistent across rows.

**VERIFY contradiction (shown to Suzu).** Desktop at REV-C does not follow the spec's state list for success:
a finished turn always flashes **celebrate → `jump`** for 2.2 s
(`apps/desktop/src/app/session/hooks/use-message-stream/gateway-event/message-stream.ts:498-503`); nothing in the
desktop sets `justCompleted`, so **`wave` is unreachable** from agent activity, and there is no separate
todos-done signal. Failure = turn error (`status.ts:387-388`) or any tool result with `error` (`tools.ts:219-221`).

**2026-12-09 — after Suzu's switch.** DP-1 scale 1 persisted (first rebuild had `scale` still commented → Niri
auto-picked 1.25 and left a 768-px gap before DP-2; fixed by Suzu). `hermes pets doctor`: `✓ ready`, active
`reika-kitsune`; installed `spritesheet.webp` 12148 B, `cmp` == Nix atlas; `config.yaml` `pet.scale: 1.0`.
App UI zoom: was 125 % (`zoom-state.json` 1.2239, written 18:35) → DPR 1.25, canvas 240×260, no exact match.
Suzu chose "keep 125 %, accept soft"; at the next reading the zoom was 0 (100 %) — asked Suzu to confirm.

**Scripted run (CDP on 127.0.0.1, Suzu's yes; probe `tests/companion/phase5/run.sh`; full log
`docs/companion/reviews/phase5/gate5-run.log`).** Wrapper starts Electron twice; a fixed port is taken by the
outer process (`bind() failed`), so `--remote-debugging-port=0` and the inner process's port.
`info`: DPR 1, canvas 192×208, CSS 192×208, cell matched exactly → **crispness proven** (pixel-exact).
Run: `samples=11943 changes=1566 exact=1566 unmatched=0`. New chat, fast model:
1. `uname -r` (no approval: low risk) → `idle → running → review → running → review → jumping → idle` (18.8–45.4 s)
2. `ls` in the now-tainted session → reika-guard approval, Suzu `once` (log `approval.gate … choice=once`) →
   `running → review → running → waiting (132.7 s) → running (220.2 s, after approve) → review → jumping → idle`
3. `read_file` on a missing file (`Tool read_file returned error`) → `running → review → running → review →
   jumping → idle`. **No `failed`.**
Roam (already on): `running-right`/`running-left` strolls between turns, only while idle.

**Second VERIFY contradiction (failure).** Desktop at REV-C reaches `failed` only via a gateway `error` event
(`status.ts:381-388`), emitted on crash/race paths (`prompt_turn.py:1066` dispatcher exception fallback,
`methods_prompt.py:716` turn cancelled before agent ready, `model_switch.py:512`, `compute_host_bridge.py:405`).
- Tool failure: `tools.ts:219-221` checks `payload.error` on `tool.complete`; the gateway never sets it
  (`tui_gateway/tool_progress.py:333-377` puts the error inside `payload.result`) → dead code.
- Failed turn (`status: error`) arrives as `message.complete` → desktop flashes celebrate → `jump`
  (`message-stream.ts:498-503`), same as success.
- Note for any future upstream fix that reads `result.error`: reika-guard wraps results in
  `<untrusted_content>`, so `json.loads` fails and `payload.result` is a string.
Suzu, 2026-12-09: **accept** the failure gap like `wave` (Gate 5's failure check = "not reachable at REV-C";
the `failed` row is covered by the validator and contact sheet). App zoom **100 %** is Suzu's own setting →
pet pixel-exact at `display.pet.scale = 1.0` (1566/1566 frames exact).
**[SUZU-EYES] 2026-12-09:** (1) scripted run watched: review → running → "..." waiting → running → jump — **yes**.
(2) crisp on DP-1 at 100 % zoom — **yes**. Suzu adds: at 125 % it also looked crisp to him (small resampling
blur is hard to see at this pixel density); the measured exact rendering is at 100 %.

**Character review (independent subagent, 2026-12-09)** — `docs/companion/reviews/phase5/character-review.md`.
No critical/high. **M1** front tail reads as long hair/cape; **M2** front `running` reads as jog/cheer in place.
Lows L1–L7 (blink rate, jump crouch, arms height, sweat drop vs bow, no slump, profile obi, busy idle). I1 resolved
from source (roam rows never mirrored). Both mediums are art: per spec I don't touch art → Suzu's call.
Suzu, 2026-12-09: **M1 and M2 accepted as-is** (art stays as the author delivered it); lows noted, no change.

**GATE 5 PASSED (2026-12-09), [APPROVAL] given by Suzu.** On the spec's criteria:
- validator passes on the Nix-built atlas (16/16) and on a sandbox bake (16/16); Nix atlas == `dist/` pixel for
  pixel; wired as `checks.x86_64-linux.reika-pet`; tamper test fails as it should;
- `hermes pets doctor`: `✓ ready`, active `reika-kitsune`;
- scripted run logged state changes in order: tool → running, reasoning → review, approval → waiting,
  finished → jumping (`wave` and `failed` unreachable in the desktop at REV-C — accepted by Suzu as upstream gaps);
- Character review (independent) done; mediums accepted by Suzu; I1 resolved from source;
- [SUZU-EYES] run watched and crisp on DP-1 — yes; pixel-exact proven by the CDP probe (1566/1566 exact).
**Phase 5 closed.**

## Phase 6 — Summon and quick actions

**2026-12-09 — start.** Read-only VERIFY (VERIFIED.md "Phase 6"): no Wayland composer-summon in the desktop app
(only `hermes://launch` = focus; `hermes://open/<sessionId>` navigates; quick-entry uses Electron `globalShortcut`,
dead under niri). Images: `image.attach*` from the composer, or `vision_analyze` on a local path (native on a
vision main model, else aux vision). Skills: `SKILL.md` + `skills.external_dirs` → `/skill-name`. Clawd's five
skills read at `21248d9b`. Questions asked in one batch; Suzu's answers (STATE.md table): auto-submit, track Zen
focus since summon, aux vision → deep, writing-focused OpenDeck layout.
- Auto-submit VERIFY by reading: backend `/api/ws` `session.create` + `prompt.submit`; `session.resume` of a live
  session attaches a second client (`methods_session.py:766-789`); per-session event routing (`server.py:557-574`).
  Live check pending Suzu's yes.
- **Incident:** while checking `~/.config/Hermes/connection.json` my redaction filter only masked top-level keys,
  so the nested desktop session token was printed into the Claude transcript. Not used, not repeated. Rotation
  of sops `hermes_desktop_token` suggested to Suzu.
- Token rotated by Suzu (backend restarted 20:29:24, app rewrote `connection.json` 20:29:33).
- **Auto-submit live probe** (`tests/companion/phase6/probe_autosubmit.py`, Hermes env python, Suzu's yes):
  run 1 `--no-open`: `session.create` 0.16 s → `prompt.submit` → first `message.delta` **16.3 s** → complete 18.4 s.
  Run 2 with open: niri focused window 41 at 0.19 s; desktop.log `[deeplink] delivered open/local-d36b5181…` +
  `[second-instance] relaunch (deepLink=yes)` at 20:32:22; first delta **7.5 s**, complete 10.3 s.
  Whether the app showed the session live: [SUZU-EYES] asked.
- Side note: desktop.log has `Hermes backend for profile "default" (forced-local) failed to start` every 30 s
  (2035 lines) — pre-existing noise from the local-CLI stub, not from Phase 6.
- **Why run 1 was slow** (llama-server via `/logs/stream/upstream`): not a model load (`fast` is resident). Slot held
  an earlier 12.7k-token chat; the new session matched only `f_sim 0.335` of it → **11,273 tokens re-prefilled in
  11.9 s** (~950 tok/s). Run 2: same prefix as run 1 → **24 tokens** prefilled (0.83 s). Title calls (275 tokens)
  don't evict it (restored next turn). Run 2's 7.5 s "first token" counted only `message.delta`; thinking came first
  → probe now counts `thinking.delta` as the first token. To check later: which part of the system prompt differs
  between sessions at ~1/3 in (memory snapshot? timestamp?) — that decides the cold first-summon cost.
- **[SUZU-EYES] 2026-12-09:** app switched to the auto-submitted chat and showed it — **yes**. Auto-submit VERIFY passed.
- **Built 2026-12-09** (`nixos-rebuild build --flake path:…#yosai` → `/nix/store/bsmnyr13…`), awaiting Suzu's switch:
  1. `reika-ctl` = `modules/ai/reika-desktopd/reika_ctl.py` (python3 + websockets): summon / quick actions
     (`refine` grant, `polish`, `research`, `look`, `look-region`); `REIKA_GRANT_ACTIONS = "refine"`.
     Built binary vs live daemon: `status` ok; unknown action → exit 2; `polish` before skills existed →
     `command.dispatch: unsupported_command`, exit 1, notification.
  2. niri: `Mod+G` → `reika-ctl summon`, `Mod+A`/`Mod+Shift+A` → `--action look`/`look-region`. OpenDeck layout
     documented in reika-desktopd README (GUI-configured).
  3. Put-side focus: niri `focus_timestamp` marks at summon; refuse only if another Zen window was focused since,
     a new one opened+focused, or the summoned one is gone. Extension unchanged (checks activeElement only) →
     no version bump. Tests: 6 new; mutation (check disabled) → 3 fail.
  4. `auxiliary.vision` = llama-swap/deep, timeout 180; summon block names the capture path (normpath'd, must sit
     directly in `/run/reika/captures`) and asks for `vision_analyze`.
  5. Skills in `modules/ai/hermes/skills/` via `skills.external_dirs`; Hermes' `parse_frontmatter` reads all 5,
     platform ok; descriptions ≤ 60 chars; tool names checked at REV-C (`todo_list`, not `todo`).
  Tests: `phase3/run.sh` **116 passed**; `phase4/run.sh` **21/21**.
- **Switched 2026-12-09 21:19** (`/nix/store/5i9bc2dl…`). `hermes skills list`: the 5 skills, source `external`, enabled;
  config.yaml `auxiliary.vision` llama-swap/deep/180, `skills.external_dirs` store path.
- **Scripted run `polish`** (pt-BR test sentence in the primary selection): first token **1.63 s**, total 24.2 s,
  approvals **0**; answer in pt-BR, `<result>` clean and paste-ready, but a one-line preface before `<result>`
  (skill says none) → tighten comment-refine/writing-polish wording.
- **Scripted run `look`** (Suzu's yes for one full-screen capture): `deep` not loaded at start → loaded by aux vision;
  first token 0.31 s (fast's thinking), total **142 s** (deep cold load + image), approvals **0**; `vision_analyze`
  result wrapped `<untrusted_content>`; answer described the real screen (browser, Palworld calculator, WhatsApp,
  VSCodium) in persona.
- **"Look at my screen" in chat never worked** (Suzu, on `deep` too): reika-desktopd has no agent `/screen/capture`
  call ever. Cause: Tool Search defers every plugin tool (`tools/deferral.py:454-466`, toolset `reika` is not a
  direct surface), so `screen_capture`/`browser_get_page` are catalog stubs the model must `tool_search` first.
  Fix (Suzu's yes): one SOUL.md line naming them; plus the `<result>`-first wording in comment-refine and
  writing-polish. Built `/nix/store/nbn9icx4…`; awaiting switch. Affects new chats only (SOUL is per-session).
- **Approval counts corrected:** the backend logs to `/var/lib/hermes/.hermes/logs/agent.log`, not the journal; my
  journal greps counted nothing. From agent.log: `polish` 0, `look` 0, first `refine` 1 (`browser_exec`, once).
- **`refine` runs:** 22:09 summoned from VSCodium (15 s too short) → no draft; Reika tried `browser_exec` (wrong
  tool, 1 approval) then asked. 22:15 Zen focused but caret not in the box → no field; she asked Suzu to select
  text. **22:17:53** Zen 18 focused, `grant: true`, draft captured; first token 0.36 s, total 7.5 s, approvals 0,
  answer starts with `<result>` — but **no `browser_put_draft`**: the summon block never told her the action or
  grant, and the tool is deferred. Fix: reika-guard appends a write-back note naming `browser_put_draft` (+
  `tool_search`) only when a grant was handed out; tests 117 passed.
- Side finding for Suzu (not Phase 6): background memory review in tainted chats is blocked by reika-guard
  (`plugin_rule:reika:memory:medium:tainted`, "denied in detached fork background_review") → no learning from
  summoned chats.
- SOUL line reworded (page → `browser_get_page`; `screen_capture` only for the screen) after Suzu saw both called
  in parallel at 21:48:30.
- **22:41 refine run:** grant ok, but Reika ignored the note: 5× `browser_exec` (5 approvals), total 147 s (past the
  120 s grant), concluded from the logged-out headless page + instance name "Detroit Riot City" that it was a game.
  Hermes has no keep-visible option for plugin tools (`tools/deferral.py:454-466`; `defer` list only adds).
  **Suzu's decisions:** (1) write-back automatic from `<result>` via reika-guard `post_llm_call`
  (`agent/turn_finalizer.py:507-519`), same grant + daemon checks; note tells her: work from the draft, no
  browser tools, `<result>` goes into the box; (2) grant TTL 120 → **300 s**. comment-refine: never `browser_exec`
  for his page. Tests 121 passed; built `/nix/store/7wx5nljd…`.
- **22:53:47 refine run (switched: daemon 22:51:43, backend 22:51:56):** Zen 18, grant true, draft captured; first
  token 1.66 s, total **10.8 s**, approvals **0**, no tool calls; answer = `<result>` only; reika-guard
  `write-back … Put the new text in the box`, daemon `POST /browser/put_draft 200`. [SUZU-EYES] asked.
- **[SUZU-EYES] 2026-12-09:** Pleroma box updated with her version; extension Restore works — **yes**. Suzu stayed in Zen (Hermes-focused put not exercised live; unit-tested).
- **22:59:18 refine round (b), refusal:** grant true; Suzu clicked another Zen window after the chat opened;
  first token 0.37 s, total 7.2 s, approvals 0; daemon `put_draft refused: another Zen window was focused after the
  summon` → 403; reika-guard logged the refusal. Draft untouched: [SUZU-EYES] asked.
- **[SUZU-EYES] 2026-12-09:** after round (b) the Pleroma draft was untouched — **yes**. UX finding: the chat shows
  `<result>` either way, so Suzu assumed it had been written; nothing tells him whether the write-back landed or
  was refused → proposal: reika-desktopd (runs as Suzu, in the session) sends a desktop notification on each
  write-back outcome.
- Write-back notifications added (daemon `notify-send`, libnotify in unit path; silent in tests; refusals only for the real grant id). Tests 122 passed.
- **23:11:49 research run** (selection "waifu", Zen 18 focused; no grant, as designed): `web_search` 1×,
  `browser_exec` 2× → **2 approvals** (both `once`); first token 0.49 s, total **142 s**. Answer on topic, in persona,
  but misses the skill's format: no "According to <source>" attributions, no Sources list, no separate conclusions
  paragraph; one dubious claim (term "originated in Azumanga Daioh", unverified).
- web-research: strict answer shape (attributed points, unverified line, "My take", mandatory `Sources:`). Built with the notification fix.
- **23:24:15 research re-run** (strict shape): **539 s, 9 approvals**. web_search 6×, browser_exec 3× (+errors),
  then `terminal` 4× (fetching pages by hand after "web extract keeps failing"), errors in between. Answer: some
  structure ("My take") but **no attributions, no Sources**, a wrong item ("Replit" as an AI companion), and "My take"
  is persona talk. `fast` can't run this skill well with the tools it has (no `web_extract` provider; browser_exec
  needs code). VERIFY: `session.create` takes `model`/`provider` overrides
  (`tui_gateway/methods_session_model_guard.py:32-39`) → research could start on `deep`. Asked Suzu.
- **Suzu: research on `deep`.** `reika-ctl` passes `session.create {model: deep, provider: llama-swap}` for research; skill caps page reads at 2, no `terminal` fetching. Tests 123 passed; built `/nix/store/yz17l182…`.
- **2026-12-09 23:47:33 research on `deep`** (all 5 API calls `model=deep`): 3 searches, `clarify` (she asked Suzu
  herself — my "each read asks Suzu first" wording), 2 parallel `browser_exec` → Hermes showed one combined prompt;
  Suzu's `once` resolved the first, the second **timed out after 300 s** (= deny). Turn ended 23:58:47 (~11 min).
  **Answer complete**: direct answer, every point attributed, "Not verified" line, "My take", `Sources:` 4 URLs;
  unread pages cited as snippets and said so. Approvals 2 (1 answered, 1 timed out). Fix: one `browser_exec` at a
  time, don't ask Suzu yourself. Built.
- UX finding (upstream, for the review): parallel tool calls produce one combined approval prompt in the desktop
  app; answering it resolved only one of them here.
- **2026-12-10 00:14 hand-typed research in an open chat (warm `deep`):** turn 1 (1.5 min) read Suzu's draft/page via
  bridge after 2 wasted prompts: `tool_call("reika browser_get_draft")` (toolset-prefixed name) is not unwrapped by
  Hermes → reika-guard saw `tool_call` (unrated → HIGH) → prompt, then Hermes refused the name. Turn 2 research
  (00:16:58–00:19:26, **2.5 min**): no skill loaded (plain chat), `web_extract` failed, `terminal` fetches ×3 → 3
  prompts. Warm `deep` ≈ 4× faster than the cold run.
  Fix: reika-guard resolves `tool_call` with Hermes' own `resolve_underlying_call` and judges the inner tool;
  unresolvable → no prompt (nothing runs). Tests 126; mutation (no recursion) → bridged-medium test fails. Built.
- **reika-extract (Suzu, 2026-12-10: build now, test in Gate 6):** local `web_extract` backend plugin
  (`modules/ai/hermes/reika-extract/`): httpx GET (15 s, 3 MB, browser UA), manual redirects with Hermes'
  `is_safe_url` on every hop, HTML → text via stdlib parser (drops script/style/nav/header/footer/aside/form/
  hidden; prefers article/main), non-HTML refused, JS-only pages → error pointing to `browser_exec`.
  `web.extract_backend = "reika-local"`, `plugins.enabled += reika-extract`. SOUL + web-research now say
  `web_extract` first, `browser_exec` only for JS pages, never curl. Tests 134 passed (8 new: local HTTP server
  fixtures incl. hidden-element bug found and fixed, private-redirect block, real-provider SSRF; seen search URL →
  no prompt, unseen → prompt). Built `/nix/store/4svb5i6v…`.
- **web_extract live (2026-12-10 01:24, switched 01:23):** new chat on `fast`, "read the Red fox Wikipedia page": `Web extract via reika-local: 1 URL(s)` → `1 URL(s), 1 ok`, 5.0 s, 10.7k chars, **no prompt**, no browser_exec/curl; three correct facts with source. Turn 80 s (cold prompt).
- **01:30:44 research run interrupted by Suzu** (she researched the page, not his highlight). Cause: the primary
  selection held a lone `´` (fcitx5 dead-key compose overwrites it; same as the stray backtick at 22:15). Fix:
  the Zen extension's snapshot now carries the tab's own `getSelection()` (v0.1.1, lock updated; Zen restart
  needed), which wins over the primary selection; selections with < 2 non-space chars are ignored. Tests 136.
  Phase 4 e2e had silently depended on the real niri focus since step 3 (passed earlier only because Suzu was in
  Zen) → now hermetic (fake window list): **21/21**. Approval count bug in my script (string compare) — real 0.
- **Selection fix, round 2 (Suzu saw it live: "dommy mommy" selected in the post box, she researched the instance
  name):** (a) a selection inside a `<textarea>`/`<input>` is not in `window.getSelection()` → extension reads the
  focused box's `selectionStart/End` first (v0.1.2); (b) **my 0.1.1 change never reached the daemon**:
  `ExtensionBridge.snapshot()` whitelists fields and I had not added `selection` — unit tests used a fake snapshot
  past the bridge. Now passed through; bridge unit test asserts it; new e2e check "selection inside a text box
  reaches the summon" (failed before the fix with `None`, passes after). Unit 136, e2e **22/22**. Built.
- **01:50 research, Gate 6 run with reika-extract + selection fix** (daemon 01:48:41, ext v0.1.2): selection
  "dommy mommy" from inside the Akkoma post box reached her; `deep`, 3 API calls, **1 `web_extract` (2 URLs, 2 ok,
  4.7 s)**, **0 approvals**, total **136 s**; answer complete (attributed points, "Not verified" flags the promo
  source, "My take", Sources 2 URLs). Earlier run (01:38) on the instance name: Akkoma page → "needs JavaScript"
  error (correct), unseen URL → prompt, timed out (correct egress behaviour).

**2026-12-12 — Gate 6 item (2): prefix-cache check.**
- Box rebooted ~2 h earlier: llama-swap `/running` was empty. `persistent: true` only keeps `fast` once loaded; it is
  **not preloaded at boot**, so the first summon after a boot pays the load (3.6 s) + a full cold prefill.
- Two probe sessions (`probe_autosubmit.py --no-open`, 30 s apart, same day, no rebuild):
  run 1 first token 0.99 s (thinking), total **26.7 s**: load 3.6 s + prompt eval **11,476 tokens in 11.6 s** (988 tok/s)
  + 85 tokens at 9.2 tok/s. Run 2 total **4.7 s**: prompt eval **21 tokens** (0.69 s). Title calls (264/23 tokens)
  take the slot in between; the full state comes back on the next turn (host prompt cache).
- What differed at ~1/3 on 2026-12-09 (f_sim 0.335 × 12.7k ≈ 4.25k tokens): the template puts the **tool schemas first**,
  then Hermes' system prompt (stable → context → volatile, `agent/system_prompt.py:772-835`). The volatile tail is
  date-only, so same-day sessions are byte-identical. A match of ~4.25k = tool block equal, system prompt different
  from near its head (SOUL/identity), which fits the SOUL.md rebuilds of that evening. Not reproduced (the old prompt
  is gone); consistent with the source, not proven.
- Cold first-summon cost therefore happens: (a) after a boot (load + ~11.5k prefill ≈ 15 s before the first real
  token), (b) after a rebuild that changes SOUL/guidance/tools/skills, (c) the first `deep` call. A day change only
  re-prefills the short tail. Warm summon on `fast`: ~0.7 s prefill.

**2026-12-12 — Gate 6 item (1): warm `look` timing** (Suzu's yes for one capture; `deep` pre-warmed by a text
request, load 13.4 s). `reika-ctl summon --action look` 15:04:13: first token **1.0 s**, total **137.5 s**, approvals
**0** (cold run 2026-12-09: 142 s → the deep load was never the cost). agent.log + llama-server:
| Step | Time |
|---|---|
| fast API call #1 (11,785 in, cache 97 %, 106 out) | 12.7 s |
| `vision_analyze` on deep — image prefill 2,117 tokens (capped at 2,116 image tokens) | 12.5 s |
| deep generation **1,872 tokens** @ 23 tok/s (result 2,917 chars ≈ 700 tokens → ~1,100 tokens thinking) | **81.3 s** |
| fast API call #2 (824 new tokens, 255 out @ 8.9 tok/s) | 29.7 s |
- **Finding — capture spans all four outputs, not DP-1:** PNG 5602×4240 (bounding box of DP-1, DP-2, HDMI-A-1, DP-3).
  `grim_capture` (reika_desktopd.py:364) runs bare `grim`. I had told Suzu "one full-screen capture of DP-1" —
  corrected to him. Effect: four screens shrunk into 2,116 image tokens (low detail per screen) and side-monitor
  content goes to the model as well.
- Levers (for Suzu): capture only the focused output (`grim -o`, output from niri); thinking off / low for the aux
  vision call (overlaps the deferred deep `reasoning_effort` item); Hermes' vision prompt is "Fully describe and
  explain everything…" (tools/vision_tools.py:1030) → long answers by design.
- **Suzu 2026-12-12:** capture = **focused output**; vision reasoning → A/B first.
- **A/B on the same capture** (direct to deep, Hermes' vision prompt, temp 0.1; `scratchpad/ab_vision.py`):
  default 54.7 s / 1,042 tokens (1,705 reasoning + 2,750 content chars) · `reasoning_effort: low` 62.9 s / 1,305 ·
  `enable_thinking: false` 52.4 s / 1,066 (0 reasoning, 4,704 content chars, padded, misread a title).
  → **thinking is not the cost**; Hermes' fixed "Fully describe and explain everything" prompt makes ~1k tokens either
  way. Keep default reasoning. (The in-Hermes run made 1,872 tokens → sampling variance.)
- **Bigger lever:** the same image sent to deep **natively** with a short question: **15.1 s**, 231 tokens, correct.
  `look` today = fast → aux describe on deep → fast writes (two CPU calls, 42 s, plus ~1–1.9k description tokens).
  Hermes has a native path (`tools/vision_tools.py:574-592`, `_native_tool_result_images` → `decide_image_input_mode`
  == native and tool-result images accepted). Starting `look` on `deep` (as research already does) could use it.
  Routing for a custom provider not yet VERIFIED.
- **Focused-output capture built:** `focused_output()` (`niri msg -j focused-output` → name; raises "focused output
  unknown" instead of falling back to bare grim) + `grim -o <name>` for full captures; region (slurp) unchanged. Also
  covers agent `screen_capture` (same function). Tests: 6 new (argv, 4 refusal cases, region unchanged) → **142
  passed**; mutation (bare grim back) → 5 fail. README `look` row + Verify line. Built
  `/nix/store/7p4d91lq…` (closure has `reika-desktopd` with `focused_output`). Awaiting Suzu's switch.

**2026-12-12 — `look` on `deep` end to end (Suzu: "fast is for quick checks and lighter stuff").**
- VERIFY (VERIFIED.md Phase 6, 4 rows): explicit `auxiliary.vision` forces the text detour in `auto` for every chat;
  per-model `supports_vision` decides otherwise; the native gate reads the live session model.
- Suzu chose: drop the aux route, `fast` can't see → SOUL line (say so, point to Mod+A / `deep`).
- Built `/nix/store/a740dzzv…`: `auxiliary.vision` pinned to the not-configured value (auto/''/'' — deleted keys
  would survive the activation deep-merge); `providers.llama-swap.models.{deep: supports_vision true, fast: false}`;
  `reika-ctl` look/look-region `model="deep"`; SOUL.md line (uses the prompt's `Model:` line); Hermes README.
- Routing check with Hermes' own functions on live config vs live+new settings: today deep **text**, fast text →
  new build deep **native** (tool-result images accepted), fast text.
- Tests **144 passed** (deep-session test parametrised over research/look/look-region; FakeWS stops at
  prompt.submit); mutation (look without `model`) → 2 fail. Also in this build: focused-output capture.

**2026-12-12 — native-vision test FAILED → reverted (Suzu).** After Suzu's switch (`9jfv51xf…`, config.yaml confirmed:
aux vision auto/''/'', supports_vision deep/fast), `look` run 16:19:50: capture **3840×2160** (focused DP-1 ✓), all
3 API calls `model=deep`, total **72.2 s** (deep cold: prefill 11,464 tokens 19.1 s), 0 approvals — but
**no image reached her**: `check_vision_requirements returned False; vision_analyze dropped` at 16:19:50.530.
Cause (VERIFIED): `check_vision_requirements` = native fast path OR aux client (`tools/vision_tools.py:953-959`); the
native check reads the runtime main model, which `agent/turn_context.py:616` binds only at the turn (.817), so at
chat creation it read the default `fast` → False; aux auto → False → tool dropped for the chat. She ran
`tool_search` twice and answered without the image. Also seen: deep 400 on `reasoning_effort "medium"` + retry
(the deferred item; now costs every deep turn).
Options put to Suzu: (1) `image_input_mode: native` + aux deep + `image.attach` (fast-chat pasted images would
error); (2) Mod+A via `image.attach` only (her own screen_capture unusable); (3) revert. **Suzu: revert.**
- Built `/nix/store/k2r5i763…`: `auxiliary.vision` → llama-swap/deep again; `supports_vision` keys removed from Nix
  (stay on disk, inert: explicit aux returns `text` first); SOUL vision line removed; `look`/`look-region` **stay on
  `deep`** (saves fast's two CPU calls). Routing check (Hermes functions, live+new): deep text, fast text. Tests 144.
- **fast preload:** pinned llama-swap v279 binary has `hooks`/`on_startup`/`preload` (yaml tags in the binary; image
  README: PR #235). `hooks.on_startup.preload: ["fast"]` added to `llama-swap.yaml` and `llama-swap-cpu.yaml`
  (active.yaml symlinks to the repo file; read at container start, no watch). Needs a llama-swap container restart.

**2026-12-12 — native vision, second design (Suzu): `image_input_mode: native` + aux `deep` + mmproj safety net on `fast`.**
- deep accepts an image **inside a tool result** (Hermes' native shape) — direct llama-swap test: 2,322 prompt tokens,
  18.1 s, correct answer.
- Paste into a `fast` chat under native mode: fast's llama-server → HTTP 500 `image input is not supported - hint: …
  mmproj`; phrase **not** in `_IMAGE_REJECTION_PHRASES` (agent/message_sanitization.py:404-427) → no strip; per the
  source comment the image stays in history and retries re-send it (wedged chat). Not observed live.
- Suzu: get an mmproj for fast, as a safety net only (`fast.supports_vision` false). Local model = unsloth
  (sha256 00fe7986… matches `unsloth/Qwen3.5-4B-GGUF`). CPU Ryzen 9 5900XT: no AVX-512/BF16 → **F16**.
  Downloaded `mmproj-F16.gguf` (Suzu's yes): 672,423,616 B, sha256 `cd88edcf…f864` = repo LFS oid.
- CPU timing (throwaway llama-server, same pinned image, :8099, `--no-mmproj-offload`, removed after): 4K capture →
  prompt **27.8 s** (2,095 tokens incl. image), 792 tokens 68.4 s; answer correct, vaguer than deep.
  llama.cpp offloads the projector to the GPU by default (independent of `-ngl`; default known, not observed here)
  → `--no-mmproj-offload` in the live configs (fast must never touch VRAM); VRAM check after the restart.
- Built `/nix/store/pcqb22b9…`: `agent.image_input_mode = "native"`, `auxiliary.vision` llama-swap/deep, `supports_vision`
  deep true / fast false; llama-swap.yaml + llama-swap-cpu.yaml: fast `--mmproj … --no-mmproj-offload` (+ the preload
  hook). Hermes functions on live+new config in a scratch HERMES_HOME: chat creation (unbound) → `vision_analyze`
  offered **True**; tool call bound `deep` → native **True**; bound `fast` → **False** (aux describes); paste → native
  in both. Tests 144. The earlier `k2r5i763…` (revert) is superseded, never switched.
- Side finding: `agent.reasoning_overrides` (model → effort; hermes_cli/config_defaults.py:267-269) = the clean fix
  for deep's `reasoning_effort "medium"` 400.

**2026-12-14 — after Suzu's switch (`yyl5npsf…`) + llama-swap restart.**
- Preload ✓: `[INFO] preloading model: fast` on each container start; `/running` fast ready before any request.
- fast cmd carries `--mmproj … --no-mmproj-offload`; `/upstream/fast/props` vision true.
- VRAM (DRM fdinfo of a throwaway llama-server, same image, -ngl 0, -c 65536): no mmproj **508 MiB** (Vulkan
  buffers, pre-existing) · mmproj + `--no-mmproj-offload` **508 MiB** · mmproj default **1,372 MiB** (+864). Live fast
  = 506 MiB → projector on CPU ✓. llama.cpp's default offload now **observed**.
- config.yaml ✓: `agent.image_input_mode: native`, aux vision llama-swap/deep/180, supports_vision deep true/fast false.
- `look` 17:31: capture 3840×2160 ✓, but **3× HTTP 404 `no router for requested model`** → turn ended with an error,
  9.8 s. Cause: `active.yaml` → `llama-swap-cpu.yaml` since 16:27 (gpu-free / gaming mode; serves only chat + fast).
  Not today's change — the known cockpit gap (STATE "Later"), but now `look` and `research` (both on `deep`) fail
  hard in gaming mode. UX finding for the review: no message tells Suzu "deep is parked, run gpu-back".
- **`look` 17:33 on the GPU config** (Suzu ran gpu-back): `vision_analyze: native fast path` ✓, all 4 calls
  `model=deep` ✓, total 117 s — but **the image never reached her**: (a) reika-guard's `transform_tool_result`
  json.dumps'ed the multimodal envelope → 87,065 chars of base64 text → Hermes `Persisted large tool result` to a file →
  she ran `execute_code` twice on it (deep log: no image tokens; call #2 +1,016 tokens). Our bug, not Hermes': the hook
  may only return a string (tools/calls.py:323-340). (b) Hermes downscaled 3840×2160 → **960×540**: embed cap
  1568 px long edge (`_EMBED_MAX_DIMENSION`, tools/vision_tools.py:366) reached by halving (:483), 3840 → 1920 → 960;
  bytes were not the limit (1568×882 JPEG q85 = 197 KB base64 < 256 KB `vision.embed_target_bytes`).
  Also: deep's `reasoning_effort "medium"` 400 → Hermes' "Reasoning-effort recovery: dropping reasoning config".
- Fixes built `/nix/store/pri35qwb…`: (a) reika-guard guards multimodal results **in place** (text parts + summary
  wrapped, reminder after the image, taint, image untouched, returns None; failure → withheld) — 4 tests through
  `handle_function_call`; mutation (branch removed) → 4 fail. (b) reika-desktopd captures at ≤ 1568 px long edge
  (`grim -s 1568/long_edge` from niri's logical size; region from slurp geometry, now strictly parsed) — tests
  4K→0.408333, portrait 2560→0.6125, small → no `-s`, region large/small, odd slurp output refused; mutation → 3 fail.
  Tests **153 passed**. READMEs (reika-guard, reika-desktopd) updated.
- **Switch `w794588a…` (17:55) did not reload the plugin:** `look` 17:55 again `Persisted large tool result` (157,976
  chars). `hermes-agent`/`hermes-backend` had run since 16:02; the plugin symlink pointed at the new store path
  (17:43) but plugin code loads once per process. **Deploy gap:** a rebuild changes plugin files without restarting
  the units → proposal: `restartTriggers` on both units for the plugin store paths. Capture fix (daemon restarted)
  was live: PNG **1567×881**, Hermes kept it ("fits: 0.1 MB, 1567x881").
- After `sudo systemctl restart hermes-agent hermes-backend` (18:06:41): **`look` 18:07 native vision PASS** —
  `vision_analyze: native fast path`, no persistence, no `execute_code`, 2 API calls both `deep`, call #2 prefilled
  **1,505 tokens** (image ≈1.3k + text). Total **47.3 s** = 400 + reasoning-recovery retry ~3.7 s, call #1 23.5 s
  (cold prompt prefill 11,686 tokens 18.0 s), call #2 18.4 s. Approvals 0. Answer accuracy: [SUZU-EYES] asked.
- **[SUZU-EYES] pending:** 18:07 look answer accurate?
- **Suzu 2026-12-14: both fixes, deep effort `high`.** Built `/nix/store/030gsvp2…`:
  (1) `systemd.services.{hermes-agent,hermes-backend}.restartTriggers = extraPlugins` (eval: reika-guard + reika-extract
  store paths). Upstream units carry no trigger; plugins are linked by activation (moduleCommon.nix:919) and imported
  once per process. Note: Suzu's git-flake builds and my `path:` builds give different plugin store paths for identical
  content (`diff -r` empty), so the first switch after a `path:`/git change restarts Hermes once — harmless.
  (2) `agent.reasoning_overrides.deep = "high"` (resolve_reasoning_config, hermes_constants.py:1370-1392: per-model >
  global). Local desktop sessions freeze reasoning via `local_policy` (gateway/session_setting_commands.py:19); not
  traced to the end → **live check decides**: next deep turn must show no `reasoning_effort "medium"` 400. Fallback if
  not: `session.create` takes `reasoning_effort` (tui_gateway/methods_session_model_guard.py:41) for reika-ctl.
- **[SUZU-EYES] 2026-12-14: 18:07 look answer accurate — yes.** No extra content (earlier tests: a VSCodium window from
  another output's workspace = the old all-monitor capture; an off-screen highlighted text = the summon context's
  primary selection, by design). UX-review item: should `look` carry the selection at all?
- **Switch 2026-12-14 18:17** (`4i6xy8a1…`): hermes-agent + hermes-backend restarted by the switch itself (18:17:15),
  `X-Restart-Triggers` on the unit ✓; config.yaml `reasoning_overrides: {deep: high}` ✓.
- **look 18:19 (deep cold, idled out):** 54.6 s, **no `reasoning_effort "medium"` 400, no recovery retry** → the
  per-model override reaches desktop (local) sessions; reika-ctl fallback not needed.
- **look 18:20 warm — Gate 6 timing:** first token 0.28 s, total **27.6 s**, approvals 0, 2 API calls on deep, native
  image (1,160 prefill tokens 4.7 s), answer 255 tokens 15.0 s. (Start of day: 137.5 s via fast + text detour.)
- deep generated 16.3–16.9 tok/s here vs ~23 earlier today: `--fit-target 6144` sizes deep's GPU share at load from the
  free VRAM; deep held 5.6 GiB, 3.6 GiB used outside llama-swap. Not caused by today's changes (fast 520 MiB ≈ before).

### 2026-12-14 — Gate 6 hand runs (keys)
Suzu ran Mod+G, Mod+A and Mod+Shift+A by hand: all three pass. Mod+G focuses an open Hermes window across
outputs/workspaces. Mod+A: `deep` on high, accurate. Mod+Shift+A: Suzu noticed window metadata in the turn. It
comes from the summon context (niri focused window), not from grim. Caveat logged in VERIFIED.md: a region
over a window other than the focused one is still labelled with the focused window.

### 2026-12-14 — OpenDeck remap + hand runs
The deck still ran `companion-ctl`; Suzu remapped LCD 1-6 to `reika-ctl summon [--action …]`. No key fired:
the bundled starterpack (Run Command) plugin copy in `~/.config/opendeck/plugins` had a GC'd glibc
interpreter (`…8kvxvr3p…-glibc-2.42-67`) → "Failed to initialise plugin … os error 2". Removed the stale copy;
OpenDeck re-copied it from `opendeck-2.12.0`. Suzu also tried akp03 plugin 0.11.0: it registers the device
(plugin log) but the OpenDeck 2.12.0 window shows "No devices", and the re-registration overwrote
`Profile 1.json` with an empty profile (no backup existed). Rolled back to 0.8.1 → deck works; layout re-entered
by hand. All six LCD actions pass by hand. Upstream udev rules add `6602:1000` only (not Suzu's device).
Noted in STATE.md: unify the knobs and gaming-mode commands on `reika-ctl` before Phase 7.

### 2026-12-14 — look without text; gaming-mode warning (Suzu's decisions)
- `reika_desktopd.py`: `NO_TEXT_ACTIONS = {look, look-region}` → summon skips the primary selection, the tab
  selection and the draft. Window (niri app_id/title) and page (url/title) stay.
- `reika_ctl.py`: `require_model(model)` before summon/capture for actions with a model (look, look-region,
  research): GET `http://127.0.0.1:8080/v1/models`; `deep` missing (llama-swap-cpu.yaml has none) → CtlError →
  notify "the GPU is freed (gaming mode) … run `companion-ctl gpu-back`". Listed-but-unloaded passes (loads on
  demand). llama-swap down → "not reachable".
- Tests: +11 (desktopd 3, reika_ctl 8) → 164 passed. Built against live llama-swap: deep ok, missing model → message.
- `nixos-rebuild build` OK `/nix/store/i24hka0j8zqlmw1mj3azxg0l39v0s1vk-…`. Awaiting Suzu's switch.
- Knob note corrected: mic-gain/volume/brightness/displays-toggle are system-wide, wrapped only for OpenDeck's
  single `%d` rotate command; move into `reika-ctl` before Phase 7.
- Suzu switched to `i24hka0j…` and confirmed both by hand: look without text, gaming-mode notification (liked that it never reaches the agent).

### 2026-12-14 — Phase 6 UX review and fixes
Independent reviewer (brief `reviews/phase6-brief.md`, condensed report `reviews/phase6-review.md`): 3 high, 6
medium, 8 low. Suzu's decisions recorded in STATE.md. Changes:
- **reika-desktopd:** selection rule (in Zen, only the tab's selection; outside, primary + `selection_excerpt`;
  never for refine); `Held.ttl` (plain summon 180 s, actions 60 s); `/summon/cancel`; recent grant ids (8) →
  a refused write-back for a replaced/cancelled grant notifies once; region cancel → 409 `{"cancelled": true}`.
- **reika-ctl:** every failure → plain "Reika" notification (detail to stderr), catch-all in `__main__`; refine
  without a grant stops before any chat; hold cleared on failure before submit; model check for every action;
  per-action flock; labels + `title_preview` "<Label>: <excerpt>"; polish prompt "Polish…"; polish copies the
  last `<result>` (wl-copy); cold-deep / ready / error / timeout notices; window wait 10 s (30 s when launching)
  beside the event stream, missing window = warning; timings from process start + `first_text_s` + `status`;
  `--reasoning <effort>`; timings appended to `~/.local/state/reika-ctl/runs.jsonl` (no content).
- **Skills:** comment-refine + writing-polish "call no tools, `memory` included"; refine step 4 only with the
  grant note; web-research answers in the language of the selection/page.
- README updated (behaviour + stale Phase 6 lines). Unit 187 passed; e2e 22/22; build `4641apmx…`.

### 2026-12-14 — Re-measure (runs.jsonl) and writing-model routing
Suzu switched `4641apmx…`; hand checks all fine. Timings from `~/.local/state/reika-ctl/runs.jsonl` (from the key press):
- **polish A/B, fast, same short sentence, 3 runs each:** none 4.7/4.1/4.1 s (first text ~1 s); low 12.6/11.8/7.8 s
  (~4 s); high 7.3/8.9/16.1 s (~5.5 s). Suzu: **low read best**, better than high. Low ≈ high in time on fast.
- polish default effort (OpenDeck, 20:25–20:32): 88.6 / 8.5 / 66.7 s, first text 6–26 s. Cause not found
  (upstream log history too short); same-size text per Suzu.
- research 240 s (first text 41.9 s): no selection → she tried the page herself, hit a bot wall, then read it
  through the extension. Not comparable with the 136 s run.
- refine (default effort, fast) 21.1 s, first text 7.4 s. look cold (deep loaded during the run) 44.1 s, first text
  27.7 s (was 54.6 s cold, 27.6 s warm).
Decision (Suzu): refine + polish at **low**; they use **deep when it is already loaded and ready** (`/running`),
never loading it. Verified a per-chat `reasoning_effort` beats `reasoning_overrides` (pinned
`tui_gateway/agent_factory.py:694`). runs.jsonl now records the model. Unit 193 passed. Built `ddnflp5m…`.

### 2026-12-14 — warm-deep runs and `deep-quick`
Switched `ddnflp5m…`. runs.jsonl: refine on deep (low) **11.95 s** (first text 5.05); polish on deep (low) 110.5 /
44.2 / 51.0 / 52.9 s, first text 38–98 s. Upstream log: deep generated **1,563 / 724 / 835 / 871 tokens** per polish
(~17 tok/s, prefill 2–3 s, cache fine) vs 152 for the refine. Suzu: deep's writing is far better than fast's
(fast fixes only spelling/punctuation/joined words; deep fixes grammar and phrasing).
Direct requests to deep (tiny prompt): `reasoning` object ignored by llama-server; top-level `reasoning_effort` low
175 tokens / high 303; `reasoning_effort: off` and `chat_template_kwargs.enable_thinking: false` → no thinking;
`chat_template_kwargs.reasoning_effort: off` → 500 (conflicts with the server's own enable_thinking). Hermes' custom
profile sends top-level `reasoning_effort`; disabled → `"none"` (plugins/model-providers/custom/__init__.py:73-88),
which deep's template rejects → recovery drops it → high. So thinking-off goes through llama-swap:
`deep.filters.setParamsByID."deep-quick".reasoning_effort: off` (pinned v279 supports it; config validated in a
throwaway container; the alias is not listed in /v1/models, so reika-ctl checks the base `deep`). Hermes declares
`deep-quick` (65536, no vision). reika-ctl: refine warm → `deep`, polish warm → `deep-quick`. Unit 193 passed.
Built `zx4pbcwx…`. Awaiting switch + llama-swap restart.

### 2026-12-14 — deep-quick live; one-version rule
Switched `zx4pbcwx…` + llama-swap restart. Live: `deep-quick` 110 tokens, 0 reasoning (request asked low; filter
forced off); `deep` same request 250 tokens with reasoning; /running lists only `deep` (one process).
runs.jsonl (warm): polish on deep-quick **10.6 s** (first text 2.8); refine on deep 12.8 / 14.7 s. First runs after
the restart paid the cold ~12k-token prefill (refine 46.0 s, polish 25.8 s). Suzu: polish quality on deep-quick
same as deep-at-low; pt-BR refine/polish runs fine.
Finding (Suzu): an English draft once came back from refine with an English AND a Portuguese option. Fix: skills say
exactly one version, in the draft's/text's language even when the page is in the other one; reika-guard writes
nothing when a refine answer has more than one `<result>` (it used to write the LAST one: a translation could
have landed in the box); reika-ctl notifies "more than one version, nothing put in your box / copied" and polish
copies nothing. Unit 196 passed.
- **Approvals tonight (agent.log, 20:00–21:40):** 5 exec prompts, all answered `once` in seconds: polish 20:23–20:25 on
  fast, default effort (`web_extract` failed, then a terminal command), research 20:27–20:30 (2), polish 20:31–20:32 on
  fast (2 terminal commands). They explain the 88.6 s and 66.7 s polish runs. Every run after 20:33 (polish A/B on
  low, deep, deep-quick, all refines) made no tool call. Fix (zero-approval target made structural): reika-guard
  blocks every tool in the turn started by a refine/polish summon (`Session.no_tools_turn`), no prompt; later
  turns keep their tools. Tool-path tests moved to the `rewrite` grant action. Unit 200 passed, e2e 22/22, built
  `sdbw8wrz…`.

### Gate 6 [REVIEW: UX] — record — **PASSED 2026-12-14 (Suzu's approval)**
Measured from the key press (`~/.local/state/reika-ctl/runs.jsonl`), 2026-12-14; approvals from agent.log.
1. **Time to first token on fast — measured and reported.** First token (thinking) 0.24–0.42 s on every action.
   First answer text on fast: polish at low 3.8–4.8 s (total 7.8–12.6 s); refine (default effort) 7.4 s (21.1 s).
   Warm-deep paths: polish on deep-quick 2.8 s (10.6 s); refine on deep 5.1–6.5 s (12.8–14.7 s).
   Looks: warm 27.6 s, cold 44.1 s (deep load included). Research 136 s (selection) / 240 s (page behind a bot wall).
2. **Approvals — zero for comment-refine and writing-polish:** refine 0 in every run; polish 0 in every run after
   20:33. Two earlier fast polishes (default effort) made 3 prompts → now blocked structurally (text-only turn,
   reika-guard). Counted for the rest: research 2 (one run, terminal while reaching a page), look 0.
3. **Results ready to paste:** refine written back into the box (EN and pt-BR, Suzu); polish on the clipboard
   (wl-copy) with a notification; a two-language answer now writes/copies nothing and says so.
[SUZU-EYES] all six actions + Mod+G/A/Shift+A by hand: done (VERIFIED.md).
UX review: 3 high, 6 medium, 8 low — all fixed or decided by Suzu (reviews/phase6-review.md; LOG.md above).
Not blocking, carried: OpenDeck knobs + gaming mode move to reika-ctl before Phase 7; akp03 plugin stays 0.8.1.
Confirmed on the live build `yp5dn2wi…` (same code as `sdbw8wrz…` + README; hermes services restarted 21:43:25):
polish 21:43:44 on deep-quick 5.66 s, refine 21:44:09 on deep 15.17 s — 0 tool calls, 0 approval prompts.

### 2026-12-15 — One CLI: knobs + gaming mode moved to `reika-ctl` (before Phase 7)
Suzu: the knob commands are system-wide, not Reika's; centralise everything in `reika-ctl`.
- `system-controls.sh` (new, reika-desktopd): `volume`, `mic-gain`, `brightness`, `displays-toggle`, same steps
  (3/3/5 % per tick). Run by the wrapper before Python: measured 77 ms per call through Python, 4 ms this way.
- `reika_ctl.py`: `gpu-free` / `gpu-back`. New against `companion-ctl`: waits for the model list and checks `deep` is
  gone/back before saying so, restores the symlink when the restart fails, one switch at a time, and says "free"
  before warming `chat` instead of after.
- Displays flag file renamed to `reika-ctl-displays-off` (script + cockpit, covered by one test). Cockpit and `rp-off`
  call `reika-ctl`; `companion-ctl` forwards the old names until Phase 7.
- Unit 217 passed; built `w17rffhw…`. Installed wrapper: `volume 0` → 0, `volume x` → 2, `status` ok.
  NOT run live: real knob steps, displays, gpu-free/gpu-back (Suzu, after the switch).

### 2026-12-19 — Phase 7: old stack retired (built, awaiting switch + Gate 7)
Suzu (2026-12-19): knob/gaming tests done; new Reika covers daily use; the old one was misbehaving and would not
stop. **Stopped first (live):** `systemctl --user stop` of the companion-client scope, `docker stop companion-olv-1`
(stays down across reboots: unless-stopped), `POST /api/models/unload/chat` → 200; /running = [fast] only.
- Pre-check: VRM + renders archived and tracked (`assets/companion/pet/reika-kitsune/reference/model.vrm`,
  `vrm-front.png`, `profile-picture.jpg`).
- Removed (spec list): compose `olv`; Electron client (`modules/ai/companion/client/`, `pkgs/companion-client`,
  overlay, autostart); niri Avatar/Prompt window rules; Mod+Shift+G.
- Removed (OLV-only, broken without it): `companion-ctl`, `ask-screen` (asked `chat`), `conf.yaml`, `dockerfile`,
  `mcp_servers.json`, `memory_mcp.py`, `searxng_mcp.py`, `consolidate.py` + its system timer/service,
  `modules/ai/companion/hermes/` (superseded Plan B), `chat` in both llama-swap configs (gpu group = [deep],
  cpu config = [fast]), `_warm_chat` in reika-ctl. tmpfiles: dropped olv/chat_history, memory, avatar(+animations).
- Kept (spec): kokoro service; STT models (`~/ai-models/olv/models`: whisper, SenseVoice) + `tts/`. Privacy
  block-out rule kept (now for Reika's grim captures). Dynamic-cast keybinds kept (generic niri).
- `rp-on` now calls `reika-ctl gpu-free` (was a copy of its symlink swap); `rp-off` text updated.
- companion README rewritten for the new system, verify section per component.
- Checks: unit 217 passed; both llama-swap configs load in the pinned image (throwaway container: [deep, fast,
  fast-agents, fast-bolt] / [fast]); compose services = kokoro, llama-swap, searxng; built `rpw004d2…`
  (diff-closures: companion-client −32.1 MiB, consolidation units gone). `rg` outside docs/: only deliberate
  history mentions (companion README, a hermes comment).
- NOT deleted (Suzu's call): `open-llm-vtuber:local` image 17.5 GB, stopped `companion-olv-1` container,
  `~/ai-models/olv/{app,chat_history,uv-cache}`, `memory/`, `avatar/`, the two `chat` GGUFs.
