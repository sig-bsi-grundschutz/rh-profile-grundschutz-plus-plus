#!/bin/bash
# Verify profiles/*/with-ids match selected-controls.json alt-identifier resolution.
set -eo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

python3 scripts/resolve_profile_alts.py check --all
