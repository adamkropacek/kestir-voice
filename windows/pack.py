"""Package a new, allowlisted build without a local cache, scripts or user data."""
import sys
import zipfile
from pathlib import Path

bundle, target = map(Path, sys.argv[1:])
with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED, compresslevel=3) as output:
    for path in sorted(bundle.rglob("*")):
        rel = path.relative_to(bundle)
        if path.is_symlink() or path.is_junction():
            raise SystemExit(f"Unexpected link: {rel}")
        if not path.is_file() or rel.parts[:2] in (("packages", "Scripts"), ("packages", "bin")):
            continue
        if path.name == ".lock" or "__pycache__" in rel.parts:
            continue
        if path.suffix.lower() in {".db", ".key", ".sqlite", ".sqlite3", ".enc", ".pem", ".env", ".webm", ".log"}:
            raise SystemExit(f"Unexpected file: {rel}")
        output.write(path, (bundle.name / rel).as_posix())
