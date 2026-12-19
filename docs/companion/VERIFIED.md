# VERIFY ledger

Every claim in `SPEC.md` marked **VERIFY**, checked against the Hermes source at a named revision.
Format: claim · file and line · what was found · date.

Nothing here is checked against the website or from memory.

---

## Revisions used

| Label | Revision | Date | Why |
|---|---|---|---|
| `REV-A` | `5d3723e1172ed3b86eb57f456b1b7b7543e33ef5` | 2026-11-08 | first Phase 0 reading (spec v1) |
| `REV-B` | `d29961679cdf588f89b35ae3e074463b3afa0e9d` | 2026-11-10 | the revision spec v3 and the art package were written against |
| `REV-C` | `a9994c56650480a17dd16d448819010c86a986d9` | 2026-12-06 | upstream HEAD at the time of this reading; **the revision proposed for pinning** |

`REV-B..REV-C` is **16,956 commits** over 26 days. Upstream moves at roughly 650 commits/day; treat
every reading as perishable and re-check on any bump.

---

## Pet format (spec v3 Phase 5)

**The entire pet format is byte-identical between `REV-B` and `REV-C`.**

```
git diff --stat d29961679cdf..a9994c56 -- agent/pet/
 agent/pet/generate/atlas.py |  2 +-
 agent/pet/manifest.py       |  4 ++--
 agent/pet/store.py          | 12 ++++++++----
```

`agent/pet/constants.py`, `agent/pet/state.py` and `agent/pet/render.py` show **zero diff**. The three
files that did change touch only the petdex *download* path: `tools.url_safety` moved to
`utils.url_safety`, plus two `assert pet is not None` type narrowings in `install_pet` /
`register_local_pet`. Nothing in local pet loading, `spritesheetPath` resolution, or geometry.

Consequence: the art package's `constants.json`, written against `REV-B`, needs **no change** at `REV-C`.

| Claim (SPEC.md Phase 5 "Format") | Evidence at `REV-C` | Result |
|---|---|---|
| Atlas 1536×1872, 8 cols × 9 rows, cells 192×208 | `agent/pet/constants.py:15-16` `FRAME_W=192`, `FRAME_H=208`; `CODEX_STATE_ROWS` has 9 entries; 8×192=1536, 9×208=1872 | **confirmed** |
| 6 frames per state, uniform; 1100 ms loop | `constants.py:18` `FRAMES_PER_STATE = 6`; `:19` `LOOP_MS = 1100` | **confirmed** |
| Row order idle, running-right, running-left, waving, jumping, failed, waiting, running, review | `constants.py` `CODEX_STATE_ROWS` | **confirmed** |
| Trailing blank frames trimmed by the renderer | `tui_gateway/server.py:1704` ships `framesByRow` from `_pet_row_frame_counts`, and `framesByState` from `render.state_frame_counts` | **confirmed** — counts are derived per row from the sheet, not assumed |
| `pet.json` carries `id`, `displayName`, `description`, `spritesheetPath`; sheet may be `.webp` or `.png` | `agent/pet/store.py` `_read_pet_json` / `_write_pet_json`; `:87-88` honours `spritesheetPath`, else probes conventional names | **confirmed** |
| Default `display.pet.scale` is 0.33 | `constants.py:25` `DEFAULT_SCALE = 0.33` (bounds `MIN_SCALE = 0.1`, `MAX_SCALE = 3.0`) | **confirmed** |

---

## Phase 0 feasibility probes (spec v3)

### Probe 1 — desktop app packaged for Linux — **PASS**

`nix/packages.nix:99` → `desktop = full.hermesDesktop;`, so the flake exposes
`packages.<system>.desktop` for `x86_64-linux`. `nix/desktop.nix` is an Electron build wrapped with
`makeWrapper`, taking `extraEnv` and `extraRun` as package arguments.

It fits a declarative setup **without Home Manager**. The HM module (`nix/homeManagerModules.nix:74-125`)
is only a thin wrapper that sets four things, all reproducible in a NixOS module:

- `HERMES_HOME` — a GUI launcher reads no shell profile, so the value must be baked in;
- `HERMES_MANAGED` — makes the CLI refuse config edits and name the rebuild command;
- `HERMES_DESKTOP_REMOTE_URL = http://<backend.host>:<backend.port>`;
- `HERMES_DESKTOP_REMOTE_TOKEN` — read from `backend.sessionTokenFile` at **start time** via `extraRun`,
  never `--set`, because `makeWrapper` writes a `--set` value into the world-readable store.

The two remote variables travel together or the desktop resolver throws.

Note for Phase 2: `nix/nixosModules.nix` contains **zero** occurrences of "desktop" — the app exists only
in the HM module, so the wrapper above is work the spec does not currently list.

### Probe 2 — floating pet on Linux/Wayland — **PASS, with two caveats**

The overlay is its own window, not an in-app layer. `apps/desktop/electron/main.ts:11980`
`spawnPetOverlayWindow` creates a `BrowserWindow` with `frame: false`, `transparent: true`,
`alwaysOnTop: true`, `backgroundColor: '#00000000'`, `focusable: false`, `skipTaskbar: !IS_MAC`.

**No macOS-only code blocks Linux.** `grep` for `darwin` / `process.platform` / `isMac` across
`apps/desktop/src/app/pet-overlay/` and `apps/desktop/src/components/pet/` returns nothing. The two
macOS-specific window options are conditional: `type: IS_MAC ? 'panel' : undefined` and
`hiddenInMissionControl: IS_MAC`.

**Caveat 1 — click-through is disabled on Linux, deliberately.**
`apps/desktop/electron/pet-overlay.ts:32`:

```python
export const petOverlayClickThrough = (platform = process.platform) => platform !== 'linux'
```

Its docstring: *"`setIgnoreMouseEvents(true, { forward: true })` only forwards pointer moves on
macOS/Windows; on Linux an ignoring overlay never hears the cursor re-enter the sprite, so it stays a
solid window (the X11 HUD makes the same call)."* So the popped-out pet is a **solid rectangle** that
eats mouse events across its bounds — not a per-pixel-transparent sprite. Everything else (drag,
single-click composer, double-click, Alt+wheel) still works.

