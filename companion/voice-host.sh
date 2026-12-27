#!/bin/sh
set -eu
here="$(cd "$(dirname "$0")" && pwd -P)"
exec "$here/../.venv/bin/python" -I -B "$here/native.py" "${1:-}"
