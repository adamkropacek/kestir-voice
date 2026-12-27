#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
unset MEET_CAPTURE_E2E MEET_CHROME VOICE_TEST_BUNDLE PYTEST_ADDOPTS VOICE_INTERACTIVE_QA
export HF_HUB_OFFLINE=1 MEET_ENABLE_JOIN=0 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B mac/sample.py --optional
.venv/bin/python -B -m pytest -q -rs -p no:cacheprovider meetings/tests companion -k 'not LocalBrowserTests'
node --test extension_tests/*.test.cjs
