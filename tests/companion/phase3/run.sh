#!/usr/bin/env bash
# Run the Phase 3 suite on the pinned Hermes package's own interpreter, so the plugin is loaded
# through Hermes' real discovery and hook dispatch. pytest comes from the same Python package set
# (the module docs' `package.python.pkgs`) and is APPENDED to sys.path, so it can never shadow a
# package of Hermes' sealed venv.
# Usage: tests/companion/phase3/run.sh [pytest args]
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../.." && pwd)"
eval_expr='let f = builtins.getFlake (toString '"$repo"'); p = f.nixosConfigurations.yosai.config.services.hermes-agent.package; in'
hermes_bin="$(nix eval --raw --impure --expr "$eval_expr \"\${p}/bin/hermes\"")"
python="$(grep -o '/nix/store/[^"]*-hermes-agent-env/bin/' "$hermes_bin" | head -1)python3"
pytest_path="$(nix eval --raw --impure --expr "$eval_expr p.python.pkgs.makePythonPath [ p.python.pkgs.pytest ]")"
nix build --no-link --impure --expr "$eval_expr p.python.pkgs.pytest" >/dev/null
export HERMES_BUNDLED_PLUGINS="$(dirname "$hermes_bin")/../share/hermes-agent/plugins"
cd "$repo"
exec "$python" -I -c '
import sys
sys.path += sys.argv[1].split(":")
import pytest
sys.exit(pytest.main(sys.argv[2:]))
' "$pytest_path" -p no:cacheprovider tests/companion/phase3 "$@"
