# STATE — Reika on Hermes

Read this first in every session, then `SPEC.md` §0 and the current phase only.

**Updated:** 2026-12-08 (**Gate 2 PASSED — Phase 2 complete**; post-reboot HERMES_HOME regression fixed via tmpfiles)

---

## Where we are

**Phase 2 complete.** Last gate passed: **Gate 2** (2026-12-08). Next: Phase 3 — start a fresh session.

`fast` = Qwen3.5-4B (CPU, 9/10 battery, 11 tok/s). `deep` = Qwen4-35B-A3B (GPU auto-fit
`--fit-target 6144`, 8/10, 25 tok/s, leaves ~6.3 GiB VRAM). Engine: llama-swap v279 / llama.cpp
b13024, pinned by digest. Both residency-verified.

**Phase 2 is a good place to start a fresh session** (spec §0.2: prefer one phase per session).

**Spec override in force:** Suzu withdrew the "leave the running OLV stack untouched" stop rule —
Reika may be stopped and may break until the new stack is up. Do not spend effort sidestepping her.

Spec in force: **v3**, at `docs/companion/SPEC.md`. It supersedes v1, which the earlier Phase 0 reading
in `LOG.md` was written against.

## Pin

`NousResearch/hermes-agent` @ `a9994c56650480a17dd16d448819010c86a986d9` (`REV-C`), **in `flake.nix` and
`flake.lock`** as `hermes-agent`, no `nixpkgs.follows`. Store source:
`/nix/store/7qwq1h9zvcp9i2jya70fhkqigi415n6y-source`.

## Decided (carried forward, still in force)

| Decision | Value |
|---|---|
| Placement | Native NixOS service, `hermes` service user, `stateDir = /var/lib/hermes` |
| Desktop app | Hermes' own Electron app, wired through a NixOS module, **no Home Manager** |
| Memory | Hermes built-in `MEMORY.md` / `USER.md` now; external provider later, mirrored |
| Persona | Keep `SOUL.md`, drop the `[emotion]` tags and the "speakable prose, no markdown" rule |
| Messaging | None. Revisit after everything else works |
| Host folders | Her own workspace only; everything else whitelisted by Suzu per folder, as needed |
| **Residency** | **`fast` resident on CPU, `deep` on GPU.** Never share VRAM. Implemented with llama-swap `groups`: `persistent: true` on the fast group — verified in source |
| **Engine** | Bump to llama.cpp **b13024**, pinned by **digest** `sha256:8680b27f…` (upstream stopped publishing versioned vulkan tags at v182) |
| **Deep model** | **Qwen4-35B-A3B** Q4_K_M from `ggml-org` + mmproj; MTP omitted; `ttl: 600`; **must drop `--no-mmap`** |
| **Fast shortlist** | Qwen3.5-4B, Agents-A1-4B, Nemotron 3.5 Bolt E4B — all small dense, CPU-only |
| Fast-model sizing | Measure before deciding — KV sizes at 64k/96k/128k per candidate |
| Art package | Copied into `assets/companion/pet/reika-kitsune/` (92 files, 1.4 MB), verified byte-identical to the source |
| Workflow files | `CLAUDE.md` and `.claude/settings.json` added |
| nixpkgs | Suzu updates his generation separately; Hermes pinned **without** `nixpkgs.follows` at first |
| Editing | The standing "never edit `~/nixos`" rule is **suspended for this build only**. Small changes, one concern each. Suzu reviews diffs and makes his own commits. |

## Environment limits (spec §0.2)

No `sudo`, no `nixos-rebuild switch/test`, no `systemctl` on system units, no `sops -d`, no reading
`/run/secrets/*`, no `git push`. Activation and secret values are Suzu's to run. Allowed:
`nix flake check`, `nix build`, `nixos-rebuild build`, `nix eval`, `systemctl --user`, `journalctl`.

## Open questions

`model.vrm` is archived (16 MB, in `reference/`). Two notes in `LOG.md`: committing it adds 16 MB to git
history permanently, and the 7 `.vrma` animation clips (~6.4 MB) were **not** archived — say so if they
should be, or they go with the old stack in Phase 7.

