"""Plan, stamp and publish the two tested desktop archives from the same commit."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time
import zipfile

REPO = "adamkropacek/kestir-voice"
PLIST = Path("mac/Info.plist")
MAC = "KESTIR-Voice-mac-arm64-setup.zip"
WIN = "KESTIR-Voice-windows-x64.zip"
ROOT = "KESTIR Voice/"
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def numbers(value):
    require(VERSION.fullmatch(value), "Expected a three-part version")
    return tuple(map(int, value.split(".")))


def next_version(source, latest):
    previous = numbers(latest)
    if numbers(source) > previous:
        return source
    major, minor, patch = previous
    return f"{major}.{minor}.{patch+1}"


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def api(path):
    return json.loads(run("gh", "api", f"repos/{REPO}/{path}"))


def latest():
    tag = api("releases/latest")["tag_name"]
    require(tag.startswith("v"), "Unexpected release tag")
    numbers(tag[1:])
    return tag


def head():
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main"
            and re.fullmatch("[a-f0-9]{40}", sha) and run("git", "rev-parse", "HEAD") == sha,
            "Expected the public main checkout")
    return sha


def plan():
    sha = head()
    tag = latest()
    subprocess.run(["git", "merge-base", "--is-ancestor", tag, sha], check=True)
    # Compare against the last published code, so a failed run is retried on the next push.
    result = subprocess.run([
        "git", "diff", "--quiet", tag, sha, "--", "meetings", "companion", "mac",
        "extension", "windows", "setup.sh", "requirements.txt", "LICENSE", "THIRD_PARTY_NOTICES.txt",
        ":(exclude)meetings/tests/**", ":(exclude)companion/test_*.py", ":(exclude)windows/test_*.py",
        ":(exclude)windows/verify_release.ps1",
    ])
    require(result.returncode in (0, 1), "Could not compare release sources")
    if result.returncode == 0:
        print("No unpublished application changes")
        return
    info = plistlib.loads(PLIST.read_bytes())
    version = next_version(info["CFBundleShortVersionString"], tag[1:])
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print("version=" + version, file=output)
        print("previous=" + tag, file=output)
    print(f"Preparing v{version} after {tag}")


def stamp(version):
    info = plistlib.loads(PLIST.read_bytes())
    source = info["CFBundleShortVersionString"]
    require(numbers(version) >= numbers(source) and max(numbers(version)) < 65535, "Invalid build version")
    if version != source:
        info["CFBundleShortVersionString"] = version
        info["CFBundleVersion"] = str(int(info["CFBundleVersion"]) + max(1, numbers(version)[2] - numbers(source)[2]))
        PLIST.write_bytes(plistlib.dumps(info, sort_keys=False))
    for filename, pattern, replacement in (
        ("windows/Voice.cs", r'AssemblyVersion\("[0-9.]+"\)', f'AssemblyVersion("{version}.0")'),
        ("windows/START.txt", r"KESTIR Voice Local [0-9.]+ pro Windows", f"KESTIR Voice Local {version} pro Windows"),
        ("extension/manifest.json", r'"version": "[0-9.]+"', f'"version": "{version}"'),
    ):
        path = Path(filename)
        text, count = re.subn(pattern, replacement, path.read_text(encoding="utf-8"))
        require(count == 1, "Version field missing or repeated in " + filename)
        path.write_text(text, encoding="utf-8", newline="\n")


def mac_setup():
    # The Mac launcher expects its adjacent virtual environment. Ship the tested
    # installer sources, never a build tied to a CI runner, a local model or a key.
    folder = Path("dist")
    folder.mkdir(exist_ok=True)
    names = run("git", "ls-files", "-z", "--", "mac", "meetings", "companion", "extension",
                "extension_tests", "docs/transcript.png", "setup.sh", "verify_chrome.sh", "verify_offline.sh",
                "requirements.txt", "requirements-dev.txt", "README.md", "LICENSE", "THIRD_PARTY_NOTICES.txt")
    with zipfile.ZipFile(folder / MAC, "x", zipfile.ZIP_DEFLATED) as archive:
        for name in names.rstrip("\0").split("\0"):
            path = Path(name)
            require(path.is_file() and not path.is_symlink(), "Invalid installer source")
            archive.write(path, ROOT + name)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(folder, version):
    numbers(version)
    files = [folder / MAC, folder / WIN]
    for path in files:
        require(path.is_file() and not path.is_symlink(), "Missing release archive")
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            require(len(names) == len(set(n.casefold() for n in names)), "Duplicate entry")
            for name in names:
                require(name.startswith(ROOT) and ".." not in name.split("/") and "\\" not in name
                        and not name.lower().endswith((".key", ".db", ".sqlite", ".sqlite3", ".env", ".enc", ".pem", ".webm", ".log"))
                        and ".venv" not in name.split("/") and (archive.getinfo(name).external_attr >> 28) != 10,
                        "Unsafe or private archive entry")
            require(archive.testzip() is None, "Damaged release archive")
            manifest = json.loads(archive.read(ROOT + "extension/manifest.json"))
            require(manifest["version"] == version, "Incorrect extension version")
            if path.name == MAC:
                info = plistlib.loads(archive.read(ROOT + "mac/Info.plist"))
                require(info["CFBundleShortVersionString"] == version, "Incorrect Mac version")
                for name in ("setup.sh", "mac/build.sh", "companion/voice-host.sh"):
                    require(archive.getinfo(ROOT + name).external_attr >> 16 & 0o100, "Missing executable permission")
                for name in ("meetings/local.py", "mac/main.swift", "requirements-dev.txt"):
                    archive.getinfo(ROOT + name)
            else:
                for name in ("KESTIR Voice.exe", "VoiceHost.exe", "python/python.exe", "tools/ffmpeg.exe",
                             "tools/ffprobe.exe"):
                    with archive.open(ROOT + name) as handle:
                        require(handle.read(2) == b"MZ", "Missing Windows executable")
                for name in ("app/meetings/local.py", "model/model.bin", "co.kestir.voice.local.json"):
                    require(archive.getinfo(ROOT + name).file_size > 0, "Empty Windows component")
                require(archive.read(ROOT + "START.txt").startswith(f"KESTIR Voice Local {version} ".encode()),
                        "Incorrect Windows version")
    sums = folder / "SHA256SUMS.txt"
    with sums.open("x", encoding="ascii") as output:
        for path in files:
            print(f"{checksum(path)}  {path.name}", file=output)
    return files + [sums]


def verify_assets(release, files):
    expected = {p.name: "sha256:" + checksum(p) for p in files}
    actual = {a["name"]: a["digest"] for a in release["assets"] if a["state"] == "uploaded"}
    require(len(release["assets"]) == len(files) and actual == expected, "Uploaded files differ from tested files")


def publish(version, previous):
    sha = head()
    files = prepare(Path("dist"), version)
    require(api("commits/main")["sha"] == sha, "A newer main commit exists")
    require(previous == latest() and numbers(version) > numbers(previous[1:]), "Release changed during build")
    tag = "v" + version
    base = f"https://github.com/{REPO}"
    notes = f"""Choose the download for your computer. Both editions require Google Chrome.

