# Phase 0 host prep for the containerized local AI companion stack.
#
# The whole point of the containerized design (see the build guide) is that the
# host stays minimal: it only provides the in-kernel amdgpu driver + firmware,
# the /dev/dri device nodes, and Docker. The services Reika (Hermes, modules/ai/hermes)
# uses — llama-swap over llama.cpp Vulkan, SearXNG, and Kokoro TTS kept for Phase 9 —
# run in containers managed imperatively via `docker compose` (companion/docker-compose.yml).
# No ROCm on the host.
{
  config,
  lib,
  pkgs,
  username,
  ...
}:
let
  cfg = config.suzu.ai.companionHost;
  inherit (lib) mkEnableOption mkIf mkOption types;
in
{
  options.suzu.ai.companionHost = {
    enable = mkEnableOption "Docker host prep for the containerized AI companion stack";

    dataDir = mkOption {
      type = types.str;
      default = config.suzu.ai.dataDir;
      defaultText = "config.suzu.ai.dataDir";
      description = ''
        Base directory on the dedicated NVMe for this stack's data (models and per-service
        container volumes). Defaults to the shared AI root declared in modules/ai/common.nix;
        override only to move this one stack off it. Subdirectories are created declaratively below.
      '';
    };
  };

  config = mkIf cfg.enable {
    # Container runtime. The stack itself is brought up by hand with docker
    # compose; NixOS only provides the daemon.
    virtualisation.docker.enable = true;
    users.users.${username}.extraGroups = [ "docker" ];

    # Host GPU bits the containers rely on: amdgpu/RDNA4 firmware and the
    # /dev/dri render node. Host Mesa is harmless and handy for debugging.
    hardware.graphics.enable = true;
    hardware.enableRedistributableFirmware = true;

    # Declarative version of the guide's `mkdir -p .../{models,olv,...}` step,
    # owned by the user so imperative docker/hf work needs no sudo.
    systemd.tmpfiles.rules = config.suzu.ai.mkDirs cfg.dataDir [
      "models"
      "llama-swap"
      "olv"                # olv/models: faster-whisper STT models, kept for Phase 9 voice
      "searxng"
      "letta"
      "tts"
      "compose"
      "dropbox"
      "src"
    ]
    # The llama-swap active config is a symlink `reika-ctl gpu-free|gpu-back` repoints (GPU ↔ CPU).
    # `L+` forces it back to the GPU config on every activation, so a nixos-rebuild / reboot brings
    # `deep` back even if gaming mode was left on. compose mounts this symlink.
    ++ [
      "L+ ${cfg.dataDir}/llama-swap/active.yaml - - - - /home/${username}/nixos/modules/ai/companion/llama-swap.yaml"
    ];

  };
}