Phase 1 opens with its own question batch (deep-model choice, `ttl` value, which fast candidates to
download) — see the Phase 1 section of `LOG.md`.

## Next step

Step (a) DONE (see `LOG.md`): service up as `hermes`, API on 127.0.0.1:8642 with bearer key,
`fast` default, `approvals.mode: manual`, persona live, host CLI shares state (`HERMES_HOME`, group).

Lessons from (a), all recorded in `modules/ai/hermes/README.md`:
- `.env` must come from the sops **template** (trailing newline) or Hermes rewrites it 0600.
- Joining the `hermes` group needs a **reboot** (user manager survives logout).
- Hermes forces its SQLite DBs to 0600 — the CLI as Suzu can't read session history. Accepted.

**Step (b)** — one variable at a time, each activated by Suzu:
1. ~~`model_routes` + picker~~ **DONE** — named provider `llama-swap` pinned to `[fast, deep]`;
   mid-chat switch works only via `POST /api/sessions/{id}/model` (session lock), not a per-request model.
2. ~~Tool Search~~ **DONE** — already default, pinned `on`; `fast` keeps the full toolset (Suzu).
3. ~~Auxiliary → fast~~ **DONE** — title delay 1.1–1.4 s (not noticeable); compression not yet triggered.
   (b)1-fix DONE: per-model `context_length` (deep was falling back to 256k).
   Open from (b)3 logs: deep rejects `reasoning_effort: medium` (template: low/high/xhigh); vision aux
   goes to `fast` (no mmproj) — both their own steps.
4. ~~Outbound chatter~~ **DONE** — lazy installs/default plugins, update checks, plugin update check off;
   `model_catalog` off (built, awaiting switch). Accepted by Suzu: models.dev + OpenRouter metadata GETs.
**Step (c) memory DONE** — built-in `MEMORY.md`/`USER.md`, no config change. 3 old facts hand-carried by
Reika's memory tool; fresh-session recall works; frozen snapshot keeps the prefix cache. Suzu, 2026-12-07:
content OK; `write_approval` stays **false** (silent writes); `background_review` stays on the **chat's
model** (warm cache). Memory is never seeded through Nix: `hermesHomeFiles` is `install -D` on every
activation and would overwrite learned memory. Memory files go 0600 on each Hermes rewrite; activation
chmods them back to g+rw, so they are group-readable only between a rebuild and Reika's next write.

Deferred by Suzu to a later phase ("nitpicks"): deep `reasoning_effort`, vision-aux routing.

**Desktop-app wrapper DONE** (2026-12-08): backend unit + remote `connection.json` + own desktop HERMES_HOME + local-CLI stub + HERMES_HOME 2750; identity card pinned. See README "Desktop app".

**Gate 2 PASSED** (2026-12-08, LOG.md): doctor clean, SSE, approval deny/once via API, fast→deep residency,
prefix cache, desktop connects, web_search via local SearXNG, pet ready + state changes [SUZU-EYES].
Gate-2 extras now in force: web search = native SearXNG backend (keyless cloud fallback OFF, web_extract has
no provider until Phase 3); SearXNG 2026.12.6 pinned by digest with bing/mwmbl/mojeek/wikipedia; Reika's
`dist/` pet installed declaratively (Phase 5 replaces it with the Nix-built atlas and fixes scale/placement).

**Next: Phase 3** (`reika-guard` plugin + `reika-desktopd`). Read SPEC §0 and Phase 3 only.

**Deferred by Suzu (later phase):** deep `reasoning_effort` (template takes low/high/xhigh, not medium);
vision-aux routing (goes to fast, no mmproj); SearXNG egress outside the VPN (only if results are poor).

## Files

| Path | What |
|---|---|
| `docs/companion/SPEC.md` | the build spec, v3 |
| `docs/companion/STATE.md` | this file |
| `docs/companion/LOG.md` | gate records and evidence |
| `docs/companion/VERIFIED.md` | the VERIFY ledger, per revision |
| `assets/companion/pet/reika-kitsune/` | the finished art package, in the repo |
| `CLAUDE.md`, `.claude/settings.json` | session pointers and permission rules (spec §0.2) |
