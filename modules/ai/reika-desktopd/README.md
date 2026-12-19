# reika-desktopd

The only component that touches Suzu's desktop session (spec §3, Phases 3-4). Python stdlib, a
systemd **user** unit running as Suzu, HTTP on the Unix socket `/run/reika/desktopd.sock`, plus
the link to the Zen extension on `/run/reika/extension.sock`.

| File | What |
|---|---|
| `reika_desktopd.py` | the daemon, incl. `ExtensionBridge` (Phase 4) |
| `native_host.py` | native-messaging host Zen starts for the extension (Phase 4) |
| `zen-extension/` | "Reika for Zen", a Firefox WebExtension (MV2), ported from Clawd (MIT) |
| `zen-extension/vendor/` | Mozilla Readability + its Apache-2.0 licence, from Clawd's copy |
| `default.nix` | user unit, `reika-ctl`, the `.xpi` and the native-host package |

## Who may call what

The role comes from the kernel (`SO_PEERCRED`), not from a token:

| Caller uid | Endpoints |
|---|---|
| Suzu (the daemon's own uid) | `POST /summon {action?}`, `/screen/user_capture {region?}`, `/status` |
| `hermes` | `POST /context/take {turn_id}`, `/screen/capture {reason}`, `/browser/get_page`, `/browser/get_draft`, `/browser/put_draft {grant_id, turn_id, text}` |
| anyone else | 403 |

`/run/reika` is `0750 suzu:hermes` and the socket is `0660`, so other users can't even reach it.
There's no token because the agent's terminal runs as `hermes` and could read one.
For the same reason, the daemon makes every sensitive decision itself:

- **`/screen/capture`** (the agent asks): a zenity yes/no on Suzu's desktop with Reika's reason,
  labelled as text she wrote. Deny is the default button. Deny, close, or no answer in 60 s means no.
  One request at a time, at most one per 30 s, and none for 120 s after a deny.
- **`/screen/user_capture`** (Suzu pressed the key): no dialog; the key press is consent. The PNG
  is held with the summon context. Delivering it into the chat is Phase 6.
- **`/browser/put_draft`** needs the live summon grant: right grant id, same turn as the
  `/context/take` that handed it out, unused, under 120 s old, and the extension must report the
  tab and field focused **now** are the ones captured at summon. Tab and field ids the caller
  sends are ignored. One attempt per grant.
- **Summon context** is held in memory for 60 s and handed out once. Nothing goes to disk.
  Captures go to `/run/reika/captures/` (tmpfs, 0640 group hermes); files older than 10 min are
  deleted on the next request of any kind.
- Requests: body ≤ 256 KiB (negative lengths refused), 10 s socket timeout, ≤ 16 connections,
  unit `MemoryMax=128M`, `TasksMax=64`.

There's no endpoint that clicks, types, submits or injects input.

The browser endpoints answer 503 while the Zen extension isn't connected, and 409 when it refuses
(no web page active, field gone, not a text field). `get_page`/`get_draft` read the **active tab**
of the last focused Zen window only; tab ids from the caller are ignored.

- **Read limits:** one read at a time, at least 3 s apart (`READ_MIN_GAP`), so a hermes-uid loop
  can't turn them into a live feed (Security review H1/L1). Excess calls get 429. Each read flashes
  👁 on the toolbar button.
- **Reads don't need Zen focused** (Suzu, 2026-12-09), so "what's this page?" works from the Hermes app.
- **Summon** captures page and draft only while Zen (`app_id` `zen-beta`/`zen`) is the focused
  window, and only if the extension's tab is in a focused Zen window. A private window is
  invisible to the extension, and its "last focused" falls back to the newest normal window
  (review M3).

## Zen extension (Phase 4)

Suzu chose native messaging over the spec's 127.0.0.1 WebSocket and pairing code (2026-12-09):

```
Zen ── Reika for Zen ──stdio──► reika_desktopd host (Nix, runs as Suzu) ──► /run/reika/extension.sock
                                                                               0600 suzu, SO_PEERCRED
```

- Nothing listens on the network, and the unit keeps `RestrictAddressFamilies=AF_UNIX`.
- `hermes` can't open `extension.sock` (0600, and the uid is checked again at accept).
- "Pairing" means two things: the host manifest's `allowed_extensions` (only
  `reika-desktopd@yosai.local` may start the host) and the uid check. The newest connection wins,
  so a Zen restart replaces the old link and fails its pending requests.
