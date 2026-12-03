#!/usr/bin/env bash
set -euo pipefail

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
mkdir -p "$root/fuzz/runs"
run="$root/fuzz/runs/6h-$(date -u '+%Y%m%dT%H%M%SZ')"
exec "$root/config_fuzzing.sh" --seconds 21600 "$run"
