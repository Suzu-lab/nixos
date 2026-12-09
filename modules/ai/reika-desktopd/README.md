# reika-desktopd

The only component that touches Suzu's desktop session (spec §3, Phase 3). Python stdlib, a
systemd **user** unit running as Suzu, HTTP on the Unix socket `/run/reika/desktopd.sock`.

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

The browser endpoints answer 503 until Phase 4 connects the Zen extension (`Extension` class).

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
tests/companion/phase3/run.sh -q -k desktopd       # fakes for niri/wl-paste/grim/zenity

# after the switch (and a re-login or `systemctl --user start reika-desktopd`)
systemctl --user status reika-desktopd --no-pager
stat -c '%a %U:%G %n' /run/reika /run/reika/desktopd.sock   # 750 suzu:hermes, 660 suzu:hermes
reika-ctl status                                    # {"ok": true, "extension": false}
reika-ctl summon                                    # {"held": true, "grant": false, "fields": [...]}
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # context once
sudo -u hermes curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/context/take   # {}
sudo -u nobody curl -s --unix-socket /run/reika/desktopd.sock -d '{}' http://x/status         # permission denied
```