**Caveat 2 — Niri is not special-cased, and Wayland owns placement.**
`website/docs/user-guide/desktop.md` states that on native Wayland the compositor owns window placement;
HUD tap-to-summon is unavailable and snap-to-pointer is a no-op. **Hyprland** is handled explicitly
(the HUD is floated and pinned over its IPC after mapping, *"otherwise Hyprland tiles it like any other
window, `always-on-top` is ignored, and compositor drag does nothing"*). There is no equivalent for
Niri. Expect `alwaysOnTop`, `x`/`y` and `movable` to be requests the compositor may ignore, and plan on
our own Niri window rules for both the HUD and the popped-out pet.

Neither caveat fails Decision 2. Both are Phase 5 placement work, not blockers.

### Probe 3 — which `HERMES_HOME` the pet is read from — **confirmed as the spec states**

The **gateway** reads the sheet and ships the bytes; the desktop app never touches the file.
`tui_gateway/server.py:1696-1706`, in `_pet_sprite_payload`:

```python
raw = pet.spritesheet.read_bytes()
mime = "image/png" if pet.spritesheet.suffix.lower() == ".png" else "image/webp"
payload = {
    "slug": ..., "displayName": ..., "mime": mime,
    "spritesheetBase64": base64.standard_b64encode(raw).decode("ascii"),
    "spritesheetRevision": ..., "frameW": constants.FRAME_W, "frameH": constants.FRAME_H,
    "framesPerState": constants.FRAMES_PER_STATE, "framesByState": frames_by_state,
    "framesByRow": ..., "loopMs": constants.LOOP_MS, "scale": scale, "stateRows": ...,
}
```

**This resolves the cross-user problem** flagged in the spec-v1 Phase 0 reading: with Hermes as a service
user and the app running as Suzu, the app needs **no filesystem access** to the service's `pets/`. The
pet is installed once into the service's `HERMES_HOME/pets/reika-kitsune/` and served over the API.

Thumbnails confirmed to live **outside** the pet directory: `agent/pet/store.py:69-70` —
*"Cached thumbnail for *slug* (lives OUTSIDE the pet dir, under `pets/.thumbs/`)"* — so `pets/` itself
must stay writable by the service user, while `pets/reika-kitsune/` may be a read-only store link.

### Probes 4, 5, 6 — **confirmed**, see the pet-format table above.

Probe 6 scaling filter: the desktop canvas draws with smoothing on
(`apps/desktop/src/components/pet/pet-sprite.tsx`); terminal surfaces resample with Lanczos
(`agent/pet/render.py`). Default scale 0.33. Plan A's `scale × devicePixelRatio = 1` condition stands.

---

## Carried forward from the spec-v1 reading at `REV-A`

Re-check these at `REV-C` when the phase that needs them starts.

| Claim | Evidence at `REV-A` | Result |
|---|---|---|
| Hermes rejects context windows below 64,000 at startup | `MINIMUM_CONTEXT_LENGTH = 64_000` (`agent/model_metadata.py:277`); `_enforce_minimum_context` raises `ValueError` (`agent/agent_init.py:1905-1944`). For a local endpoint the window is the server's `-c`. | **confirmed** — today's `-c 32768` means Hermes will not boot |
| A 64k window compacts almost continuously | `ContextCompressor._compute_threshold_tokens` (`agent/context_compressor.py:2765-2798`) floors the trigger at `MINIMUM_CONTEXT_LENGTH`; at a 65,536 window that floor exceeds the window, so it is capped at 85% of the effective input budget | **confirmed** — 64k is a floor to clear, not a target |
| The compression model must clear 64k independently | `agent/conversation_compression.py:2089-2096` | **confirmed** |
| `auxiliary.compression.model: ""` means "main provider and main model" | `website/docs/user-guide/configuration.md:1150` | **confirmed** — bears directly on the residency conflict (see `LOG.md`) |
| `container.enable` pulls `ubuntu:24.04` at runtime | `nix/nixosModules.nix`, `container.image` default | **confirmed** |
| Service-user defaults | `user` = `group` = `"hermes"`, `createUser` = `true`, `stateDir` = `/var/lib/hermes` | **confirmed** — the spec's "dedicated service user" needs no extra config |
| The `docker` terminal backend skips dangerous-command checks | `tools/approval.py:1124`; `tools/approval_detection.py:90` | **confirmed** |
| Plugin hooks `pre_tool_call` / `post_tool_call` / `transform_tool_result` / `pre_llm_call` exist | `agent/agent_runtime_helpers.py:2457`, `:2480`; `agent/context_engine.py:132`; `agent/turn_finalizer.py:595`. Manifest is `plugin.yaml`. | **confirmed** |
| `gateway.platforms.api_server.model_routes` | `gateway/platforms/api_server.py:1785` `_parse_model_routes`: alias → `{model, provider?, api_key?, base_url?}` | **confirmed** |
| mem0 is no longer in-tree | `CONTRIBUTING.md:72` — in-tree providers closed at `byterover` + `retaindb`; mem0, honcho, openviking, hindsight, holographic moved to the plugin catalog. Built-in memory is `MEMORY.md` / `USER.md`. | **confirmed** |
| Noctalia 5.x is native, not Quickshell | `noctalia-5.1.0/bin/.noctalia-wrapped` is an ELF linking `libGLESv2.so.2`; no Qt in its closure | **confirmed** — the "Quickshell based" comment in `flake.nix` is stale |

### Still open, deferred to the phase that needs them

- Whether `pre_tool_call` hooks fire under the `docker` terminal backend. Dispatch sits in the tool-call
  path *above* the backend, so they should — to be **proved** in Phase 3, not assumed.
- llama-swap's residency schema at its pinned version (Phase 1) — see the residency conflict in `LOG.md`.
- Whether the hardened native unit can reach loopback for `reika-desktopd` (Phase 3).
- Hermes' skill format (Phase 6).
- Zen's acceptance of unsigned extensions (Phase 4).
- `DP-1`'s output scale in Niri and the `devicePixelRatio` the app reports (Phase 5, Plan A).

---

## Phase 1 — llama-swap and llama.cpp (2026-12-06)

Checked against what is **actually running**, not a tag: `companion-llama-swap-1`, image
`ghcr.io/mostlygeek/llama-swap:vulkan`, digest `sha256:d58b9ee04082…`.

| Thing | Value | How |
|---|---|---|
| llama-swap | **v235** (`c59816b`), built 2026-07-03 | `docker exec … /app/llama-swap --version` |
| llama.cpp | **b9879**, built 2026-07-06 | image label `org.opencontainers.image.version` |
| Entrypoint | `/app/llama-swap -config /app/config.yaml` | `docker image inspect` |

**The image tag is not pinned.** `docker-compose.yml` uses `ghcr.io/mostlygeek/llama-swap:vulkan`, a
moving nightly tag, which conflicts with the repo convention "explicit version pins for images and
models". Upstream publishes pinned tags in the form `v166-cuda-b6795` (README), so a pinned
`vNNN-vulkan-bNNNN` equivalent exists. Flagged for a decision; not changed.

### `--parallel` and `--jinja` (spec Phase 1 VERIFY)

```
-np,   --parallel N     number of server slots (default: -1, -1 = auto)
--jinja, --no-jinja     whether to use jinja template engine for chat (default: enabled)
```

- **`--parallel` defaults to `-1` (auto)**, not a fixed count. The spec's concern is real but its
  premise is slightly off: the danger is not a fixed default of 4, it is that the slot count — and
  therefore the per-slot context — is **non-deterministic**. Pin `--parallel 1` on both models and
  confirm `n_ctx_per_seq` in the load log.
- **`--jinja` is already the default at b9879.** The explicit flag in the existing configs is correct
  but redundant. Keep it: explicit beats inherited, and the default could flip back.

### Residency schema — **resolved; the design works at v235**

v235 exposes both a legacy top-level `groups:` and a canonical `routing:`. The spec warned the schema
had changed. What the source actually says (`internal/config/config.go:120-129`):

```go
// routing is the canonical source for swap/scheduling configuration.
Routing RoutingConfig `yaml:"routing"`

// Groups and Matrix are permanent backwards-compat input fields for the
// legacy top-level `groups:`/`matrix:` keys. They are normalized into
// Routing by LoadConfigFromReader. New code must not read them directly.
Groups map[string]GroupConfig `yaml:"groups"`
```

**Decision: use the legacy top-level `groups:`.** It is documented as *permanent*, it is normalized
into `Routing` by the config loader so both entrypoints honour it, and it is the simpler surface. The
canonical `routing:` key is consumed by `cmd/newrouter`, whose own `docs/newrouter-todo.md` says it has
not reached feature parity with the shipping entrypoint ("Everything below is missing or only partially
implemented"). The image runs the legacy entrypoint. A config must not use both styles.

`groupsConfig` fields (`config-schema.json`), defaults in `config.go:86-87`:

| Field | Default | Meaning |
|---|---|---|
| `swap` | `true` | within the group, only one model runs at a time |
| `exclusive` | `true` | loading a model here unloads **all other groups** |
| `persistent` | `false` | **prevents other groups from unloading this group's models** |

The unload decision, `internal/router/group.go:84-96`:

```go
case og == tg && tgCfg.Swap:                 // same group + swap -> unload
case og != tg && tgCfg.Exclusive:            // other group + target is exclusive ->
    if ogCfg := …Groups[og]; !ogCfg.Persistent {   // ...unless that group is persistent
```

So **`persistent: true` on the resident group is exactly the guarantee Gate 1 asks for**: loading
`deep` cannot unload `fast`, even if the `deep` group is left at the default `exclusive: true`. Setting
`exclusive: false` on both groups is belt-and-braces and avoids relying on a path the source itself
flags as a backwards-compatibility gotcha.

Shape to use:

```yaml
groups:
  resident:            # fast, on CPU
    persistent: true   # nothing may unload it
    exclusive: false   # loading it unloads nothing else
    members: ["fast"]
  gpu:                 # deep, on GPU
    persistent: false
    exclusive: false
    members: ["deep"]
```

`persistent` "does not affect individual model behaviour", so a model's own `ttl` still applies —
`fast` needs `ttl: 0`.

### Model geometry — measured from the GGUF headers, not estimated

Header-only read (no tensors loaded, running stack untouched). Both models are `qwen3moe` /
`qwen3vlmoe`, **gguf v3, 579 tensors**:

| | Qwen3-30B-A3B-Instruct-2507 abliterated | Qwen3-VL-30B-A3B abliterated |
|---|---|---|
| layers | 48 | 48 |
| n_head / n_head_kv | 32 / 4 | 32 / 4 |
| key_length / value_length | 128 / 128 | 128 / 128 |
| experts (total / active) | 128 / 8 | 128 / 8 |
| **native context** | **262,144** | **262,144** |
| KV f16 @ 64k / 128k | 6.00 / 12.00 GiB | same |
| **KV q8_0 @ 64k / 128k** | **3.00 / 6.00 GiB** | **3.00 / 6.00 GiB** |
| | 48.0 KiB/token at q8_0 | 48.0 KiB/token at q8_0 |

Both natively train to 262k, so **64k needs no rope scaling** on either. The spec's worked example
(a dense 4B at ~147 KiB/token f16, ~9.7 GB at 64k) is 3× more expensive per token than these MoEs,
because GQA with 4 KV heads is far cheaper than 8.

### Host budget

| | Value |
|---|---|
| RAM | **125 GiB total, ~112 GiB available** |
| CPU | AMD Ryzen 9 5900XT, 16 cores / 32 threads |
| VRAM | 16,304 MiB (unchanged) |

With `fast` on CPU, its memory is no longer a constraint: weights (~17.3 GB) plus a 128k q8_0 KV
(6 GiB) is ~24 GB out of 112. **The binding constraint on `fast` is CPU throughput, not memory** — and
in particular prompt-processing speed on a large Hermes system prompt, which is the real Gate 1 risk.

### Qwen4-35B-A3B — blocker found (2026-12-06)

Suzu proposed `unsloth/Qwen4-35B-A3B-GGUF` as the deep model (released the week of 2026-12-01, so it
postdates spec v3). Checked before downloading anything.

| Question | Answer |
|---|---|
| Vision? | **Yes.** "Image-Text-to-Text", "Causal Language Model with Vision Encoder" |
| mmproj for llama.cpp? | **Yes**, at the repo root: `mmproj-F16.gguf` (899 MB), also BF16 and F32 |
| Native context | **1,048,576** — 64k is trivial |
| GGUF architecture | **`qwen4exp`** (tagged `qwen4_moe`) |
| Size, UD-Q4_K_M | **35.2 GB** (there is no plain `Q4_K_M`; unsloth ships UD- variants only) |
| Parameters | "35B with 3B activated, **plus 20B n-gram embedding and 2B MTP**"; hub reports **56B** |

**Blocker: our llama.cpp cannot load it.** Verified by direct inspection of
`/app/libllama.so.0.0.9879`, with a passing control (`qwen3moe` and `qwen3vlmoe` are found in the same
file, so the method works):

```
qwen4exp -> 0   qwen4moe -> 0   qwen4_moe -> 0   qwen4 -> 0
known: qwen2 qwen2moe qwen2vl qwen3 qwen3moe qwen3next qwen3vl qwen3vlmoe qwen35 qwen35moe
```

**Upstream does support it.** `LLM_ARCH_QWEN4EXP` is present in `src/llama-arch.h:54` at llama.cpp
HEAD `0c602eb` (2026-12-06), along with ~16 `qwen4exp`-specific tensor types (`LLM_TENSOR_HC_*`,
`LLM_TENSOR_PLE_*`, `LLM_TENSOR_SSM_BETA_ALPHA_CAT`). So adopting Qwen4 requires bumping llama.cpp from
**b9879 (2026-07-06)** to a current build — a five-month jump that also replaces the engine under the
currently-running Reika.

**Three corrections to the premise "just download the model and change parameters in llama":**

1. It needs a **llama.cpp bump**, not just parameters. And because `docker-compose.yml` pins the moving
   tag `:vulkan`, bumping means pulling a new nightly that also changes the engine for the running OLV
   stack — which the spec's stop rules say to leave alone until Phase 7.
2. The download is **~36 GB**, not ~18: UD-Q4_K_M at 35.2 GB plus a 0.9 GB mmproj. Against 16,304 MiB
   of VRAM that means nearly every expert offloaded to CPU, so it will be **slower than the current
   deep model**, not faster. It fits comfortably in 112 GiB of RAM.
3. The `engram` (20B n-gram embedding) and `MTP` (2B multi-token prediction) components are separate
   repo folders and new mechanisms. Whether they need their own files, flags or further llama.cpp
   support was **not** established and would need its own verification.

None of this makes Qwen4 a bad choice — it makes it **its own step**, not a rider on Phase 1.

### llama.cpp / llama-swap bump target (2026-12-06)

Suzu approved bumping llama.cpp and **withdrew the spec's "leave the running OLV stack untouched"
stop rule** — Reika may be stopped and may break until the new stack is up.

**Pinned combo tags are not an option for current builds.** Enumerated all 1,389 tags on
`ghcr.io/mostlygeek/llama-swap` (paginated; a single request caps at 1,000 and returns the *oldest*).
Tag shapes: `vN-{vulkan,cuda,intel,musa,cpu}-bN` (+`-non-root`), plus the moving `:vulkan`. The newest
pinned **vulkan** tag is `v182-vulkan-b7653` — llama.cpp b7653, *older* than the b9879 we already run.
llama-swap itself is at v279. So the versioned-combo tags were discontinued around v182 and the only
way to get a current vulkan build is the moving `:vulkan` tag.

**Therefore pin by digest**, which is a stronger pin than a tag anyway:

| | Current (running) | Bump target |
|---|---|---|
| digest | `sha256:d58b9ee04082…` | **`sha256:8680b27fc64451cdae708bf35cdc54f9a4b16754a1d82367767564351e6c796c`** |
| llama.cpp | b9879 (2026-07-06) | **b13024** (rev `2ed8d09`, 2026-12-06) |
| image built | 2026-07-06 | 2026-12-06T18:03Z |
| entrypoint | `/app/llama-swap -config /app/config.yaml` | same **plus `-watch-config`** (config hot-reload — new) |

**b13024 knows 185 architectures.** Verified by reading `LLM_ARCH_NAMES` in `src/llama-arch.cpp` at
that exact revision. Relevant entries, all present: `qwen4exp`, `qwen35`, `qwen35moe`, `qwen3`,
`qwen3moe`, `qwen3vlmoe`, `gemma4`, `gemma3n`, `nemotron_h`, `phi3`, `llama`.

Decisive for the deep model: `{ LLM_ARCH_QWEN4EXP, "qwen4exp" }` at `llama-arch.cpp:50`, with
handling at `:1518` and `:1551`. **Pulling the current `:vulkan` image unblocks Qwen4.**

### Qwen4-35B-A3B — official model card (2026-12-06)

Read from `Qwen/Qwen4-35B-A3B`, correcting the earlier reading of the unsloth repo.

| | Value |
|---|---|
| Parameters | 35B total / **3B activated**, + 20B n-gram embedding + 2B MTP; safetensors metadata says **57B** |
| Layers | **40**, hidden dim 2048 |
| Attention | **Hybrid.** Qwen Sparse Attention: 16 Q / **2 KV** heads, head_dim **256**. Gated DeltaNet (linear): 32 V / 16 QK heads, head_dim 128. Indexer: MQA, 4 Q heads / 1 shared K head |
| N-gram embedding | "10,000,000 (bigrams/trigrams at layer 2)" |
| Context | **1,048,576 natively** |
| Vision | **Yes** — "Causal Language Model with Vision Encoder"; image and video examples |
| MTP | "1 layer, trained with multi-steps"; the card does not say whether it is optional at inference |
| Requirements | None stated; "the latest framework versions" |

**Two corrections worth recording.**

1. *"More or less the same as Qwen3 30B-A3B"* — only in parameter count. Architecturally it is a
   **hybrid linear-attention model** (Gated DeltaNet + sparse attention), not a standard transformer
   MoE. Practical upshot: with only **2 KV heads**, and linear-attention layers that carry a
   constant-size state instead of a growing KV cache, **its KV cost at 64k is far below** the 3.00 GiB
   the Qwen3 MoEs need. Context is close to free on this model.

2. *"The 20B n-gram embedding is stored and read from SSD"* — **the official card does not say this.**
   Its only related claim is that the architecture improves quality "without extra compute or
   accelerator memory overhead", i.e. not on the GPU. In llama.cpp the PLE table is an ordinary
   model-level tensor (`llama-model.cpp:493,649` only concern multi-GPU split policy); there is **no
   SSD-streaming feature**. What makes the claim effectively true is **mmap**: llama.cpp defaults to
   `LLAMA_LOAD_MODE_AUTO` → `use_mmap = true` (`llama-model-loader.cpp:564`), so a rarely-touched 20B
   table is paged from the NVMe by the OS rather than held resident.

   **This matters concretely: `llama-swap.yaml` currently passes `--no-mmap`**, which would defeat
   exactly that behaviour and force all ~35 GB into RAM. Drop `--no-mmap` for Qwen4.

**Quantizations available** (unsloth; there is no plain `Q4_K_M`): UD-Q4_K_M 35.2 GB,
UD-IQ4_XS 32 GB, UD-Q3_K_XL 30.9 GB, UD-IQ3_S 29.8 GB, UD-Q4_K_XL 36.2 GB. Plus `mmproj-F16.gguf`
899 MB. Against 16,304 MiB of VRAM no 4-bit variant fits on the GPU, so the split is governed by
`--n-cpu-moe` and mmap regardless of which of these is chosen. Other quantizers were not surveyed.

### Quantizer survey + fast-model shortlist (2026-12-06)

All repos confirmed to exist via the HF API (`/api/models`, `/tree/main?recursive=1`); sizes are the
API's own, not estimates. Every benchmark claim below came from a web search and is **unverified** —
treated as a lead, not a fact.

**Qwen4-35B-A3B quantizers.** 19 GGUF repos exist. The three serious ones:

| Repo | Q4 variant | Size | mmproj | Notes |
|---|---|---|---|---|
| **`ggml-org/Qwen4-35B-A3B-GGUF`** | Q4_K_M, 3 shards | **32.90 GB** | `mmproj-…-Q8_0` 0.61 GB | **the llama.cpp org's own**; `mtp-` is a *separate optional file* |
| `unsloth/Qwen4-35B-A3B-GGUF` | UD-Q4_K_M | 35.2 GB | `mmproj-F16` 0.90 GB | most-downloaded; UD dynamic quants often better quality-per-bit |
| `bartowski/Qwen4-35B-A3B-GGUF` | — | not surveyed | — | 256k downloads |

`ggml-org` also publishes Q2_K (27.86 GB) and Q8_0 (49.00 GB). **MTP ships as its own file**
(`mtp-…-Q4_0` 1.09 GB / `Q8_0` 2.01 GB / `BF16` 3.76 GB), which answers the open question from the
model card: **MTP is opt-in at inference** and can simply be left out at first.

A sibling repo `ggml-org/Qwen4-35B-A3B-GGUF-old` exists alongside the current one, which implies the
conversion was revised after release — a reason to prefer the current `ggml-org` repo over an early
third-party conversion for a brand-new architecture.

**Also found, relevant to this build:** abliterated Qwen4 GGUFs exist
(`orcarouter/Qwen4-35B-A3B-abliterated-GGUF`, `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF`), as do
**Strata** builds (`strata-engine/Qwen4-35B-A3B-Strata`, `SC117/Qwen4-35B-A3B-abliterated-Strata`) —
Strata being one of the projects Suzu mentioned wanting to look at later.

**Fast-model shortlist** (small dense, CPU-only; arch support verified against b13024):

| Candidate | Repo | File | Size | Arch |
|---|---|---|---|---|
| Qwen3.5-4B | `unsloth/Qwen3.5-4B-GGUF` | `Qwen3.5-4B-Q4_K_M.gguf` | **2.74 GB** | `qwen35` ✅ |
| Agents-A1-4B | `InternScience/Agents-A1-4B-Q4_K_M-GGUF` | `Agents-A1-4B-Q4_K_M.gguf` | **2.71 GB** | `qwen35` ✅ |
| Nemotron 3.5 Bolt E4B | `unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF` | `…-UD-Q4_K_XL.gguf` | **5.06 GB** | `gemma4` ✅ |

Agents-A1-4B is published by InternScience themselves. Nemotron Bolt E4B is also multimodal (it ships
mmproj files); vision is not needed for `fast`, so its mmproj is skipped. Phi-4-mini was dropped — only
one notable GGUF repo, and the search surfaced mostly Phi-3 instead, so Bolt E4B is the stronger
non-Qwen entry.

### MEASURED memory, llama.cpp b13024, `-c 65536 --parallel 1` (2026-12-06)

Measured by running `llama-server -lv 10` directly in the container and reading its own load log.
**Supersedes every KV figure estimated earlier in this document.**

| Model | arch | params | weights | KV cache @64k | recurrent | total |
|---|---|---|---|---|---|---|
| Qwen3.5-4B | `qwen35` | 4.21 B | 2603.50 MiB | **2048.00 MiB** (8 layers) | 50.25 MiB | ~4.59 GiB |
| Agents-A1-4B | `qwen35` | 4.21 B | 2572.86 MiB | **2048.00 MiB** (8 layers) | 50.25 MiB | ~4.56 GiB |
| Nemotron Bolt E4B | `gemma4` | — | ~2572 MiB (split) | **1064.00 MiB** total | — | ~3.55 GiB |
| Qwen4-35B-A3B | `qwen4exp` | **55.52 B** | **31,363 MiB** | **1600.00 MiB** | 63.09 MiB | ~32.2 GiB |

`n_slots = 1, n_ctx_slot = 65536` on every one — **`--parallel 1` verified** to give the full window
per slot (spec Phase 1 VERIFY).

**Every estimate in the earlier "Model geometry" table was wrong, and wrong in the same direction.**

| Model | estimated KV f16 @64k | measured | overestimate |
|---|---|---|---|
| Qwen3.5-4B / Agents-A1-4B | 8.00 GiB | 2.00 GiB | **4×** |
| Nemotron Bolt E4B | 10.50 GiB | 1.04 GiB | **10×** |
| Qwen4-35B-A3B | 5.00 GiB | 1.56 GiB | **3.2×** |

Cause: the spec's formula (`2 × layers × kv_heads × head_dim × bytes × ctx`) assumes **every layer runs
full attention**. No model in this shortlist does:

- **Qwen3.5-4B / Agents-A1-4B** — only **8 of 32** layers have a KV cache; the other 24 are recurrent
  (`llama_memory_recurrent`, 50.25 MiB regardless of context length). The load log labels them
  `llama_kv_cache: layer N: filtered`.
- **Nemotron Bolt E4B** — **sliding-window**: 4 layers at the full 65,536 cells (1024.00 MiB) plus
  20 layers at only **1024 cells** (40.00 MiB). Context length barely moves its KV.
- **Qwen4-35B-A3B** — two caches: 10 layers K+V at 65,536 cells (1280.00 MiB) and 10 layers **K-only**
  (320.00 MiB, the sparse-attention indexer), plus 40 recurrent Gated DeltaNet layers (63.09 MiB).

**Lesson to carry forward: the spec's KV formula is obsolete for 2026-generation models**, and the
spec's own instruction — "record the KV size llama.cpp prints at load; do not estimate when you can
measure" — is the only reliable method. Any future candidate must be measured, not computed.

**Consequences.**

- Context is nearly free on all four. A `fast` candidate at **128k** would cost roughly 4 GiB of KV,
  not 16 — so the earlier worry that 64k forces constant compaction can be bought off cheaply.
- `fast` on CPU needs **under 5 GiB of RAM** including KV, against 112 GiB available. Memory is a
  non-issue; **CPU throughput and prefill latency remain the only real questions.**
- Qwen4's **31.4 GiB of weights against 16,304 MiB of VRAM** is the deep model's binding constraint —
  roughly 2× VRAM, so substantial `--n-cpu-moe` offload is required. Its KV, at 1.56 GiB, is not the
  problem. Note two of its four weight buffers exceed 4 GiB (15,418 and 10,986 MiB), so `--lazy-mode
  auto` applies to them and reads their rows from disk on demand.

### GPU fitting for the deep model — `--n-cpu-moe` is the wrong tool at b13024

The spec says to "re-tune `--n-cpu-moe` for the larger KV". b13024 has an automatic fitter that does
this better, and **it is disabled by pinning `-ngl`**. Three configurations measured, Qwen4-35B-A3B at
`-c 65536`, with 13.1–13.4 GiB of VRAM free:

| Flags | Vulkan0 used | VRAM free after | Verdict |
|---|---|---|---|
| `-ngl 999 --n-cpu-moe 40` | 5,008 MiB | 7,232 MiB | loads, but **wastes 7 GiB of VRAM** |
| `-ngl 999` (no `--n-cpu-moe`) | 22,225 MiB projected | **6 MiB**, `unaccounted -5848` | **overcommits by 5.8 GiB** — RADV spills to host rather than failing |
| **neither flag** | **11,436 MiB** | 1,128 MiB | **auto-fit; the right answer** |

With `-ngl 999` the fitter refuses to act:

```
common_fit_params: failed to fit params to free device memory: n_gpu_layers already set by user to 999, abort
```

Unpinned, it reasons its way to a split:

```
projected to use 22225 MiB of device memory vs. 13354 MiB of free device memory
cannot meet free memory target of 1857 MiB, need to reduce device memory by 10729 MiB
getting device memory data with all MoE tensors moved to system memory:
with only dense weights in device memory there is a total surplus of 6487 MiB
filling dense-only layers back-to-front:
-> Vulkan0 | 16384 = 1128 free + (11436 = 9056 model + 1663 context + 717 compute)
   Host    | 22452
```

**Plan diff: drop both `-ngl` and `--n-cpu-moe` from the deep model's command.** Beyond using 2.3× more
VRAM than the hand-tuned value, auto-fit re-decides **at every load** against whatever VRAM is actually
free — which is the correct behaviour on a workstation whose GPU is sometimes busy with a game or image
generation. A hand-tuned `--n-cpu-moe` is a constant that is wrong whenever conditions change, and the
overcommit case shows the failure is silent rather than loud.

Caveat: `unaccounted 3819 MiB` appears on Vulkan0 even in the good case, so the fitter's accounting is
not exact; it reserves a 1,857 MiB free-memory target to absorb that. Worth re-checking after any
engine bump.

### MEASURED throughput (2026-12-06)

Identical ~4.5k-token prompt to each, `max_tokens: 64`, `temperature: 0`, `--parallel 1 -c 65536`.
Fast candidates on CPU (`-ngl 0`, 16 threads); Qwen4 on GPU with auto-fit. Figures are llama.cpp's own
`print_timing` output.

| Model | where | prompt tokens | **prefill tok/s** | **generation tok/s** |
|---|---|---|---|---|
| Qwen3.5-4B | CPU | 4501 | 929 | **11.00** |
| Agents-A1-4B | CPU | 4742 | 1019 | **10.89** |
| Nemotron Bolt E4B | CPU | 4506 | 1024 | **9.92** |
| **Qwen4-35B-A3B** | **GPU (auto-fit)** | 4513 | 917 | **28.38** |

**The CPU-prefill worry was wrong — retract it.** It was raised twice as the thing most likely to kill
the CPU-resident design. CPU prefill measures **~1,000 tok/s**, so even a 10k-token Hermes system
prompt prefills in about 10 seconds, once, with prompt caching covering later turns. Prefill is a
non-issue.

**The actual problem is the opposite one: generation.** All three CPU candidates land at **10–11
tok/s**, while the deep model on the GPU reaches **28.4 tok/s** — roughly 2.6× faster — at comparable
prefill. Measured on the same machine, minutes apart.

**This inverts the premise of the fast/deep split.** "Fast" is not fast. What a CPU-resident small
model actually buys is *availability without touching the GPU*, at 11 tok/s; it does not buy
responsiveness, and on raw speed the 35B deep model beats all three 4B models outright. The three
candidates are also within noise of each other on speed (10–11 tok/s, ~1000 tok/s prefill), so speed
will not pick a winner between them — only the tool-call battery can.

Resource cost of each role, for the decision:

| | VRAM | RAM | generation |
|---|---|---|---|
| `fast` on CPU | 0 | ~4.6 GiB | 11 tok/s |
| `deep` on GPU (auto-fit) | 11.4 GiB | ~22 GiB | 28 tok/s |

### The price of running `deep` as the default, measured (2026-12-06)

Suzu asked what running `deep` by default costs on a machine used as a desktop (browser tabs, videos).
Measured live against his actual running desktop, not simulated.

Baseline with no model loaded: **2,391 MiB VRAM** in use of 16,304, GTT spill 328 MiB.

b13024 exposes `-fitt, --fit-target MiB` — "target margin per device for `--fit`, default: 1024".
It sets how much device memory auto-fit must leave free, and the model split adapts around it.

| Configuration | total VRAM in use | **desktop headroom** | prefill tok/s | **generation tok/s** |
|---|---|---|---|---|
| `fast` on CPU (no GPU use) | 2,391 | 13,913 | ~1,000 | **11.0** |
| `deep`, `--n-cpu-moe 40` (manual) | 8,185 | 8,119 | 828 | 23.1 |
| **`deep`, `--fit-target 6144`** | **9,974** | **6,330** | 876 | **25.0** |
| `deep`, `--fit-target 4096` | 11,994 | 4,310 | 936 | 27.0 |
| `deep`, `--fit-target 1024` (default) | 15,056 | **1,248** | 917 | 28.4 |

**The curve is very flat.** Handing the desktop 6.3 GiB of headroom costs only 12% of generation speed
(28.4 → 25.0). Even the most conservative point measured still runs at 23.1 tok/s — **more than double
the 11.0 tok/s of any CPU-resident `fast` candidate**, while leaving 8.1 GiB free.

At the default `--fit-target 1024` the deep model leaves only **1,248 MiB** of VRAM and pushes GTT
spill from 328 to 938 MiB. That is too tight for a desktop with video tabs: auto-fit decides **at load
time only**, so a model loaded while the desktop is light does not give memory back when more tabs
open — the desktop spills to GTT over PCIe instead. **`--fit-target` must therefore be set
explicitly**; its 1024 MiB default is tuned for a dedicated inference host, which this is not.

**Conclusion.** The choice is not "28 tok/s with no VRAM left" versus "11 tok/s with all of it". With
`--fit-target 6144`, `deep` is simultaneously faster than `fast` (25 vs 11) *and* leaves 6.3 GiB for
the desktop. The remaining role for a CPU-resident `fast` model is narrow but real: zero GPU
contention while actively gaming, where even 6 GiB of headroom is not enough.

---

## Phase 2 — Hermes module and config at `REV-C` (2026-12-06)

Source: `nix flake metadata` of `github:NousResearch/hermes-agent/a9994c5665…` →
`/nix/store/7qwq1h9zvcp9i2jya70fhkqigi415n6y-source`.

### Install and config (spec Phase 2 VERIFY)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| Module exposed as `nixosModules.default` | `nix/nixosModules.nix:34` `flake.nixosModules.default` (flake-parts) | **confirmed** |
| `user` / `group` default `hermes`, `createUser` true | `nix/nixosModules.nix:264-280` | **confirmed** |
| `stateDir` default `/var/lib/hermes`; `HERMES_HOME = ${stateDir}/.hermes` | `:283-287`, `:50` | **confirmed** |
| `settings` rendering | `nix/moduleCommon.nix:270-290` + `mkConfigFiles`: rendered to JSON, stamped with `_config_version`, then **deep-merged** into the on-disk `config.yaml` each activation (runtime keys kept, Nix keys win) | **confirmed** |
| `environmentFiles` | `moduleCommon.nix:292-310`, `mkEnvScript:768-790`: type `listOf str` (no store copy); activation `cat`s each file into `$HERMES_HOME/.env` (0640, owner `hermes:hermes`), rewritten from scratch every time. No systemd `EnvironmentFile` | **confirmed** |
| `addToSystemPackages` | `nixosModules.nix:289-297`, `:378-381`: `hermes` on system PATH + `environment.variables.HERMES_HOME`; also flips `config.yaml` to 0660 (`:59`) | **confirmed** |
| Native unit hardening | `nixosModules.nix:213-234`: `ProtectSystem=strict`, `ProtectHome=false`, `ReadWritePaths=[stateDir workingDirectory]`, `PrivateTmp`, `NoNewPrivileges`, `UMask=0007`. **No `PrivateNetwork`** → loopback reachable (answers part of the §3 `reika-desktopd` VERIFY for Phase 3) | **confirmed** |
| Persona file location | `moduleCommon.nix:366-385`: `hermesHomeFiles` installs into `HERMES_HOME`; "Hermes reads SOUL.md and memories/ only from there" | **confirmed** |
| Desktop app is HM-only | `nixosModules.nix` has no `programs.hermes-agent`; it lives in `homeManagerModules.nix:199-340` only | **confirmed** — NixOS-side wrapper still needed (probe 1) |

### Host CLI shares the service's state (spec: "no second `~/.hermes`")

`addToSystemPackages = true` exports `HERMES_HOME=/var/lib/hermes/.hermes` system-wide; the state dirs
are `2770 hermes:hermes` with `UMask=0007`, and activation writes a `.managed` marker
(`moduleCommon.nix` `mkStateScript`) so interactive shells also refuse Nix-owned edits.

**Gap found:** the module adds host users to the `hermes` group only in **container** mode
(`nixosModules.nix:384-388`, gated on `cfg.container.enable`). In native mode, group membership for
Suzu must be declared by us. Done in `modules/ai/hermes/default.nix`.

### API server

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| Default bind `127.0.0.1:8642` | `gateway/platforms/api_server.py:170-171` `DEFAULT_HOST`, `DEFAULT_PORT`; config wins over `API_SERVER_HOST`/`_PORT` env (`:181-185`) | **confirmed** |
| Config block location | `gateway/config_loader.py:149-182`: `gateway.platforms.*`, top-level `platforms.*` and `gateway.<platform>` are all merged; keys may sit flat under the block (`gateway/config.py:554-561` promotes them into `extra`) | **confirmed** — used `platforms.api_server` |
| Key is mandatory, even on loopback | `api_server.py:3840-3866` refuses to start without a key, or with a placeholder / < 16 chars (`has_usable_secret(min_length=16)`) | **confirmed** |
| `API_SERVER_KEY` env enables the adapter | `gateway/config_env.py:122-129` | **confirmed**; an explicit `enabled: true` in config also enables it and keeps the refusal visible |
| `/v1/models` needs auth; `/health` does not | `api_server.py:2315` `@_require_auth` on `_handle_models`; `:2266` `_handle_health` undecorated | **confirmed** |

### Model provider

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| `model.provider: custom` + `model.base_url` + `model.default` | `hermes_cli/runtime_provider_custom.py:69,125,175`; `runtime_provider.py:262` | **confirmed** |
| A keyless loopback endpoint needs no key | `runtime_provider_custom.py:164` returns `""` for a loopback host with no usable secret; `runtime_provider_missing_key.py:19` `NO_KEY_PLACEHOLDER = "no-key-required"` | **confirmed** — no llama-swap secret needed |
| `model.context_length` pins the window | `agent/agent_init.py:1596`, `:1651` | **confirmed**; floor is still `MINIMUM_CONTEXT_LENGTH = 64_000` (`agent/model_metadata.py:283`, moved from `:277` at `REV-A`) |

### Approvals

`hermes_cli/config_defaults.py:1609-1610`: **`approvals.mode` defaults to `"smart"`** at `REV-C`. The spec
requires `manual`; set in step (a) rather than (b) so the service never runs a single activation
with an auxiliary LLM approving commands.

### Model picker and routes (Phase 2 step (b)1, 2026-12-07)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| `gateway.platforms.api_server.model_routes` (spec VERIFY) | `gateway/platforms/api_server.py:1770` `_parse_model_routes`: alias → `{model, provider?, api_key?, base_url?}`; invalid entries dropped with a warning; aliases listed by `/v1/models` (`:2316-2329`) | **confirmed** (re-checked; was `:1785` at `REV-A`) |
| Routes are API-server only | Desktop talks to the backend (`/api/ws`); its picker reads `hermes_cli.inventory` (`/api/model/options`, `:2333`), the provider catalog | **confirmed** — routes do not shape the desktop picker |
| Request precedence | `:2100`: confirmed Browser lock > session `/model` override > **session-persisted model** > `model_routes` alias > per-request model > global | **confirmed** — mid-chat switching to be tested, not assumed |
| `provider: custom` lists the whole llama-swap catalog | live `/api/model/options` before (b)1: `custom` row with `chat, deep, fast, fast-agents, fast-bolt` | **observed** |
| A `providers:` entry with a `models:` list + `discover_models: false` pins the row | `hermes_cli/model_switch_providers.py:993-1050` (section 3), `model_switch.py:73` `_models_config_is_allowlist` (list = allowlist), `:583` `_discover_flag` | **confirmed** |
| The bare `custom` row de-duplicates only against legacy `custom_providers:` | `model_switch_providers.py:1083-1086` | **confirmed** → main model must name the `providers:` entry, or the picker shows two rows |
| Named `providers:` entry resolves at runtime, keyless on loopback | `hermes_cli/runtime_provider_custom.py:282` `_match_new_style_provider`; `:54` | **confirmed**, and exercised: scratch `HERMES_HOME` with the new config → picker `[llama-swap: fast, deep]`; `resolve_runtime_provider("llama-swap", fast|deep)` → `custom`, `http://127.0.0.1:8080/v1`, `chat_completions` |
| Module config merge never deletes keys | `nix/configMergeScript.nix` `deep_merge`: override/add only; lists replaced whole | **confirmed** — removing a Nix key leaves it in `config.yaml` |

### Tool Search (Phase 2 step (b)2, 2026-12-07)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| Tool Search exists and is on by default | `hermes_cli/config_defaults.py:1931-1965` `tools.tool_search.enabled: "auto"` ("auto" is an alias of "on" today); default `defer` = 22 cold built-ins | **confirmed** |
| MCP / plugin tools load on demand | `tools/deferral.py` docstring: MCP/plugin tools and the `defer` list are replaced by `tool_search`/`tool_describe`/`tool_call`; core tools (`_HERMES_CORE_TOOLS`) never defer unless named | **confirmed** — automatic, no per-tool config needed |
| Active in the live service | `logs/agent.log`: `tool_search activated (tier 1): 15 core/visible tools kept, 6 deferred (~5241 tokens), listing full (budget ~3276 tokens)` on every turn since boot | **observed** |
| `clarify` on the API platform | `/v1/toolsets`: `clarify` **enabled: false** on `api_server` | **observed** — likely because an API client has no answer channel; check the desktop backend's set in the desktop step |

### Auxiliary routing (Phase 2 step (b)3, 2026-12-07)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| Per-task aux blocks; `provider: auto` = inherit the main model | `hermes_cli/config_defaults.py:725-800` (`_aux` shape: provider, model, base_url, api_key, timeout, extra_body, reasoning_effort) | **confirmed** |
| Unavailable aux provider falls back to OpenRouter | same block, header comment | **confirmed** — no key configured, so a fallback cannot succeed; watch logs for attempts |
| `background_review` exists, on by default, post-turn fork on the main model | `config_defaults.py` `background_review: {enabled: True, …}`; triggers: `memory.nudge_interval: 10` user turns, `skills.creation_nudge_interval` tool iterations (`agent/review_signals.py`) | **confirmed** — not in the spec; it writes built-in memory → decide in step (c) |
| Idle deferral of reviews | `agent/review_idle_queue.py`: only for Hermes' own *managed* llama-server, not an external endpoint | **confirmed** — with llama-swap a due review runs right after the turn |
| Named provider works for aux tasks | scratch `HERMES_HOME` + `get_text_auxiliary_client(task, main_runtime=deep)`: compression, title_generation → `fast` @ `127.0.0.1:8080/v1` in both fast and deep sessions; background_review → follows main (`deep` in a deep session) | **exercised** |
| Keyless named provider | logs `named custom provider 'llama-swap' has no resolvable api_key — … placeholder no-key-required` per resolve | **observed** — noise only, llama-swap needs no key |

### Per-model context window (2026-12-07)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| `model.context_length` covers only the default route | `agent/agent_init.py` `_resolve_context_length` → `_scope_context_length_to_default_runtime` drops it when model/route differs | **confirmed**; live: deep fell back to 256,000 |
| Per-model override | `hermes_cli/config_providers.py:554` `get_custom_provider_context_length` reads `models.<id>.context_length` from route-matching `providers:`/`custom_providers:` entries (also used on `/model` switch, #15779) | **confirmed**, exercised in scratch |
| Mapping `models:` + `discover_models: false` still pins the picker | `model_switch.py:73` (mapping = metadata, not allowlist) + `_discover_flag` false → no discovery, declared ids only | **exercised** (scratch picker = deep, fast) |

### Outbound traffic and runtime installs (Phase 2 step (b)4, 2026-12-07)

| Claim | Evidence at `REV-C` | Result |
|---|---|---|
| Gateway start fetches the plugin catalog | `hermes_cli/plugin_catalog.py:41` `LIVE_CATALOG_URL`; live `logs/default-plugins.log`: GET `hermes-agent.nousresearch.com/docs/api/plugin-catalog.json` → 301 → GitHub Pages, at both boots | **observed** |
| …as part of a default-plugins installer | `hermes_cli/default_plugins.py` `install_defaults`: installs + enables every catalog "default" plugin the home never had | **confirmed**; live: nothing installed (`plugins/` holds only an empty `bootstrap/`; `installs/…/bootstrap/default.json` records `install_default_plugins: ok`) |
| Switch | `default_plugins.py:292` `fetch_policy`: `security.allow_lazy_installs` (default `True`, `config_defaults.py:1739`) or env `HERMES_DISABLE_LAZY_INSTALLS`; denied → returns before any fetch. Same key gates runtime PyPI installs of backend packages (`config_defaults.py:1736`) | **confirmed**, scratch: `fetch_policy: denied`, `install_defaults → skipped: lazy-installs-disabled` |
| Passive update checks | `config_defaults.py:2291` `updates.check` (explicit `hermes update --check` unaffected) | **confirmed** |
| Plugin update check | `config_defaults.py:1668` `plugins.auto_update_check_hours` (0 disables; `hermes_cli/plugins_cadence.py:101`) | **confirmed** |
| `hermes doctor` connectivity probes (~44, OpenRouter etc.) | run only when Suzu runs `hermes doctor` | **left alone** — on demand, not the service |

## Phase 2 — Gate 2 claims (REV-C a9994c5, verified 2026-12-08)

| Claim | Source / evidence | Status |
|---|---|---|
| SSE endpoints | `/v1/runs/{id}/events`, `/api/sessions/{id}/chat/stream`, `/v1/chat/completions` stream=true (api_server routes) | **confirmed** live (runs events) |
| Run approval reply shape under session authority | api_server_authority_runs.py:123 — body must be exactly `{choice, request_id, execution_generation}`; the SSE `approval.request` carries the id as `prompt_id`; `GET /v1/runs/{id}` shows `approval: null` | **confirmed** live (deny + once) |
| Keyless web fallback to public cloud endpoints, default on | plugins/web/keyless_mcp.py (Exa/Parallel/Keenable/Firecrawl), `web.keyless_fallback`, `web.keyless_rescue` | **confirmed**; disabled in default.nix |
| Native SearXNG backend | plugins/web/searxng (search only, `SEARXNG_URL`), `web.search_backend` | **confirmed** live ("Web search via searxng") |
| Module `environment` writes non-secret vars into .env | nix/moduleCommon.nix:311, :894 | **confirmed** (.env still 0640) |
| Pets live in the service's HERMES_HOME | agent/pet/store.py `pets_dir()`; doctor shows /var/lib/hermes/.hermes/pets | **confirmed** |
| `pets/` not created by the module | stateSubdirs = cron, sessions, logs, memories, plugins (moduleCommon.nix:1172) | **confirmed**; created by our activation snippet |
| Control socket refuses a group-writable HERMES_HOME | gateway_runtime_discovery.py `home_mode_unsafe`, control_socket.py `_posix_peer_subject` | **confirmed**; HERMES_HOME set 2750 |
| Desktop trusts `HERMES_DESKTOP_HERMES` without probe | apps/desktop/electron/main.ts `shouldTrustHermesOverride` | **confirmed** (stub refusals in desktop.log) |
| Desktop env-var remote leaves "This device" primary → forced-local spawn | connection-registry.ts `resolveRegistryLocalRoute`, :1594 migration | **confirmed**; connection.json remote primary used instead |
| Pet floats outside the main window on Linux | probe 2 said own overlay window | **not yet** — renders inside the main window at Gate 2; Phase 5 |

## Phase 3 — plugin API, sandbox, terminal env (REV-C a9994c5, verified 2026-12-08)

| Claim | Source / evidence | Status |
|---|---|---|
| Plugin manifest = `plugin.yaml` (name, version, description, `provides_hooks`) + `__init__.py` with `register(ctx)` | plugins/security-guidance/{plugin.yaml,__init__.py}; plugins/AGENTS.md "Plugin kinds" | **confirmed** |
| User plugins are opt-in: loaded only if listed in `plugins.enabled` | hermes_cli/plugins.py:612-624 (`_get_enabled_plugins`, "None = opt-in default") | **confirmed** |
| Nix packaging: `services.hermes-agent.extraPlugins` symlinks a dir (plugin.yaml + `__init__.py` at root) as `plugins/nix-managed-<name>` | nix/moduleCommon.nix:419-438, :913-922 | **confirmed** |
| Hooks: `ctx.register_hook(name, fn)`; callbacks signature-inspected, `**kwargs` gets the full payload | website/docs/user-guide/features/hooks.md:455-460; plugins/AGENTS.md compat contract | **confirmed** (docs + example plugin) |
| `pre_tool_call` may return `{"action":"approve","message","rule_key"}` → the human-approval gate | hermes_cli/plugins.py:1370-1409 `_resolve_block_from_details` → approval/gate.py:1440 `request_tool_approval` | **confirmed** |
| …and it fails closed (gate error, deny, timeout, no human present) | plugins.py:1391-1397; gate.py:1331-1338 `fail_closed_when_no_human=True` | **confirmed** |
| A raising/timed-out `pre_tool_call` callback blocks the tool | hooks.md:396, :600 | **docs only** — tools/calls.py:234 catches dispatcher errors at debug level; exercise in tests |
| Plugin approvals offer once / session / **always**; a plugin cannot hide session/always | gate.py:1104-1107 (`allow_permanent = not one_shot`, one_shot only for smart-deny / manual-only / scan-incomplete) | **confirmed** — "always" persists `plugin_rule:<rule_key>` to `command_allowlist` in config.yaml (gate.py:506-519) |
| `approvals.mode: off` or session YOLO skips plugin approvals | gate.py:1299 | **confirmed** — keep mode `manual` |
| Approval prompt shows `message` as description | gate.py:1451-1467; gateway path redacts secrets for display (gate.py:1150-1153) | **confirmed** — full URL goes into `message` |
| `transform_tool_result`: first `str` return replaces the result; **fail-open** | tools/calls.py:324-341 | **confirmed** — a raising wrapper leaks raw content, so the plugin must catch internally |
| `pre_llm_call` returns are appended to the current **user message** | hooks.md:686-708 (agent/turn_context.py) | **docs only** — exercise in tests |
| Unit sandbox: no `PrivateNetwork`, no `RestrictAddressFamilies`, no `IPAddressDeny` → loopback TCP and Unix sockets reachable | nix/nixosModules.nix:212-234 | **confirmed** |
| `ProtectHome = false` | nix/nixosModules.nix:228 | **confirmed** — /home/suzu is 0700, so blocked by mode, not by the sandbox |
| Terminal tool inherits the parent env minus a blocklist of Hermes-known secret names (+ plugin-declared strip keys) | terminal_backends/local.py:922-933 `_make_run_env`; local_env_policy.py:32-75, :640 | **confirmed** — `API_SERVER_KEY` is a declared Hermes key (hermes_cli/config.py:863) |
| Terminal commands run as the same uid (`hermes`) as the plugin | local backend, same unit | **confirmed** — anything the plugin can read (daemon token, `.env`), the agent's terminal can read too |
| Tool handler call shape: `handler(args, **kwargs)`, kwargs filtered to what the handler accepts (`task_id`, `session_id`, …) | tools/registry.py:1015-1036 | **confirmed** |
| `ctx.register_tool(name, toolset, schema, handler, check_fn=…, is_async=…, description=…, emoji=…)` | hermes_cli/plugins_context.py:297 | **confirmed** |
| Tool Search's `tool_call` is unwrapped before hooks → hooks see the real tool name | tools/calls.py:384-407 | **confirmed** |
| Hook ids: `session_id`, `turn_id`, `tool_call_id`, `conversation_id` (compression-stable) | tools/context.py:530-548 | **confirmed** |
| Compaction can rotate the session id; `post_compaction` carries `old_session_id` | hooks.md:1186-1205 | **docs only** — plugin carries state across it |
| Config merge replaces lists (deep merge on dicts only) → Nix-pinned `command_allowlist = []` wipes on activation | nix/configMergeScript.nix:28-35 | **confirmed** |
| Managed mode (`.managed` present) makes `save_config` refuse → an "always" answer is in memory only until restart | hermes_cli/config.py:2243; gate.py:591-600 | **confirmed** |
| `plugins.enabled` matches the path-derived key **or the manifest name** | hermes_cli/plugins_discovery.py:266-273 | **confirmed** (read); exercised in tests |
| Registered tool inventory at REV-C (scratch HERMES_HOME, bundled plugins) | `tools.registry` enumeration: 71 tools incl. terminal, process_manage, execute_code, web_*, browser_cdp/dialog/exec/vault, computer_use, delegate_task, kanban_*, a2a_*, discord* | **observed** — source of the risk table |
| Clawd source | `github:elf178174-maker/clawd-desktop-buddy` @ `21248d9b8a8d893d467bf6eeb1ffe24265612e0e`, MIT © 2026 Computerbror; `src/brain/agent/prompt.ts:81` `wrapUntrusted`, `src/brain/agent/runner.ts:83-96` `URL_RE`/`normUrl`/`collectUrls`, `:189` seeds seen-URLs from request + summon context, `:416` from tool results, `:582` egress check | **confirmed** |
| `conversation_id` = first session id, stable across rotating compression, **shared by a delegated subagent** | hooks.md:399; agent/prompt_cache_scope.py:43-50 (reviewer) | **confirmed** — taint keyed on it too |
| Agent-loop tools (`todo_list`, `memory`, `session_search`, `delegate_task`) are refused by `handle_function_call`; the loop fires their hooks itself | tools/calls.py:44, :427; agent/tool_executor.py:1858-1862 → inline_tool_executors.py:67 `apply_transform_tool_result` | **confirmed** — `session_search` results are wrapped |
| `pre_llm_call` pieces > 10,000 chars spill to `$HERMES_HOME/hook_outputs/` | agent/turn_context.py:965-975; agent/hook_output_spill.py:24 (reviewer) | **confirmed** by reading; block capped < 9,000 |
| `tool_search`/`tool_describe` fire pre/post_tool_call under their own names; results skip transform | agent/tool_executor.py:400-417; tools/calls.py:395-398 (reviewer) | **confirmed** — listed `low`, not outside |

## Phase 4 — Zen extension: signing, native messaging, install (verified 2026-12-09)

Zen `zen-beta-1.25.1b` (Firefox 161.0.1) from `zen-browser` flake input @ `3fbf7eed`; nixpkgs @ `c5553051`;
Hermes REV-C a9994c5. Probes ran headless with a throwaway HOME and profile (scratchpad), never the real profile.

| Claim | Where | Result |
|---|---|---|
| Zen accepts unsigned add-ons when `xpinstall.signatures.required = false` | `omni.ja` `modules/AppConstants.sys.mjs:113` `MOZ_REQUIRE_SIGNING: false` (release channel, `:142`) | **confirmed** |
| Native messaging works in this Zen, MV3 background script, both directions | probe: `runtime.connectNative` → Python host got `{"hello":1}`, replied, got the echo | **observed** — host ran as uid 1000 (Suzu), argv = manifest path + extension id |
| Zen reads user native-host manifests from `~/.mozilla/native-messaging-hosts/` | probe (host argv[1] = `$HOME/.mozilla/native-messaging-hosts/reika_probe.json`); lookup dirs `XREUserNativeManifests`/`XRESysNativeManifests` in `omni.ja` `modules/NativeManifests.sys.mjs:41-45` | **observed** |
| Zen flake HM option `programs.zen-browser.nativeMessagingHosts` → nixpkgs `wrapFirefox { nativeMessagingHosts }` on Linux | zen flake `hm-module/package.nix:200`; `examples/14-native-messaging.nix` (also documents a non-HM package override) | **confirmed** |
| `wrapFirefox` for a non-`firefox*` pname (no `MOZ_SYSTEM_DIR` patch) symlinks each host's `lib/mozilla/native-messaging-hosts/*` into `${MOZ_HOME:-~/.mozilla}/native-messaging-hosts` at every launch | nixpkgs `pkgs/applications/networking/browsers/firefox/wrapper.nix:78`, `:377-386` | **confirmed** — Zen needs one restart after the switch |
| Policy `ExtensionSettings` with a `file://` `install_url` is re-tried on every startup (skip-if-same only for non-file URLs) | `omni.ja` `modules/PoliciesHelpers.sys.mjs` `installAddonFromURL` (first `if`); `browser/omni.ja` `modules/policies/Policies.sys.mjs:1877-1893` | **corrected 2026-12-09 (Security review M1)** — `onDownloadEnded` in the same helper cancels an install whose version is not newer, so a rebuilt `.xpi` lands **only with a bumped version**. Enforced by `zen-extension.lock.json` in the module; e2e check 7 upgrades a reused profile |
| geckodriver refuses Zen ("binary is not a Firefox executable"); WebDriver BiDi on `--remote-debugging-port` works, incl. `webExtension.install {type: path}` | probe | **observed** — Gate 4 e2e drives Zen over BiDi directly |
| Plugin tool handlers receive `task_id`, `session_id`, `conversation_id`, `user_task` — **not** `turn_id` (only `execute_code` gets it) | tools/calls.py:276-283 | **confirmed** — `browser_put_draft` sends the grant stored for the session; the daemon enforces it |
| No built-in Hermes tool named `browser_get_page`/`browser_get_draft`/`browser_put_draft` | `rg` over the REV-C source: no hits | **confirmed** |
| Policy `Preferences` may set `xpinstall.signatures.required` only when `MOZ_REQUIRE_SIGNING` is false | `browser/omni.ja` `modules/policies/Policies.sys.mjs:2878-2880` | **confirmed** — true for this Zen |
| Policy-installed unsigned `.xpi` + locked pref + wrapper-linked host work end to end | `tests/companion/phase4/run.sh` (test Zen = real policies, only Reika in ExtensionSettings) | **observed** — 18/18 |
| WebDriver BiDi refuses `moz-extension://` navigation unless `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` | Zen `omni.ja` `chrome/remote/content/components/RemoteAgent.sys.mjs:28,60`; `webdriver-bidi/modules/root/browsingContext.sys.mjs:1436-1444` | **confirmed** — test-only env |
| Headless Zen: the window's initial tab is not returned by `tabs.query({})`; tabs created later are | e2e debug run (`all: []`, one focused normal window) | **observed** — test opens a new tab; extension also falls back to `windows.getLastFocused` |
| `install_sources` gates about:addons "Install from file" (`installAddonFromAOM`) and web-triggered installs, not policy or Sync installs (`getInstallForURL`) | `omni.ja` `modules/AddonManager.sys.mjs:2242-2258`, `:2534`, `:2652-2653`; `EnterprisePoliciesParent.sys.mjs:582-589`, `:673-675` | **confirmed** — e2e: Reika still installs by policy with `"*".install_sources = [AMO]` |
| Without private-browsing permission, `lastFocusedWindow` resolves to the newest normal window | Zen `omni.ja` `ext-tabs-base.js:1801-1806` (reviewer) | **confirmed by reading** — snapshot carries `focused`; summon ignores an unfocused tab |

## Phase 5 — pet format, install, rendering (REV-C a9994c5, verified 2026-12-09)

| Claim | Where | Result |
|---|---|---|
| Atlas 1536×1872, 8 cols × 9 rows, cells 192×208 | agent/pet/constants.py:13-16 | **confirmed** — `constants.json` unchanged |
| 6 frames per state, 1100 ms loop | agent/pet/constants.py:18-19 | **confirmed** |
| Row order idle, running-right, running-left, waving, jumping, failed, waiting, running, review | agent/pet/constants.py:72 `CODEX_STATE_ROWS` | **confirmed** |
| Default scale 0.33, user range 0.1–3.0 | agent/pet/constants.py:25-29 | **confirmed** |
| `pet.json` fields `id`/`displayName`/`description`/`spritesheetPath`; sheet `.webp` or `.png` (probe order declared, spritesheet.webp, .png, sprite.*) | agent/pet/store.py:5, :86-90 | **confirmed** |
| State priority error→failed, celebrate→jump, just_completed→wave, awaiting_input→waiting, tool_running→run, reasoning→review, busy→run, idle | agent/pet/state.py:35-57 | **confirmed** |
| Pets live in `get_hermes_home()/pets`; thumbnails in `pets/.thumbs/` | agent/pet/store.py:63-70 | **confirmed** — the service's HERMES_HOME |
| Gateway reads the active pet's sheet and sends bytes + geometry + `scale` to the app | tui_gateway/server.py:1658-1712 (`_pet_cfg`, `_pet_config_scale`, `_pet_sprite_payload`) | **confirmed** |
| Desktop draws with smoothing on into `round(192·scale)·devicePixelRatio` | apps/desktop/src/components/pet/pet-sprite.tsx:187-194, :372-376 | **confirmed** — exact only if scale·DPR = 1 |
| Sprite mirrored by position (`facing`) | apps/desktop/src/components/pet/floating-pet.tsx:39, :366 | **confirmed** |
| DP-1 output scale | `niri msg outputs` | **observed** 1.25 (fractional → no exact scale, spec Plan A fails). Suzu chose DP-1 scale **1** (2026-12-09); then `display.pet.scale = 1.0`. DPR in the app still to confirm live |
| Desktop app runs native Wayland | `/proc/<pid>/cmdline` `--ozone-platform=wayland` | **observed** |
| Popped-out pet = separate transparent, frameless, `alwaysOnTop`, `focusable: false` BrowserWindow; **not click-through on Linux** | apps/desktop/electron/main.ts:11987-12030; electron/pet-overlay.ts `petOverlayClickThrough` | **confirmed** — not used: roam needs in-window |
| Roam is an app toggle in localStorage, default off, in-window only | apps/desktop/src/store/pet.ts:234-235; components/pet/use-pet-roam.ts:47 | **confirmed** — not settable from Nix |
| `hermesHomeFiles`/`documents` copy a value only if `isPath` or `lib.isStorePath`; anything else is written as text | nix/moduleCommon.nix:742-760 (:755) | **confirmed** — first build installed a 79-byte path string as `spritesheet.webp`; fixed with per-file store paths + assertion |

## Phase 6 — summon, images, skills (REV-C a9994c5, verified 2026-12-09)

| Claim | Where | Result |
|---|---|---|
| Desktop app exposes a Wayland summon (CLI flag / URL scheme / API) | apps/desktop/electron/deep-link-protocol.ts:24-55; main.ts:16913-16935, :17071-17082; main-window-lifecycle.ts:56-90 | **partial** — a second launch's argv reaches the running app (`second-instance`); `hermes://launch` only focuses the main window, carries nothing; no URL/flag opens the composer with text |
| `hermes://open/<path>` navigates the app; chat route `/:sessionId` | apps/desktop/src/app/contrib/hooks/use-desktop-integrations.ts:817-829; lib/hermes-open-target.ts:51-62, :158-172; app/contrib/surfaces.tsx:301-306 | **confirmed** — path must start `/`, no `..`, `\`, `:` |
| `hermes://blueprint/<name>` inserts `/blueprint <name>` in the composer | use-desktop-integrations.ts:778-791 | **confirmed** — blueprints are automation templates (hermes_cli/cli_commands_mixin.py:1045), not usable for free text |
| Quick-entry / HUD-snap shortcuts use Electron `globalShortcut` | electron/main.ts:12319, :12910 | **confirmed** — not served by niri (no GlobalShortcuts portal); fallback = `niri msg action focus-window` on app_id `hermes` |
| Images enter a session via `image.attach` (backend path) / `image.attach_bytes` / `clipboard.paste` (backend clipboard) | tui_gateway/methods_prompt.py:1014-1095 | **confirmed** |
| `vision_analyze` takes a local path / `file://`; native attach to a vision-capable main model, else the auxiliary vision model | tools/image_source.py:61-81; tools/vision_tools.py:1-6, :562-590 | **confirmed** — on `fast` (no mmproj) the aux route is needed → Suzu: `auxiliary.vision` → `deep` |
| Skill format = `SKILL.md` with YAML frontmatter (`name`, `description` ≤ 60 chars for bundled, `version`, `author`, `license`, `platforms`, `metadata.hermes.*`) | skills/AGENTS.md "SKILL.md frontmatter", "Authoring standards" | **confirmed** |
| Extra skill folders via `skills.external_dirs`; every skill is a `/skill-name` slash command | agent/skill_commands.py:141-143; agent/prompt_builder.py:1251; website/docs/user-guide/features/skills.md:76, :427-428 | **confirmed** — a Nix store dir can be listed there |
| Clawd's five skills | clawd-desktop-buddy@21248d9b `resources/skills/{comment-refine,writing-polish,web-research,build-triage,file-organizer}/SKILL.md`; prompts in `src/shared/quick-actions.ts` | **confirmed** — tool names are Clawd's (`get_selected_text`, `fetch_page`, `run_command`, `move_path` …), must be mapped to Hermes tools |
| Hermes window under niri | `niri msg -j windows` | **observed** — app_id `hermes`, title `Hermes` |
| `web_extract` backend can be a plugin provider (no Firecrawl needed) | tools/web_tools.py:187-191 (`web.extract_backend`; non-built-in names resolve via the provider registry); hermes_cli/plugins_registrars.py:51 `register_web_search_provider`; agent/web_search_provider.py:64-100 (`supports_extract`, `extract(urls)`); plugins/web/searxng/ (shape) | **confirmed** 2026-12-10 — supersedes STATE's "offline candidate is a self-hosted Firecrawl" |
| System prompt = three tiers stable → context → volatile; volatile = skills index, memory, `after_memory` plugin sections, profile line, timestamp, env hints | agent/system_prompt.py:772-835 | **confirmed** 2026-12-12 |
| Timestamp line is date-only (`Conversation started: <day>`) + Model/Provider/Platform; byte-stable for the day | agent/system_prompt.py:521-545 | **confirmed** 2026-12-12 — a day change touches only the tail |
| Qwen3.5 chat template renders the tool schemas **before** the system message (`<|im_start|>system\n# Tools … <tools>`) | `GET /upstream/fast/props` `chat_template` | **observed** 2026-12-12 — a system-prompt change re-prefills everything after the tool block |
| Two fresh sessions on the same day, no rebuild, share the whole prefix | llama-server log via `/logs/stream/upstream` | **observed** 2026-12-12 — session 2 prefilled **21 / ~11.5k** tokens |
| Image routing: `agent.image_input_mode` (auto/native/text, global) → in `auto` an **explicit `auxiliary.vision` forces `text`** (aux describes, even for a vision-capable main model) → else per-model `supports_vision` | agent/image_routing.py:1-9, :404-420, :273-282 | **confirmed** 2026-12-12 — today's `auxiliary.vision = llama-swap/deep` blocks native vision on a `deep` session |
| Per-model vision flag: `providers.<name>.models.<model>.supports_vision` (named custom provider resolved via requested/config provider name) | agent/image_routing.py:141-173, :376-389 | **confirmed** 2026-12-12 |
| `vision_analyze` native fast path = routing `native` AND tool-result images accepted (same per-model lookup); main model read from the **live session runtime** first, config default second | tools/vision_tools.py:561-592; agent/auxiliary_client.py:2391-2411 | **confirmed** 2026-12-12 — a session created on `deep` is judged as `deep` |
| `auxiliary.vision` auto route: main provider+model, then openrouter/nous/deepinfra (need keys), else none | agent/auxiliary_client.py:5397-5423, :5267 | **confirmed** 2026-12-12 — on `fast` (no mmproj) a vision call would fail; no keys → no cloud fallback |
| `vision_analyze` availability is decided when the chat is created: native fast path (runtime main model) OR aux vision client; the session model is bound later at the turn | tools/vision_tools.py:953-959; agent/turn_context.py:616; agent.log 16:19:50.530 vs .817 | **confirmed** 2026-12-12 — with aux `auto`, a chat created on `deep` has no `vision_analyze` (default model `fast` checked) |
| `image.attach` + `_route_turn_images` decide image mode from the agent's own model at submit | tui_gateway/methods_prompt.py:1039-1060; tui_gateway/prompt_turn.py:216-246 | **confirmed** 2026-12-12 — not used (Suzu chose the revert) |
| llama-swap v279 supports `hooks.on_startup.preload` | binary yaml tags `hooks`/`on_startup`/`preload` in `/app/llama-swap` (v279 8c8589e); image README "Preload models on startup with `hooks`" (#235) | **confirmed** 2026-12-12 — live effect checked after container restart |
| `agent.image_input_mode: native` is an absolute override of the aux-forces-text rule | agent/image_routing.py:413-415; hermes_cli/config_defaults.py:261-266 | **confirmed** 2026-12-12 — gate simulation on the built config: creation → tool offered; deep → native; fast → aux |
| llama-server (b13024) accepts an image part inside a `tool` message | direct request to `deep` via llama-swap | **observed** 2026-12-12 — 2,322 prompt tokens, correct answer |
| A text-only llama-server rejects images with 500 "image input is not supported", not in Hermes' strip list | live `fast` request; agent/message_sanitization.py:404-427 | **confirmed** 2026-12-12 — reason for the mmproj safety net |
| llama-server Vulkan build offloads the mmproj to GPU unless `--no-mmproj-offload` | DRM fdinfo `drm-memory-vram` of throwaway servers, 2026-12-14 | **observed** — +864 MiB by default, +0 with the flag; live fast 506 MiB = baseline |
| [SUZU-EYES] Mod+G summons the Hermes window, or focuses the open one across outputs and workspaces | Suzu by hand | **observed** 2026-12-14 |
| [SUZU-EYES] Mod+A (`look`) runs on `deep` (reasoning high) and describes the screen accurately | Suzu by hand | **observed** 2026-12-14 |
| [SUZU-EYES] Mod+Shift+A (`look-region`) works; the turn also carries the summon context (niri focused window `app_id` + title; page/selection when Zen is focused) | Suzu by hand; reika_desktopd.py `summon` | **observed** 2026-12-14 — the window metadata is the **focused** window at summon, not read from the image: a region over another window still names the focused one |
| [SUZU-EYES] OpenDeck LCD 1-6 (summon, refine, polish, look, look-region, research) via `reika-ctl summon [--action …]` | Suzu by hand, akp03 plugin 0.8.1, OpenDeck 2.12.0 | **observed** 2026-12-14 — all six work |
| [SUZU-EYES] `look` summon carries window/page metadata but no selection or draft | Suzu by hand after switch to `i24hka0j…` | **observed** 2026-12-14 |
| [SUZU-EYES] Gaming mode (`gpu-free`): `look` stops before capture with a desktop notification to run `gpu-back`; after `gpu-back` it works | Suzu by hand | **observed** 2026-12-14 |
| [SUZU-EYES] refine + polish after the text-only-turn fix: 0 tool calls, 0 approval prompts (agent.log) | Suzu by hand on `yp5dn2wi…`, runs 21:43:44 / 21:44:09 | **observed** 2026-12-14 — Gate 6 passed |
| Hermes' custom provider sends reasoning as top-level `reasoning_effort` (clamped); disabled → `"none"` | plugins/model-providers/custom/__init__.py:73-88 | **confirmed** 2026-12-14 — deep's template rejects `none` (accepts xhigh/high/low/off), so thinking-off cannot go through Hermes |
| A per-chat `reasoning_effort` (session.create) beats `agent.reasoning_overrides` | tui_gateway/agent_factory.py:694; methods_session_model_guard.py:32-51 | **confirmed** 2026-12-14 |
| llama-server b13024 ignores the `reasoning` object; honours top-level `reasoning_effort` and `chat_template_kwargs.enable_thinking`; `chat_template_kwargs.reasoning_effort: off` → 500 (conflicts with the server's enable_thinking) | direct requests to deep via llama-swap | **observed** 2026-12-14 — low 175 / high 303 / off 101 tokens on one prompt |
| llama-swap v279 `filters.setParamsByID` serves an extra name on the same process with forced params; the name is not listed in `/v1/models` | /app/llama-swap embedded docs; throwaway container; live `deep-quick` (0 reasoning, one process in /running) | **observed** 2026-12-14 |
