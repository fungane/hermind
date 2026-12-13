#!/usr/bin/env bash
#   hermind/tools/deploy.sh [PROFILE]   (default: default)
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$SRC/hermind_cli.py" install-hermes --profile "${1:-default}"
