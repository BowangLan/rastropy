#!/usr/bin/env bash
# Retain the original Linux build command for existing callers.
set -euo pipefail
[[ "$(uname -s)" = Linux ]]
exec bash "$(dirname "$0")/build_preview_wheel.sh" "$@"
