#!/bin/bash
# Bundle only the runtime sources. Never package user state, QA or credentials.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
root="$(dirname "$here")"
"$root/.venv/bin/python" -B "$here/sample.py" --optional
app="$root/KESTIR Voice Local.app"
contents="$app/Contents"
if [[ -L "$app" || ( -e "$app" && "$(/usr/bin/plutil -extract CFBundleIdentifier raw "$contents/Info.plist" 2>/dev/null || true)" != co.kestir.voice.local ) ]]; then
    echo "V cílové složce už je jiná aplikace." >&2
    exit 1
fi

/usr/bin/plutil -lint "$here/Info.plist"
/bin/mkdir -p "$contents/MacOS" "$contents/Resources"
/bin/cp "$here/Info.plist" "$contents/Info.plist"
/bin/cp "$root/LICENSE" "$root/THIRD_PARTY_NOTICES.txt" "$contents/Resources/"
pkg="$contents/Resources/meetings"
/bin/mkdir -p "$pkg/static/fonts" "$contents/Resources/companion"
/bin/cp "$root"/companion/{__init__,assistant_mac,decisions,manager}.py "$contents/Resources/companion/"
/bin/cp "$root"/meetings/static/fonts/*OFL.txt "$pkg/static/fonts/"
/bin/cp "$root"/meetings/{*.py,capture.js,bot.png} "$pkg/"
/bin/cp "$root"/meetings/static/{*.js,*.css,*.html,icon.png} "$pkg/static/"
if [[ -f "$root/meetings/static/sample.wav" ]]; then
    /bin/cp "$root/meetings/static/sample.wav" "$pkg/static/"
fi
/bin/cp "$root"/meetings/static/fonts/*.woff2 "$pkg/static/fonts/"
/usr/bin/swiftc -O -swift-version 5 -target arm64-apple-macosx13.0 -framework AppKit \
    "$here/main.swift" -o "$contents/MacOS/KESTIR Voice"
/usr/bin/sips -s format icns "$root/meetings/bot.png" --out "$contents/Resources/Voice.icns" >/dev/null
/usr/bin/codesign --force --sign - --timestamp=none "$app"
/usr/bin/codesign --verify --strict "$app"
printf '%s\n' "$app"
