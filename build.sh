#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAGE="$(mktemp -d)"

cleanup() {
    rm -rf "$STAGE"
}
trap cleanup EXIT

CONSTRAINTS="$STAGE/constraints.txt"

cd "$SCRIPT_DIR"
uv export --locked --all-extras --no-dev --no-emit-project --no-hashes --quiet --output-file "$CONSTRAINTS"
uv build --wheel --out-dir "$STAGE"

WHEELS=("$STAGE"/flight_agent-*.whl)
if [[ ${#WHEELS[@]} -ne 1 ]]; then
    echo "Expected one flight-agent wheel." >&2
    exit 1
fi

mkdir -p "$SCRIPT_DIR/dist"
WHEEL_NAME="$(basename "${WHEELS[0]}")"
INSTALLED_WHEEL="$SCRIPT_DIR/dist/$WHEEL_NAME"
cp "${WHEELS[0]}" "$INSTALLED_WHEEL"

uv tool install --python 3.12 --force --reinstall-package flight-agent --constraints "$CONSTRAINTS" "flight-agent[scratch,framework,evaluation] @ file://$INSTALLED_WHEEL"

if command -v flight-agent >/dev/null 2>&1; then
    echo "Ready. Run flight-agent."
else
    echo "Run 'uv tool update-shell' and reopen your terminal, then run flight-agent."
fi
