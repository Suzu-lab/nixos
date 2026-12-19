#!/usr/bin/env bash
# rp-off — end the roleplay session and hand the GPU back to Reika. Bound to the AKP03E via OpenDeck
# next to rp-on. The mirror of rp-on: the other explicit VRAM handoff.
#
#   1. Drop whatever RP model is loaded, freeing the GPU.
#   2. `reika-ctl gpu-back` — Reika's llama-swap back on its GPU config; `deep` loads on its next use.
set -euo pipefail

RP="http://127.0.0.1:8081"            # this stack's llama-swap (SillyTavern backend)
notify() { notify-send "$@" 2>/dev/null || true; }

notify "🎭 RP mode OFF" "Dropping the RP model, giving the GPU back to Reika…"

curl -sf -X POST "$RP/api/models/unload" >/dev/null || true   # free the GPU
reika-ctl gpu-back                                              # deep can load again

echo "RP mode OFF — RP backend: $(curl -s "$RP/running" 2>/dev/null || echo unreachable)."
