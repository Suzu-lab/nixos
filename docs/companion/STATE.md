# STATE — Reika on Hermes

Read this first in every session, then `SPEC.md` §0 and the current phase only.

**Updated:** 2026-12-19 (Phase 7 built: old stack removed, awaiting switch + Gate 7 [APPROVAL])

---

## Where we are

**Phase 7 built 2026-12-19, awaiting Suzu's switch + Gate 7 sign-off** (LOG.md, same date). Old Reika stopped live
(client scope, `companion-olv-1`, `chat` unloaded). Build `rpw004d2…`. After the switch: `docker restart
companion-llama-swap-1` (configs lost `chat`), run the companion README verify blocks, Suzu signs off.
`reika-ctl` unification (2026-12-15): switched, knobs remapped, tested by Suzu.


**Phase 6 done. Gate 6 PASSED (2026-12-14, Suzu's approval; record at the end of LOG.md).** VERIFY results in
VERIFIED.md "Phase 6".

**Next (Phase 7, do not start without Suzu):** first finish "Unify on `reika-ctl`" below (built 2026-12-15;
left: switch, remap the knobs, hand checks), then Phase 7 proper once Suzu confirms the new Reika covers daily use (spec: archive check, then remove the old
stack). Phase 6 history follows.

**Exact next step (2026-12-14):** look on deep with native vision DONE and live (warm 27.6 s, 0 approvals, answer
accurate per Suzu); plugin restartTriggers + `reasoning_overrides.deep = high` live and verified. Remaining Gate 6:
[SUZU-EYES] DONE 2026-12-14: Mod+G, Mod+A, Mod+Shift+A and all six OpenDeck LCD actions by hand (VERIFIED.md). UX review DONE
2026-12-14 (`reviews/phase6-review.md`: 3 high, 6 medium, 8 low). Fixing (below), then re-measure, then Gate 6 record.
Review decisions (Suzu, 2026-12-14): H2 = in Zen only the tab's selection counts (empty = none), outside Zen the
primary selection + an excerpt in the chat title, refine gets no selection · M2 = polish auto-copies `<result>`
(wl-copy) + notification · M4 = plain summon holds 180 s, actions 60 s · extras: L1 deep-load/research-ready
notices, L4 double-press guard, L8 A/B lower reasoning for refine/polish, M6 ~30 s window wait + stay attached.
Fix without asking (agreed list): H1, H3, M1, M3, clear hold on failure, L2, L3, L5, L6, L7, stale docs; M5 re-measure.
**Built 2026-12-14 (all review fixes + decisions), awaiting switch:** `/nix/store/4641apmx…`; unit 187 passed, e2e
22/22. After the switch: restart `reika-desktopd` (user unit), then hand checks + re-measure (timings land in
`~/.local/state/reika-ctl/runs.jsonl`; L8 A/B via `reika-ctl summon --action polish --reasoning none|low`).
Switched + verified by Suzu 2026-12-14 ("everything working"). A/B done → **refine/polish = low**; plus (Suzu's idea)
refine/polish use **warm `deep`** when loaded+ready, never load it (switched `ddnflp5m…`). Measured: refine deep 12 s
(fast 21), polish deep-at-low 44–110 s (700–1,500 tokens) → polish uses **`deep-quick`** (llama-swap `setParamsByID`,
same process, `reasoning_effort: off` forced). Switched + live-checked; Suzu: polish quality
holds (10.6 s warm), pt-BR fine. Then: one-version rule (2+ `<result>` → nothing written/copied) and text-only turns
for refine/polish (reika-guard blocks tools in the summoned turn; 5 prompts tonight came from fast polish + research).
Built `sdbw8wrz…`; awaiting switch, then Gate 6 record (draft in LOG.md) for Suzu's approval.
Decided 2026-12-14 (Suzu), switched and verified by hand (VERIFIED.md): looks carry **no text** (no selection, no draft; window +
page metadata stay); `look`/`look-region`/`research` check llama-swap's model list first and, when `deep` is not
listed (gaming mode), stop with a notification to run `companion-ctl gpu-back`. Tests 164 passed; build `i24hka0j…`.
Live since 2026-12-14: native vision config (`yyl5npsf…`), fast mmproj F16 (CPU, VRAM unchanged 506 MiB), fast preload.
Decisions 2026-12-12 (Suzu): look/look-region on `deep`; deep sees images natively, fast's via deep's description;
fast mmproj F16 = safety net only; capture = focused output; vision reasoning default; preload `fast`.
Done 2026-12-12 (LOG.md): prefix-cache check (same-day sessions share the full prefix, 21 tokens prefilled; tool
schemas come first in the template); warm `look` 137.5 s, 0 approvals (deep generation 81 s is the cost).
All switched and live as of 01:48 (build `rfsd1s26…`, Zen extension v0.1.2).
Scripted Gate 6 runs (LOG.md): polish 0 approvals · look 0 · refine 0, written back, refusal ok · research (deep +
reika-extract) 0 approvals, 136 s, sourced. Added during Phase 6 beyond the plan (all Suzu-approved): auto
write-back from `<result>` (post_llm_call), write-back notifications, grant 300 s, research on `deep`,
reika-extract (local web_extract), page/text-box selection in the extension, tool_call unwrap in reika-guard.
Open for Suzu (not Phase 6): background memory review blocked in tainted chats (`memory` medium + taint).
**Incident 2026-12-09:** a redaction bug printed the desktop session token (`~/.config/Hermes/connection.json`,
sops `hermes_desktop_token`) into the Claude transcript. Suggested Suzu rotate it.

Phase 6 decisions (Suzu, 2026-12-09):
| Topic | Decision |
|---|---|
| Turn start | **Auto-submit**: `reika-ctl` (as Suzu) captures context, starts a new session on the local backend with the action prompt (`/<skill>` + Clawd's prompt text), then `hermes://open/<sessionId>` + niri focus on app_id `hermes`. To VERIFY first: the app shows an in-flight session started from outside. |
| Put-side focus | **Track Zen focus since the summon**: refuse only if another Zen window/tab got focus after it; Hermes app focus in between is fine. Extension's same-tab/field check stays. |
| Vision | `auxiliary.vision` → **deep** (settles the deferred vision-aux item). Mod+A image reaches Reika as a capture path for `vision_analyze`. |
| OpenDeck LCD 1-6 | Summon · Refine my draft (comment-refine) · Polish selection (writing-polish) · Look at screen · Look at region · Research selection/page (web-research). Knobs unchanged; gpu-free/back dropped (cockpit remake). |
| Client | `reika-ctl` (keys rebound from `companion-ctl`, which retires in Phase 7). |
| Folder skills | No folders granted beyond her own workspace → build-triage / file-organizer work only there and say so. |

**Phase 5 done and live. Gate 5 PASSED (2026-12-09, Suzu's approval).**

Phase 5 in force:
| Topic | Value |
|---|---|
| Pet build | `modules/ai/hermes/pet.nix`: Nix bake of the art package; `checks.x86_64-linux.reika-pet` (validator twice + dist compare); `.#reika-pet-contact` |
| Install | `hermesHomeFiles` with **one store path per file** (`installFiles`) + assertion — a subpath string installs as text |
| Scale | DP-1 output scale **1** (Suzu, `displays.nix`); app zoom **100 %** (Suzu); `display.pet.scale = 1.0` → pixel-exact |
| Roam | **on** (app toggle, localStorage); pet stays in-window |
| Upstream gaps accepted | desktop: every finished turn → `jump`; `wave` and `failed` unreachable at REV-C (LOG.md Phase 5) |
| Review | Character review mediums M1/M2 (front tail, front run) **accepted as-is** by Suzu |
| Probe | `tests/companion/phase5/run.sh` (CDP on 127.0.0.1; launch app with `--remote-debugging-port=0`, use the inner process's port) |

**Phase 4 done and live.** Gate 4 passed 2026-12-09; live checks recorded the same day.

`fast` = Qwen3.5-4B (CPU, 9/10 battery, 11 tok/s). `deep` = Qwen4-35B-A3B (GPU auto-fit
`--fit-target 6144`, 8/10, 25 tok/s, leaves ~6.3 GiB VRAM). Engine: llama-swap v279 / llama.cpp
b13024, pinned by digest. Both residency-verified.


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

**Phase 6 — RESOLVED by Suzu 2026-12-09 (track Zen focus since summon):** the put-side "Zen window focused" check (review M3) breaks the
intended flow. Summon in Zen → type in the Hermes composer → Reika writes back: at put time the composer has
focus, so the daemon refuses ("Zen window not focused"). Phase 6 must choose: either track Zen window focus
changes since the summon (refuse only if another Zen window got focus), or accept the composer as the
focused app. Today the write works only if Suzu clicks back into the Zen field before Reika answers.

**Unify on `reika-ctl` — BUILT 2026-12-15, awaiting switch** (LOG.md, same date). Moved from `companion-ctl`:
`volume`, `mic-gain`, `brightness`, `displays-toggle` (system-wide, same tick maths, in
`modules/ai/reika-desktopd/system-controls.sh`) and `gpu-free` / `gpu-back` (`reika_ctl.py`). Cockpit and `rp-off`
call `reika-ctl`. `companion-ctl` forwards the old names, so the knobs work before the remap.
Left for Suzu: switch, remap the four knob commands (reika-desktopd README "OpenDeck"), hand checks.
**Phase 7 also removes:** `companion-ctl` (what is left only drives the old client) and `_warm_chat` in `reika_ctl.py`
with the `chat` model. SPEC.md still says `companion-ctl summon` in Phases 3–6 (lines ~461, 502, 747): the built
command is `reika-ctl summon`.

**OpenDeck note (2026-12-14):** keep the akp03 plugin at **0.8.1**. 0.11.0 registers the deck but OpenDeck
2.12.0's window shows "No devices", and the re-registration blanked the key profile. Back up
`~/.config/opendeck/profiles` before touching plugins. The bundled starterpack (Run Command) copy in
`~/.config/opendeck/plugins` breaks after a glibc bump + GC (stale store interpreter); fix = delete it and
restart OpenDeck. Both are outside the Reika build (Suzu's `opendeck.nix` / `pkgs/opendeck`).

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
Gate-2 extras now in force: web search = native SearXNG backend (keyless cloud fallback OFF; [Phase 6: web_extract now local, reika-extract] web_extract had
no provider until Phase 3); SearXNG 2026.12.6 pinned by digest with bing/mwmbl/mojeek/wikipedia; Reika's
`dist/` pet installed declaratively (Phase 5 replaces it with the Nix-built atlas and fixes scale/placement).

**Phase 3 decisions (Suzu, 2026-12-08)** — VERIFY results in VERIFIED.md "Phase 3":
| Topic | Decision |
|---|---|
| Shared uid | The agent's terminal runs as `hermes`, same as the plugin → it can read anything the plugin can. So the **daemon enforces every sensitive action itself**: agent-requested `screen_capture` → the daemon (as Suzu) asks Suzu with a desktop yes/no; draft grants checked by the daemon. No Hermes "approval id" is trusted. |
| Transport | **Unix socket under `/run/reika/`** (Suzu-owned, group `hermes`), access split by **SO_PEERCRED uid**: Suzu → summon side, `hermes` → Hermes side. **No sops token.** Phase 4's extension gets its own listener. |
| Approvals | Plugin approvals can't hide session/always. **Shell and URL egress: one-shot** (per-call rule key). **Non-shell medium tools: a "session" answer may cover the session** (rule key per tool + reason). Pin `command_allowlist` empty in Nix so a stray "always" is wiped on rebuild (verify the merge replaces lists). |
| Mod+A image | Phase 3 builds daemon capture + agent `screen_capture` (taints). **Attaching a key-press image to the chat moves to Phase 6.** |

**Built (2026-12-08), awaiting Suzu's switch + the Security review:**
- `modules/ai/hermes/reika-guard/` (plugin) wired via `extraPlugins` + `plugins.enabled`; `command_allowlist = []`.
- `modules/ai/reika-desktopd/` (user unit, `/run/reika/desktopd.sock`, `reika-ctl`), enabled on yosai.
- `tests/companion/phase3/` — 45 tests, all pass on the pinned Hermes interpreter (`run.sh`);
  mutation check: neutered plugin → 10 attack/taint tests fail.
- `nixos-rebuild build --flake path:…#yosai` OK (`path:` because the new files are untracked).
- Ported Clawd logic credited in `CREDITS.md`; Clawd source pinned at `21248d9b`.

**Gate 3 PASSED** (82 tests; review findings 1-16 + follow-ups A-D fixed, verified by the reviewer).
Switched 2026-12-08; reika-desktopd live checks pass, socket role checks pass, live chat check passed
2026-12-09 (search: no prompt; tainted `browser_exec`: one reika-guard prompt). **Phase 3 closed.**
Add-ons 2026-12-09 (LOG.md): ungoogled-chromium for `browser_exec` (switched, Chromium launches); her scripts
forgot `print()`, so `SOUL.md` now has a one-line page-reading recipe. Verified live: `deep` and, in a new
chat, `fast` both read a GitHub README through `browser_exec`.
**Phase 4 decisions (Suzu, 2026-12-09)** — VERIFY results in VERIFIED.md "Phase 4":
| Topic | Decision |
|---|---|
| Transport | **Native messaging**, not the spec's 127.0.0.1 WebSocket + pairing code. Zen starts a Nix-built host (runs as Suzu) that connects to `/run/reika/extension.sock` (0600, SO_PEERCRED uid = Suzu). Daemon stays AF_UNIX-only. "Pairing" = host manifest `allowed_extensions` + uid check. Host is a standalone package in the reika-desktopd module (HM-independent; without HM it moves to a `wrapFirefox` override or one dotfile). |
| Signing | **Unsigned** `.xpi` force-installed via `zen.nix` policies (`file://` store path) + locked `xpinstall.signatures.required = false` (Zen 1.25.1b has `MOZ_REQUIRE_SIGNING: false`). |
| Containers | Pages and drafts readable in **every container**; private windows excluded (extension default). |

**Review decisions (Suzu, 2026-12-09):** reads allowed while Zen unfocused (hardened: sensitive fields
refused, 3 s rate limit, badge flash); grant write without prompt accepted + documented (M2);
hand installs limited to AMO via `"*".install_sources` (not blocked: ~25 synced add-ons). Extension
versions are locked to source hashes (`zen-extension.lock.json`): bump the version on every change.
Later (not a phase): declare all Zen add-ons in zen.nix and turn off add-on sync.

**Gate 4 PASSED (2026-12-09; LOG.md).** Final: 104 unit tests, e2e 21/21, build `/nix/store/c49a5s2j…`.
Carry into Phase 6: the put-side focus question under "Open questions".

**Built (2026-12-09):**
- `modules/ai/reika-desktopd/zen-extension/` (MV2 "Reika for Zen", id `reika-desktopd@yosai.local`),
  `native_host.py`, `ExtensionBridge` in `reika_desktopd.py`; `.xpi` + host package in `default.nix`.
- reika-guard registers `browser_get_page`/`browser_get_draft`/`browser_put_draft` (toolset `reika`).
- `modules/programs/zen.nix`: force-install `.xpi`, locked `xpinstall.signatures.required=false`,
  `nativeMessagingHosts` — all only when reika-desktopd is enabled.
- Tests: `tests/companion/phase3/run.sh` 100 passed; `tests/companion/phase4/run.sh` (headless Zen,
  real policies minus AMO add-ons) 18/18; mutation (click + requestSubmit) → 2 checks fail.
- `nixos-rebuild build --flake path:…#yosai` OK (`/nix/store/sbfwrby6…`).
- Review brief: `docs/companion/reviews/phase4-brief.md`.


**Later (Suzu, 2026-12-09): remake the cockpit after the Reika remake.** `modules/nixos/cockpit/` was built
for the old OLV stack. Known problem: "Free GPU" (`companion-ctl gpu-free`) repoints llama-swap to
`llama-swap-cpu.yaml`, which has no `deep`, so Hermes gets `404 no router for requested model` and Suzu only
sees "The AI service could not complete this request". The new cockpit should show when `deep` is parked
(and offer GPU back), and cover Hermes, reika-desktopd and the new model routes. Not part of any phase yet;
after Phase 7.

**`web_extract` — DONE in Phase 6 (2026-12-10), no Firecrawl.** The old plan (self-hosted Firecrawl stack) is
dropped: Hermes lets a plugin register an extract provider, so `modules/ai/hermes/reika-extract/` (local fetch +
readable text, no JavaScript) is the backend (`web.extract_backend = "reika-local"`). VERIFIED.md "Phase 6";
live: Red fox page 1 URL/1 ok, research 2 URLs/2 ok, 0 prompts. JavaScript-only pages still need `browser_exec`.
If that ever matters, a JS-rendering backend can be added later the same way.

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
