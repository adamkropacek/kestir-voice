# KESTIR Voice

Record a meeting, search the transcript and click a sentence to replay that moment. KESTIR Voice runs on Windows x64 and Apple Silicon Macs. Chrome displays the local archive. Transcription runs on your computer using faster-whisper on Windows or MLX Whisper on macOS.

![A synthetic Czech and English call with a player, decisions and action items linked to specific sentences](docs/transcript.png)

## What works in this edition

- Import audio, video or a timestamped tl;dv JSON transcript. Search across meetings and export notes and transcripts as text or JSON.
- Transcribe Czech and English in the same meeting. Choose the four-language mode to include Slovak and German, or select one language manually.
- Record video and audio from one Chrome tab, including visible participants and presentations. Select **Audio only** to omit video. Keep the meeting in that tab and Voice open until you save. Tab recording stops after three hours or near 900 MiB for video or 240 MiB for audio. Enable the microphone to include your own voice. The microphone can capture your voice even when you mute yourself in the meeting.
- Ask a visible guest to join Google Meet and record audio and video. **Guest admission is experimental.** It has been tested in a simulated room. The organizer must allow external guests and admit Voice. You can record the meeting tab manually if the guest cannot join.

The notes select sentences using language rules. Check names, amounts, dates and commitments against the recording. Turn numbers do not identify people.