- Protocol: one JSON object per line. Daemon → `{id, method, params}`, where the method is
  `snapshot`, `getPage`, `getDraft` or `putDraft`. Extension → `{id, result|error}`, plus
  `{type: "hello"}` once. Lines over 2 MiB drop the link. Timeouts: snapshot 1.5 s, page 15 s,
  draft 3 s, put 5 s.
- The extension only answers requests. It never clicks, presses keys or submits.
  - `putDraft` refuses unless the active tab and the focused field are the ones named. The daemon
    checked this against the grant; the extension checks again just before writing.
  - It refuses if the element isn't an editable text field (`textarea`, text-like `input`, but
    never `password`; or contenteditable, including inside open shadow roots).
  - **Sensitive inputs never count as text fields**, for reading or writing: `autocomplete` `cc-*`,
    `one-time-code`, `current-password`/`new-password`, `username`, `webauthn`, and
    `inputmode=numeric` (review H1).
  - Focus is re-checked inside the same injected call that writes (review L2).
  - Field ids are random tokens kept in the extension's content-script sandbox. The page can't
    read or forge them, and a reload invalidates them.
  - Writing uses the native value setter + `input` (no synthetic `change`, which pages often turn
    into a submit; review L3), or `execCommand('insertText')` for rich editors. That fires trusted
    `beforeinput`/`input`, never key or click events.
- **Restore**: after a write the toolbar badge shows ↺. The popup shows the previous draft with a
  "Restore previous draft" button (one level, same tab and field, as long as that field still exists).
- Page text: Clawd's Reddit extractor (post + comments), then Mozilla Readability, then visible
  text. Capped at 24,000 chars. Unlike Clawd, it never scrolls the page.
- Private windows: extensions don't run there (Firefox default; the policy doesn't change it).

## Install

- `../../programs/zen.nix` (only when this module is enabled):
  - `policies.ExtensionSettings` force-installs `file://<store>/reika-zen-extension-<v>.xpi`.
  - `Preferences."xpinstall.signatures.required" = false`, locked (Suzu, 2026-12-09: unsigned).
  - `nativeMessagingHosts = [ zenExtension.nativeHost ]`.
  - `ExtensionSettings."*".install_sources = [ "https://addons.mozilla.org/*" ]`: hand installs
    only from AMO. With signature checks off, this stops an unsigned file install from taking
    Reika's id (review L4). Policy installs, Firefox Sync and existing add-ons are unaffected.
    Declaring every add-on in zen.nix and turning off add-on sync is a possible later task.
- Policies may set the pref only because Zen is built with `MOZ_REQUIRE_SIGNING=false`. If a Zen
  update flips that, the pref is ignored and the extension stops installing.
- **Versioning (review M1):** Zen re-tries the `file://` install on every start, but installs it
  only when its version is **newer** than the installed one.
  - `zen-extension.lock.json` maps each released version to the hash of `zen-extension/`.
  - The build fails if the sources changed under an existing version. To fix it, bump `version` in
    `manifest.json`, rebuild, add the hash from the error message, then **restart Zen**.
  - Never edit a recorded entry once that version has been switched to. The build also fails if
    the manifest version isn't the highest one in the lock (Zen refuses downgrades).
- On Zen, nixpkgs' `wrapFirefox` links the host manifest into `~/.mozilla/native-messaging-hosts/`
  at each launch. Zen has no `MOZ_SYSTEM_DIR` patch.
- **Leaving Home Manager:** the host is a plain package (`zenExtension.nativeHost`, the manifest
  under `lib/mozilla/native-messaging-hosts/`). Without HM:
  - wrap Zen yourself (`wrapFirefox zen-unwrapped { nativeMessagingHosts = [ … ]; }`; the Zen
    flake documents this override), or place the manifest as
    `~/.mozilla/native-messaging-hosts/reika_desktopd.json` with hjem, nix-maid or stow;
  - policies go to the unwrapped Zen's `policies` override, as the HM module does today.

