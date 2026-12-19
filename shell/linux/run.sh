#!/usr/bin/env bash
# Launch the TLH-strata GTK3/WebKit2 native window.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${TLH_STRATA_PYTHON:-python3}" "$HERE/tlh_strata_shell.py" "$@"
