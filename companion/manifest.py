"""Print the Chrome native host manifest, or register it on explicit request."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

from companion.native import ORIGIN

ROOT = Path(__file__).resolve().parents[1]


def manifest():
    key = json.loads((ROOT / "extension/manifest.json").read_bytes())["key"]
    digits = hashlib.sha256(base64.b64decode(key, validate=True)).hexdigest()[:32]
    ident = "".join(chr(97 + int(d, 16)) for d in digits)
    if ORIGIN != f"chrome-extension://{ident}/":
        raise ValueError("Unexpected extension ID")
    return dict(name="co.kestir.voice.local", type="stdio", description="KESTIR Voice",
                path=str(ROOT / "companion/voice-host.sh"), allowed_origins=[ORIGIN])


def install(folder):
    config = manifest()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / (config["name"] + ".json")
    try:
        with target.open("x", encoding="utf-8") as file:
            file.write(json.dumps(config, indent=2) + "\n")
    except FileExistsError:
        if target.is_symlink() or not target.is_file() or json.loads(target.read_bytes()) != config:
            raise SystemExit(f"Existing registration left untouched: {target}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Register for this macOS user")
    if parser.parse_args().install:
        print(install(Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"))
    else:
        print(json.dumps(manifest(), indent=2))
