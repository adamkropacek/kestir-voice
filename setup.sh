#!/bin/bash
# Set up a checkout and test the local service without launching a browser.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset PYTHONHOME PYTHONPATH

fail() { printf 'Setup stopped. %s\n' "$*" >&2; exit 1; }

[[ "$(uname -sm)" == "Darwin arm64" ]] || fail "Use a native Apple Silicon Mac terminal."
xcode-select -p >/dev/null 2>&1 && xcrun --find swiftc >/dev/null 2>&1 ||
    fail "Run xcode-select --install, finish installation and retry."
/usr/bin/swift -e 'import AppKit
    if NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.google.Chrome") == nil { exit(1) }' ||
    fail "Check your Xcode Command Line Tools and install Google Chrome in Applications."

# Match the search order used by the desktop launcher.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for tool in uv ffmpeg ffprobe; do
    command -v "$tool" >/dev/null || fail "Install $tool and run ./setup.sh again."
done
ffprobe -version >/dev/null || fail "Check your ffprobe installation."
ffmpeg -hide_banner -protocols | awk '
    /^Input:/  { mode = "in" }
    /^Output:/ { mode = "out" }
    $1 == "fd" { fd[mode] = 1 }
    END { exit !(fd["in"] && fd["out"]) }
' || fail "Install FFmpeg with fd support for both input and output."
if ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 22 ? 1 : 0)' 2>/dev/null; then
    echo "Install Node.js 22 or later before running ./verify_offline.sh." >&2
fi

if [[ ! -e .venv && ! -L .venv ]]; then
    uv venv --python 3.12 .venv
fi
for python in .venv/bin/python .venv/bin/python3; do
    [[ ! -L .venv && -x "$python" ]] && "$python" -I -c '
import platform, sys
from pathlib import Path
sys.exit(not (sys.version_info[:2] == (3, 12) and platform.machine() == "arm64"
              and sys.prefix != sys.base_prefix and Path(sys.prefix) == Path.cwd() / ".venv"))' ||
        fail "Move the existing .venv aside and rerun ./setup.sh to create an arm64 Python 3.12 environment."
done
uv pip install --python .venv/bin/python -r requirements-dev.txt

echo "Checking Whisper Large v3 Turbo (1.6 GB on first download)..."
.venv/bin/python -B - <<'PY'
import hashlib
from huggingface_hub import hf_hub_download
from meetings.mac_speech import _REVISION, _SNAPSHOTS

repo = "mlx-community/whisper-large-v3-turbo"
cache = _SNAPSHOTS.parent.parent
snapshot = _SNAPSHOTS / _REVISION
for name, digest in {
    "config.json": "b34fc29e4e11e0a25e812775dd67f4dd16fc2c8eb43d28ae25ff7d660ecb6379",
    "weights.safetensors": "951ed3fc1203e6a62467abb2144a96ce7eafca8fa77e3704fdb8635ff3e7f8a6",
}.items():
    path = snapshot / name
    if not path.is_file():
        try:
            hf_hub_download(repo, name, revision=_REVISION, cache_dir=cache, token=False)
        except OSError:
            raise SystemExit(f"Could not download {name}. Check your network and disk space, then rerun ./setup.sh.") from None
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != digest:
            raise SystemExit(f"Invalid {name}. Run the manual hf download command with --force-download, then rerun ./setup.sh.")
PY

./mac/build.sh
"./KESTIR Voice Local.app/Contents/MacOS/KESTIR Voice" --check
