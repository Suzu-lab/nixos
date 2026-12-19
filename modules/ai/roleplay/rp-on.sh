#!/usr/bin/env bash
# rp-on — clear the decks for a SillyTavern roleplay session. Bound to the Ajazz AKP03E via OpenDeck
# alongside the gaming toggle. The single moment the GPU is handed to RP.
#
# What it does, and why it's MORE aggressive than gaming mode:
#   Gaming mode (`reika-ctl gpu-free`) only takes `deep` off the GPU. RP also wants the GPU, but
#   additionally the RAM/CPU for the 106B GLM-Air, so:
#
#   1. `reika-ctl gpu-free`: Reika's llama-swap on its CPU config (no `deep`), restarted, no warm-up:
#      VRAM is freed and only `fast` (4B, preloaded by llama-swap) stays in RAM. Nothing during RP can
#      load `deep` onto the GPU the RP model is holding; Reika's quick actions that need it say so.
#
#   2. Stop the image-generation engines outright. `imagegen-ctl free` only unloads the model — the
#      ComfyUI/SwarmUI ROCm/PyTorch allocator keeps ~2 GB mapped for the process's life, which the
#      tight 24B VRAM budget can't spare. `stop` docker-stops comfyui+swarmui (restart:unless-stopped
#      keeps them down until you Start them again). rp-off deliberately does NOT restart them — after
#      RP the GPU goes back to Reika, not the image stack; start imagegen manually when needed.
#
# Hermes and its chats are untouched: they live in Hermes, not in the llama-server process.
set -euo pipefail

RP="http://127.0.0.1:8081"            # this stack's llama-swap (SillyTavern backend)
notify() { notify-send "$@" 2>/dev/null || true; }

notify "🎭 RP mode ON" "Clearing the GPU…"

# Belt-and-suspenders: drop anything already resident in the RP instance (fresh sessions start clean).
curl -sf -X POST "$RP/api/models/unload" >/dev/null || true

reika-ctl gpu-free                                              # deep off the GPU (see header §1)

# Fully stop the image-gen engines to reclaim their held VRAM (see header §2). Same effect as
# `imagegen-ctl stop`, but inlined with raw docker — docker is in rp-on's runtimeInputs so it can't
# silently no-op on a headless PATH. Best-effort: RP still starts if they're already down or absent.
docker stop comfyui swarmui >/dev/null 2>&1 || true

notify "🎭 RP mode ON" "GPU clear, deep + imagegen stopped. Open SillyTavern."
echo "RP mode ON — GPU is clear. RP backend: $(curl -s "$RP/running" 2>/dev/null || echo unreachable)"
