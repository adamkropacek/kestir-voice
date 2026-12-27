"""Generate the bilingual test call locally without recording a device."""
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

LINES = [
    (0, "Zuzana", "Dobrý den, dnes se domluvíme na ceně za nový web."),
    (3.8, "Zuzana", "Dohodli jsme se na částce dvacet tisíc korun."),
    (7.5, "Zuzana", "V pátek pošlu návrh smlouvy."),
    (10.5, "Samantha", "Welcome to our meeting."),
    (12.6, "Samantha", "We agreed on a price of five thousand dollars."),
    (15.8, "Samantha", "I will send the contract on Monday."),
    (18.4, "Samantha", "Thank you for your time."),
]
SAMPLE = Path(__file__).resolve().parents[1] / "meetings/static/sample.wav"
RATE = 16000


class VoiceUnavailable(Exception):
    """The optional demo needs voices that the real recorder doesn't use."""


def generate():
    voices = subprocess.check_output(["/usr/bin/say", "-v", "?"], text=True)
    names = {fields[0] for line in voices.splitlines()
             if len(fields := line.partition("#")[0].rsplit(None, 1)) == 2}
    missing = sorted({voice for _, voice, _ in LINES} - names)
    if missing:
        raise VoiceUnavailable(
            f"Missing sample voice(s) - {', '.join(missing)}. "
            "In System Settings, open Accessibility and search for System voice. "
            "Download the missing voices and rerun ./setup.sh."
        )
    pcm = bytearray()
    with tempfile.TemporaryDirectory() as work:
        for i, (start, voice, text) in enumerate(LINES):
            audio = Path(work) / f"{i}.aiff"
            try:
                subprocess.run(["/usr/bin/say", "-v", voice, "-r", "195", "-o", str(audio), text], check=True)
            except subprocess.CalledProcessError:
                raise VoiceUnavailable(
                    f"macOS could not use {voice}. Check System voice in Accessibility settings "
                    "and rerun ./setup.sh."
                ) from None
            data = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio),
                                           "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"])
            pcm.extend(bytes(max(0, int(start * RATE) * 2 - len(pcm))))
            pcm.extend(data)
    with tempfile.TemporaryDirectory(dir=SAMPLE.parent) as work:
        staged = Path(work) / "sample.wav"
        with wave.open(str(staged), "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            out.writeframes(pcm)
        SAMPLE.hardlink_to(staged)


if __name__ == "__main__":
    if not SAMPLE.exists():
        try:
            generate()
        except VoiceUnavailable as error:
            if "--optional" not in sys.argv:
                raise SystemExit(str(error)) from None
            print(f"Skipping optional sample. {error}", file=sys.stderr)
