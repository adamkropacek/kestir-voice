#!/bin/bash
# Run only from a terminal. The fixtures use isolated Chrome and synthetic tracks.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -t 0 || "${CODEX_SANDBOX:-}" == seatbelt ]]; then
    echo "This opt-in test needs an interactive terminal with local Chrome available." >&2
    exit 1
fi
unset MEET_CHROME PYTEST_ADDOPTS
export MEET_CAPTURE_E2E=1 VOICE_INTERACTIVE_QA=1 MEET_ENABLE_JOIN=0 HF_HUB_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B -m pytest -p no:cacheprovider -v -s meetings/tests/test_{capture,chrome}.py -k LocalBrowserTests
