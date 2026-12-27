"""Local Apple Silicon decoder for the meetings worker. No model downloads."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

from . import speech

_SNAPSHOTS = Path.home() / ".cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo/snapshots"
_REVISION = "a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb"
_FORMATS = "wav,mp3,flac,ogg,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm"
_RATE = speech._RATE
_FRAME = _RATE // 50  # 20 ms


def _snapshot():
    # Supply an existing directory. MLX treats missing paths as download requests.
    folder = _SNAPSHOTS / _REVISION
    if (folder / "config.json").is_file() and (folder / "weights.safetensors").is_file():
        return str(folder.resolve(strict=True))
    raise FileNotFoundError("Chybí místní model Whisper Large v3 Turbo pro MLX.")


def _frames(path):
    """Keep FFmpeg seekable even for a worker's unlinked /dev/fd/N file."""
    import numpy as np

    binary = shutil.which("ffmpeg") or str(Path.home() / ".local/bin/ffmpeg")
    # Open only the supplied file. The child receives it as descriptor zero.
    # fd supports seeking (e.g. moov at the end of an MP4). The whitelists
    # exclude playlists, external files and network protocols.
    command = [
        binary, "-nostdin", "-v", "error", "-xerror",
        "-protocol_whitelist", "fd", "-format_whitelist", _FORMATS,
        "-fd", "0", "-i", "fd:", "-map", "0:a:0", "-vn",
        "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(_RATE),
        "-c:a", "pcm_f32le", "-f", "f32le", "pipe:1",
    ]
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Přepis vyžaduje místní soubor.")
        source.seek(0)
        with subprocess.Popen(command, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                while data := proc.stdout.read(_RATE * 4):
                    audio = np.frombuffer(data, dtype="<f4")
                    if not np.isfinite(audio).all():
                        raise ValueError("Nahrávka obsahuje neplatné vzorky.")
                    for pos in range(0, len(audio), _FRAME):
                        yield audio[pos : pos + _FRAME]
                if proc.wait():
                    raise ValueError("Zvukovou stopu nelze přečíst.")
            finally:
                if proc.poll() is None:
                    proc.kill()


def _speech_spans(path):
    """Split at 700 ms of quiet, retaining 200 ms of context and the source clock."""
    import numpy as np

    # Frame counts at 50 Hz. Ignore impulses shorter than 180 ms.
    pad, pause, minimum, maximum = 10, 35, 9, 1250
    quiet_power = 0.002**2  # RMS around -54 dBFS
    frames = []
    elapsed = quiet = active = 0

    def span():
        trim = max(0, quiet - pad)
        samples = np.concatenate(frames[: len(frames) - trim])
        start = elapsed - sum(map(len, frames))
        return start / _RATE, (start + len(samples)) / _RATE, samples

    for frame in _frames(path):
        elapsed += len(frame)
        frames.append(frame)
        if np.dot(frame, frame) > len(frame) * quiet_power:
            active += 1
            quiet = 0
        elif not active:
            frames = frames[-pad:]
            continue
        else:
            quiet += 1
        if quiet >= pause or len(frames) >= maximum:
            if active >= minimum:
                yield span()
            frames = frames[-pad:] if quiet >= pause else []
            active = quiet = 0
    if not elapsed:
        raise ValueError("Nahrávka neobsahuje zvukové vzorky.")
    if active >= minimum:
        yield span()


class _MLXModel:
    """Adapter for the common language selector, timeouts and word alignment."""

    supported_languages = ("cs", "en", "sk", "de")

    def __init__(self):
        self.path = _snapshot()

    def detect_language(self, audio):
        import mlx.core as mx
        from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self.path, mx.float16)
        mel = log_mel_spectrogram(audio, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        _, scores = model.detect_language(pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16))
        best = max(scores, key=scores.get)
        return best, scores[best], scores.items()

    def transcribe(self, audio, *, max_new_tokens, beam_size, no_repeat_ngram_size, **options):
        import mlx_whisper

        # MLX uses sample_len and greedy decoding, without faster-whisper's
        # beam_size or no_repeat_ngram_size options.
        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.path,
            sample_len=max_new_tokens,
            **options,
        )
        segments = []
        for item in result["segments"]:
            words = [SimpleNamespace(**word) for word in item.get("words", ())]
            segments.append(SimpleNamespace(**{**item, "words": words}))
        return segments, None


def transcribe(path, language="auto", speakers=None) -> list[dict]:
    """Decode a local recording on Apple Silicon using only cached model files."""
    return speech._transcribe_spans(_speech_spans(path), language, speakers, _MLXModel)
