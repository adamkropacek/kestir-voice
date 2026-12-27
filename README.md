# KESTIR Voice

Record a meeting, search the transcript and click a sentence to replay that moment. KESTIR Voice runs on an Apple Silicon Mac. Chrome displays the archive and MLX Whisper transcribes recordings locally.

![A synthetic Czech and English call with a player, decisions and action items linked to specific sentences](docs/transcript.png)

## What works in this edition

- Import audio, video or a timestamped tl;dv JSON transcript. Search across meetings and export notes and transcripts as text or JSON.
- Transcribe Czech and English in the same meeting. Choose the four-language mode to include Slovak and German, or select one language manually.
- Record video and audio from one Chrome tab, including visible participants and presentations. Select **Audio only** to omit video. Keep the meeting in that tab and Voice open until you save. Tab recording stops after three hours or near 900 MiB for video or 240 MiB for audio. Enable the microphone to include your own voice. The microphone can capture your voice even when you mute yourself in the meeting.
- Ask a visible guest to join Google Meet and record audio and video. **Guest admission is experimental.** It has been tested in a simulated room. The organizer must allow external guests and admit Voice. You can record the meeting tab manually if the guest cannot join.

The notes select sentences using language rules. Check names, amounts, dates and commitments against the recording. Turn numbers do not identify people.

This standalone edition works without [KESTIR Code](https://github.com/adamkropacek/kestir-code). Calendar scheduling, company portal sync and automatic joining are outside this repository.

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

Keep Voice open until saving finishes. During tab capture, Voice stores encrypted fragments on your Mac. If the tab closes unexpectedly, reopen the archive and select **Save to archive**. It may take up to two minutes for the old tab to expire. Recovered fragments are marked as partial. The last seconds may be missing. If the tab is still open after a failed save, use **Retry save** or **Download recording** before closing it.

If a Meet guest finishes recording but the archive cannot save the file, free disk space and retry from the archive. Until you save or discard it, the temporary WebM file remains **unencrypted** in the private application folder. Recovery never reconnects to a meeting.

## Optional Google Meet extension

With the app running, register the local helper from the checkout.

```sh
.venv/bin/python -B -m companion.manifest --install
```

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select the `extension` directory. Refresh any existing Meet tabs. The extension requests access to Google Meet and Chrome native messaging. It needs no remote debugging.

The prompt is in Czech. Only select **Připojit agenta** (invite the guest) once everyone agrees to recording and transcription. Choose **Tentokrát ne** to skip. Use **Ukončit a uložit** to finish and save, or **Zastavit bez uložení** to stop and discard. Closing your Meet tab alone does not stop the guest.

To disconnect, remove **KESTIR Voice Local** in Chrome and move the registration file printed by the install command out of the NativeMessagingHosts directory. If you move the checkout, register it again after moving the old file. The installer will not overwrite a different registration.

## Privacy and storage

Meeting titles, transcripts and recordings are encrypted in `~/Library/Application Support/KESTIR Voice Local/`. The decryption key is stored beside the database. Protect the entire directory and its backups. Someone with access to your macOS account may be able to read the archive. Temporary media and exported transcripts can be unencrypted.

A Meet guest connects to Google. Transcription runs offline after the model download. Keep real recordings, exported transcripts, meeting links, local configuration and keys out of Git commits and issue reports.

## License

Copyright 2026 Adam Kropáček. The original software is licensed under the [GNU Affero General Public License, version 3 only](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.txt) for fonts and icons.