## Client

```sh
reika-ctl summon [--action refine]   # capture focused window + primary selection now
reika-ctl capture [--region]         # Mod+A / Mod+Shift+A (bound to keys in Phase 6)
reika-ctl status
```

The spec names `companion-ctl summon`. `companion-ctl` belongs to the old stack, so the new
client is `reika-ctl`. Phase 6/7 decides whether the two merge.

## Sandbox

Only `NoNewPrivileges`, `RestrictAddressFamilies=AF_UNIX`, `LockPersonality` and
`SystemCallArchitectures`. In a user unit, `PrivateNetwork`/`ProtectSystem`/`ProtectHome` make
systemd add a user namespace. Inside it, the hermes uid from `SO_PEERCRED` reads as `nobody` and
`chgrp hermes` fails.

## Verify

```sh
tests/companion/phase3/run.sh -q                   # daemon, bridge and plugin (fakes for desktop + Zen)
tests/companion/phase4/run.sh                      # Gate 4 e2e: headless Zen, real extension + host, 21 checks

# after the switch (and a re-login or `systemctl --user start reika-desktopd`)
systemctl --user status reika-desktopd --no-pager
stat -c '%a %U:%G %n' /run/reika /run/reika/desktopd.sock   # 750 suzu:hermes, 660 suzu:hermes
reika-ctl status                                    # {"ok": true, "extension": false}
reika-ctl summon                                    # {"held": true, "grant": false, "fields": [...]}
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # context once
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # {}
sudo -u nobody curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/status         # permission denied

# Phase 4, after the switch + restarting the user unit + restarting Zen
stat -c '%a %U %n' /run/reika/extension.sock        # 600 suzu
readlink ~/.mozilla/native-messaging-hosts/reika_desktopd.json   # /nix/store/…-reika_desktopd.json/…
reika-ctl status                                    # {"ok": true, "extension": true}
# Zen: about:addons lists "Reika for Zen" (cannot be removed); the toolbar button has no "!" badge.
sudo -u hermes curl -s --unix-socket /run/reika/extension.sock http://x/   # permission denied
# With a web page in front: hermes side reads it
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/browser/get_page | head -c 300
```

The e2e test (`tests/companion/phase4/`) builds a test Zen (`zen-under-test.nix`): the same unwrapped
Zen, wrapper and evaluated policies, with only this extension in `ExtensionSettings`, so it runs
offline. It drives Zen over WebDriver BiDi (geckodriver refuses non-Firefox binaries) and sets
`MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1` so it can open the popup page and click Restore. Headless Zen
hides its first tab from the tabs API, so the test opens a new one. Check 7 restarts on the same
profile with a `version + ".1"` build (`bumped = true`) and expects the new version's hello.

## Residual risks (Phase 4)

- **A grant is a no-prompt write into the page** (review M2; Suzu, 2026-12-09: accepted, as the
  spec does). A thread can tell Reika to slip something into the rewrite, e.g. a fact from her
  memory, which sits in her prompt. Page scripts (autosave, analytics) see the box's `input`
  events and can read the text before Suzu reviews it. Only URLs in the text are egress-checked.
- **Unprompted reads.** Anything running as `hermes` can read the front tab and the focused
  (non-sensitive) field, rate-limited and badge-flashed, even while Suzu is in another app.
- **The "same turn" part of a grant is plugin-only** (review L5). The daemon receives the turn id
  that was stored with the grant. A hermes process that ran `/context/take` itself (the terminal
  can) passes it. What the daemon enforces: single use, 120 s, same tab and field focused.
- **Extension id** `reika-desktopd@yosai.local` isn't claimed on AMO. Someone could publish a
  signed add-on with that id there, and the AMO-only rule would allow it, but only if Suzu clicks
  install. about:debugging "Load Temporary Add-on" isn't gated either, but that also needs Suzu's
  hands.
- **Newest connection wins** on `extension.sock`. A second Zen instance or profile running as Suzu
  takes the link (logged as a warning).

