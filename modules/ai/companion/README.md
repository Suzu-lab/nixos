# Reika's local services (docker compose)

Reika runs on Hermes (`../hermes/`, a native NixOS service) with a desktop side in
`../reika-desktopd/` (`reika-ctl`, the daemon, the Zen extension). This folder is the container
stack Hermes talks to on host loopback. The host side (Docker, GPU firmware, NVMe data dirs, the
`active.yaml` symlink) is declared in [../companion-host.nix](../companion-host.nix); the stack
itself is run imperatively with `docker compose` from here.

The old voice companion (Open-LLM-VTuber, the Electron avatar client, `companion-ctl`,
`ask-screen`, the nightly memory consolidation) was removed in Phase 7 (2026-12-19,
`docs/companion/LOG.md`). Its VRM and renders are archived in
`assets/companion/pet/reika-kitsune/reference/`.

## Files

| File | What it is |
|---|---|
| `docker-compose.yml` | The stack: `llama-swap`, `searxng`, `kokoro`; `restart: unless-stopped`, all published on 127.0.0.1 only. |
| `llama-swap.yaml` | Models, daily config: `fast` (Qwen3.5-4B, CPU, resident, preloaded) and `deep` (Qwen4-35B-A3B, GPU, on demand, `ttl: 600`; `deep-quick` = same process, thinking off). |
| `llama-swap-cpu.yaml` | Gaming-mode config: the same `fast`, no `deep`. |
| `searxng-settings.yml` | SearXNG template; sops-nix renders it with the secret to `/run/secrets/rendered/searxng-settings.yml`. |

On the NVMe (`/home/suzu/ai-models`): `models/` (GGUF weights), `llama-swap/active.yaml` (the
symlink), and kept for Phase 9 voice: `olv/models/` (faster-whisper / SenseVoice STT models) and
`tts/`.

## Running the stack

```bash
docker compose -f ~/nixos/modules/ai/companion/docker-compose.yml up -d      # start
docker compose -f ~/nixos/modules/ai/companion/docker-compose.yml down       # stop
docker compose -f ~/nixos/modules/ai/companion/docker-compose.yml logs -f    # tail logs
```

Edits to `llama-swap.yaml` need `docker restart companion-llama-swap-1` (read at start).

## llama-swap (models)

OpenAI-compatible proxy on `127.0.0.1:8080`; loads llama-server per request `model`. Residency:
the `cpu` group is `persistent`, so loading `deep` never evicts `fast`; `fast` never touches VRAM
(`-ngl 0`, `--no-mmproj-offload`). Image pinned by digest (llama.cpp b13024); flag notes at the top
of `llama-swap.yaml`.

### Verify

```bash
curl -s localhost:8080/v1/models | jq -r '.data[].id'     # deep, fast, fast-agents, fast-bolt
curl -s localhost:8080/running | jq -r '.running[].model' # fast (deep only after a deep request)
readlink ~/ai-models/llama-swap/active.yaml               # …/llama-swap.yaml
```

## Gaming mode

```bash
reika-ctl gpu-free   # → llama-swap-cpu.yaml: no deep, GPU free
reika-ctl gpu-back   # → llama-swap.yaml: deep loads on its next use
```

Both repoint the `active.yaml` symlink and restart only the llama-swap container; Hermes' chats
survive. A NixOS activation resets the symlink to the GPU config. Details:
`../reika-desktopd/README.md` ("Gaming mode"). `rp-on` / `rp-off` (`../roleplay/`) call the same two.

### Verify

```bash
reika-ctl gpu-free && curl -s localhost:8080/v1/models | jq -r '.data[].id'   # no deep
# Mod+A now → notification "… run `reika-ctl gpu-back` …", no screenshot taken
reika-ctl gpu-back && curl -s localhost:8080/v1/models | jq -r '.data[].id'   # deep is back
```

## SearXNG

Web search for Hermes' native `searxng` backend (`../hermes/default.nix`, `web.search_backend`),
on `127.0.0.1:8888`. Pinned by digest; bump only as its own step and re-run the engine tests.

### Verify

```bash
curl -s 'localhost:8888/search?q=nixos&format=json' | jq '.results | length'   # > 0
```

## Kokoro (TTS, for Phase 9)

`ghcr.io/remsky/kokoro-fastapi-cpu:v0.2.2` on `127.0.0.1:8880`. Nothing uses it until Phase 9
(voice); kept running and pinned so it is ready then.

### Verify

```bash
curl -s localhost:8880/v1/audio/voices | jq '.voices | length'   # > 0
```

## Stream deck — Ajazz AKP03E (OpenDeck)

Package and udev rules: [../../desktop/opendeck.nix](../../desktop/opendeck.nix). One-time GUI
setup: launch OpenDeck, install the `4ndv/opendeck-akp03` plugin (keep **0.8.1**), restart
OpenDeck. The key and knob layout (all `reika-ctl`) is in `../reika-desktopd/README.md` ("OpenDeck").

## Notes

- Containers talk by service name; `host.docker.internal` does NOT work here (the NixOS host
  firewall blocks container→host published ports). Hermes reaches the stack on host loopback.
- The stack survives reboots via `restart: unless-stopped` + Docker starting on boot.