- **Windows x64** - extract the whole Windows ZIP and open KESTIR Voice.exe. The unsigned app includes Python, media tools and a local Whisper model. The Microsoft Visual C++ x64 runtime is required.
- **Mac with Apple silicon** - the Mac ZIP contains the setup scripts. Follow the [Mac instructions]({base}/blob/{tag}/README.md#build-on-a-mac) and run `./setup.sh` in the extracted folder. The first run downloads dependencies and the transcription model.

The optional extension is loaded manually. Guest admission has been tested in a simulated room. Keep your previous version and back up your archive before switching.

[Setup and storage]({base}/blob/{tag}/README.md) · [Changes since {previous}]({base}/compare/{previous}...{tag})
"""
    # Never replace an existing public tag or overwrite existing assets on retry.
    require(not run("git", "tag", "--list", tag), "Tag already exists")
    drafts = api("releases?per_page=100")
    draft = next((r for r in drafts if r["tag_name"] == tag), None)
    if draft is None:
        # The list can lag behind creation. Use the ID in the POST response.
        draft = json.loads(run("gh", "api", "--method", "POST", f"repos/{REPO}/releases",
                               "-f", "tag_name=" + tag, "-f", "target_commitish=" + sha,
                               "-f", "name=KESTIR Voice " + version, "-f", "body=" + notes,
                               "-F", "draft=true"))
    require(draft["draft"] and draft["target_commitish"] == sha and draft["tag_name"] == tag,
            "Release belongs to another commit")
    endpoint = "releases/" + str(draft["id"])
    current = {a["name"]: a["digest"] for a in draft["assets"]}
    for path in files:
        if path.name in current:
            require(current[path.name] == "sha256:" + checksum(path), "Review existing draft before retrying")
        else:
            for attempt in range(4):
                try:
                    run("gh", "release", "upload", tag, str(path), "--repo", REPO)
                    break
                except subprocess.CalledProcessError:
                    # A lost response can mean a successful upload. Never overwrite.
                    time.sleep(2**attempt)
                    saved = api(endpoint)
                    require(saved["draft"] and saved["target_commitish"] == sha, "Draft changed")
                    if any(a["name"] == path.name and a["digest"] == "sha256:" + checksum(path)
                           for a in saved["assets"]):
                        break
                    if attempt == 3:
                        raise
    for delay in (0, 1, 2, 4, 8, 16):
        time.sleep(delay)
        saved = api(endpoint)
        if len(saved["assets"]) >= len(files) and all(a.get("digest") for a in saved["assets"]):
            break
    verify_assets(saved, files)
    require(saved["draft"] and saved["target_commitish"] == sha and saved["tag_name"] == tag
            and latest() == previous and api("commits/main")["sha"] == sha, "Release changed before publication")
    run("gh", "api", "--method", "PATCH", f"repos/{REPO}/{endpoint}",
        "-F", "draft=false", "-f", "make_latest=true")
    for delay in (0, 1, 2, 4, 8, 16):
        time.sleep(delay)
        release = api("releases/latest")
        if release["tag_name"] == tag and release["id"] == draft["id"]:
            break
    require(release["tag_name"] == tag and release["id"] == draft["id"], "Latest did not advance")
    verify_assets(release, files)
    print(release["html_url"])


if __name__ == "__main__":
    {"plan": plan, "stamp": stamp, "mac-setup": mac_setup, "publish": publish}[sys.argv[1]](*sys.argv[2:])