This standalone edition works without [KESTIR Code](https://github.com/adamkropacek/kestir-code). Calendar scheduling, company portal sync and automatic joining are outside this repository.

## Downloads and updates

See [GitHub Releases](https://github.com/adamkropacek/kestir-voice/releases) for available versions. Choose the Windows x64 ZIP or the Mac setup ZIP, then check its SHA-256 against the matching entry in `SHA256SUMS.txt`. On macOS, extract the setup ZIP and run `./setup.sh` inside the extracted folder. Skip the clone step below.

To upgrade, finish and save recordings, quit Voice and back up the entire [archive directory](#privacy-and-storage). Keep the previous application folder. Extract the new version into a separate folder. If you use the Chrome extension, disconnect the old helper and load the new extension and helper from the same version. Installed copies do not replace themselves.

## Windows x64

1. Extract the entire `KESTIR-Voice-windows-x64.zip` into a private folder and open **KESTIR Voice.exe**. The app is unsigned. It needs Google Chrome and the Microsoft Visual C++ x64 runtime. Tested on Windows 10 x64.
2. In Chrome, select **EN** if needed. Choose **Record a Chrome tab**, confirm everyone's consent, select the meeting tab and enable tab audio. Add your microphone to include your own voice. Keep the Voice tab open while saving.
3. Double-click the Voice icon in the notification area to reopen the archive. Right-click for extension setup, disconnection or **Ukončit** (quit). The app stays running after you close the archive tab.

The ZIP includes Python, media tools and the multilingual Whisper small model. No separate Python or model setup is needed. The model uses CPU int8 inference. On slower processors, a transcript can take longer than the recording. Verify the transcript against the audio.

**Optional Google Meet controls.** Right-click the tray icon and choose **Připojit rozšíření pro Chrome**. This registers the local host for the current Windows user. In `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select the `extension` folder next to the EXE. Refresh existing Meet tabs. Before moving or removing the app, select **Odpojit rozšíření** and remove the extension in Chrome. This leaves your local archive intact.

### Build and verify on Windows

Use x64 Windows PowerShell, the .NET Framework 4.x C# compiler, uv with CPython 3.12, tar, curl and Chrome. From the repository root run `.\windows\build.ps1`. The script checks the hashes of embedded Python, FFmpeg and the model files, builds both executables, tests the app and native host, and prints the ZIP path and SHA-256. It includes the optional synthetic demo only if the expected bilingual WAV is present. Recording and transcription work without the demo.

After extraction, set `$bundle` to the full path of the extracted **KESTIR Voice** folder. The first check needs no browser window, profile changes or meeting. The two optional browser tests require the bundled synthetic sample and run in isolated, signed-out Chrome with test data.

```powershell
$p = Start-Process "$bundle\KESTIR Voice.exe" -ArgumentList '--self-test' -Wait -PassThru
if ($p.ExitCode) { throw "Voice self-test failed ($($p.ExitCode))" }
& "$bundle\python\python.exe" -I -B -X utf8 .\windows\test_recording.py .\.build\recording-test
& "$bundle\python\python.exe" -I -B -X utf8 .\windows\test_restart.py
```

## Build on a Mac

Tested on Apple Silicon with macOS 26 and Python 3.12. Install Google Chrome, Xcode Command Line Tools (`xcode-select --install`), [uv](https://docs.astral.sh/uv/) and FFmpeg with ffprobe and the `fd` input and output protocol. Node.js 22 or later is only needed for the test suite.

```sh
git clone https://github.com/adamkropacek/kestir-voice.git
cd kestir-voice
./setup.sh
```

Setup creates a Python 3.12 environment, generates the sample, installs dependencies and downloads the pinned Whisper model (about 1.6 GB). It verifies the two model files before building and signing the app locally. You can rerun it without downloading a verified model again. The final check prints `KESTIR Voice OK` without opening Chrome.

The sample is optional. If a voice is missing you can still import and record meetings. For the demo, search for **System voice** in macOS Accessibility settings and download **Zuzana** (Czech) and **Samantha** (US English). Check their names with `say -v '?'` and rerun `./setup.sh`.

<details>
<summary>Manual build from the checkout</summary>

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/hf download mlx-community/whisper-large-v3-turbo config.json weights.safetensors \
  --revision a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb \
  --cache-dir "$HOME/.cache/huggingface/hub"
./mac/build.sh
"./KESTIR Voice Local.app/Contents/MacOS/KESTIR Voice" --check
```

</details>

Keep the app in the checkout next to `.venv`. The app opens Chrome on a temporary loopback address. Reopen it from the waveform icon in the Mac menu bar.

1. Open **KESTIR Voice Local.app**. Switch to **EN** if needed.
2. Select **Transcribe sample** or **Přepsat ukázku** in the empty archive.
3. Go back to the archive, search for **Monday** and click the matching timestamp. You should hear the English sentence about sending a contract.

Run `./verify_offline.sh` to test the archive, transcription, app connection and extension without starting Chrome or accessing the microphone or screen. The real transcription test needs the model and both sample voices. The test output lists any skipped checks.

After building the app, run `./verify_chrome.sh` from a terminal to exercise guest admission, refusal, silence, interrupted recordings and tab recovery in isolated Chrome windows. These tests use a local meeting simulator, fake devices and a temporary archive. They do not join a Google account or an external call.

## Recover a recording

Keep Voice open until saving finishes. During tab capture, Voice stores encrypted fragments on your computer. If the tab closes unexpectedly, reopen the archive and select **Save to archive**. It may take up to two minutes for the old tab to expire. Recovered fragments are marked as partial. The last seconds may be missing. If the tab is still open after a failed save, use **Retry save** or **Download recording** before closing it.

If a Meet guest finishes recording but the archive cannot save the file, free disk space and retry from the archive. Until you save or discard it, the temporary WebM file remains **unencrypted** in the private application folder. Recovery never reconnects to a meeting.

## Optional Google Meet extension

On Windows, use the tray menu described above. On macOS, with the app running, register the local helper from the checkout.

```sh
.venv/bin/python -B -m companion.manifest --install
```

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select the `extension` directory. Refresh any existing Meet tabs. The extension requests access to Google Meet and Chrome native messaging. It needs no remote debugging.

The prompt is in Czech. Only select **Připojit agenta** (invite the guest) once everyone agrees to recording and transcription. Choose **Tentokrát ne** to skip. Use **Ukončit a uložit** to finish and save, or **Zastavit bez uložení** to stop and discard. Closing your Meet tab alone does not stop the guest.

To disconnect on macOS, remove **KESTIR Voice Local** in Chrome and move the registration file printed by the install command out of the NativeMessagingHosts directory. If you move the checkout, register it again after moving the old file. The installer will not overwrite a different registration.

## Privacy and storage

Meeting titles, transcripts and recordings are encrypted in `%LOCALAPPDATA%\KESTIR Voice Local` on Windows and `~/Library/Application Support/KESTIR Voice Local/` on macOS. The decryption key is stored beside the database. Protect the entire directory and its backups. Someone with access to your computer account may be able to read the archive. Temporary media and exported transcripts can be unencrypted.

A Meet guest connects to Google. Transcription runs offline after the model download. Keep real recordings, exported transcripts, meeting links, local configuration and keys out of Git commits and issue reports.

## Release process

A push to `main` compares the application with the last published tag. Documentation, tests and release tooling alone do not trigger a new version. Set a higher version in `mac/Info.plist` for a planned release. Otherwise the workflow increases the last published patch number. It stamps both builds and the extension without pushing version commits.

The Mac and Windows jobs build from the same commit, extract their archives and test them. Only the publishing job can write to GitHub. It verifies both ZIPs and the draft assets against SHA-256 before making the release public. An outdated build cannot replace a newer release.

To retry after a failed build, run **Release desktop** on `main`. Review conflicting tags or drafts first. A retry reuses only identical files from the same commit. To roll back, pause the workflow and mark the previous verified release as latest. Publish the fix under a higher version.

## License

Copyright 2026 Adam Kropáček. The original software is licensed under the [GNU Affero General Public License, version 3 only](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.txt) for fonts and icons.
