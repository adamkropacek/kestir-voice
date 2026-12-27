"""Only generated audio and the synthetic bilingual QA fixture are used."""

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

from meetings import mac_speech as mac

_FIXTURE = Path(__file__).resolve().parents[1] / "static" / "sample.wav"
_FFMPEG = shutil.which("ffmpeg") or str(Path.home() / ".local/bin/ffmpeg")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.mlx = Mock()
        self.enterContext(patch.dict(sys.modules, {"mlx_whisper": self.mlx}))
        self.enterContext(patch.object(mac, "_snapshot", return_value="/models/local"))
        self.detect = self.enterContext(patch.object(mac._MLXModel, "detect_language"))
        self.spans = self.enterContext(patch.object(mac, "_speech_spans", return_value=[(1, 3, b"pcm")]))
        self.mlx.transcribe.return_value = {
            "segments": [
                dict(
                    start=0, end=2, text="Hello there.", compression_ratio=1.0, avg_logprob=-0.1,
                    words=[dict(start=0, end=1, word="Hello"), dict(start=1, end=2, word=" there.")],
                )
            ]
        }

    def test_fixed_language_and_word_times(self):
        people = [dict(start=1, end=2, speaker="Eva"), dict(start=2, end=3, speaker="Jan")]
        for language in ("cs", "en", "sk", "de"):
            with self.subTest(language=language):
                rows = mac.transcribe("fixture", language, people)
                self.assertEqual([(r["speaker"], r["start"]) for r in rows], [("Eva", 1), ("Jan", 2)])
                self.assertEqual([r["text"] for r in rows], ["Hello", "there."])
                options = self.mlx.transcribe.call_args.kwargs
                self.assertEqual(options["path_or_hf_repo"], "/models/local")
                self.assertEqual(options["language"], language)
                self.assertEqual(options["task"], "transcribe")
                self.assertTrue(options["word_timestamps"])
                self.assertNotIn("beam_size", options)
        self.detect.assert_not_called()
        with self.assertRaises(ValueError):
            mac.transcribe("fixture", "fr")

    def test_multi_detects_each_span_and_keeps_failed_spans_visible(self):
        self.spans.return_value = [(0, 2, b"a"), (10, 12, b"b"), (13, 15, b"c"), (20, 22, b"d")]
        self.detect.side_effect = [(code, 0.95, []) for code in ("sk", "en", "cs", "de")]
        ok = self.mlx.transcribe.return_value
        self.mlx.transcribe.side_effect = [ok, {"segments": []}, mac.speech.SpanTimeout(), ok]
        rows = mac.transcribe("fixture", "multi")
        self.assertEqual([row["lang"] for row in rows], ["sk", "und", "und", "de"])
        self.assertEqual([row["start"] for row in rows if row.get("gap")], [10, 13])
        self.assertEqual([row["end"] for row in rows], [2, 12, 15, 22])

    def test_auto_and_weak_detection(self):
        self.detect.return_value = ("sk", 0.9, [])
        self.assertEqual(mac.transcribe("fixture")[0]["lang"], "cs")
        self.detect.return_value = ("fr", 0.8, [("en", 0.1)])
        self.assertEqual(mac.transcribe("fixture")[0]["lang"], "und")
        self.assertEqual(self.mlx.transcribe.call_args.kwargs["language"], "en")


class InputTests(unittest.TestCase):
    def test_only_the_installed_revision_is_used(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(mac, "_SNAPSHOTS", Path(folder)):
            for name in ("000-unrelated", mac._REVISION):
                path = Path(folder) / name
                path.mkdir()
                (path / "config.json").touch()
                (path / "weights.safetensors").touch()
            self.assertEqual(mac._snapshot(), str((Path(folder) / mac._REVISION).resolve()))

    def test_missing_model_stops_before_mlx(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(mac, "_SNAPSHOTS", Path(folder)):
            with self.assertRaises(FileNotFoundError):
                mac._MLXModel()

    @unittest.skipUnless(find_spec("numpy"), "NumPy audio frames")
    def test_url_never_reaches_ffmpeg(self):
        with patch.object(mac.subprocess, "Popen") as process:
            with self.assertRaises(OSError):
                list(mac._frames("https://example.invalid/audio.wav"))
            process.assert_not_called()

    @unittest.skipUnless(find_spec("numpy"), "NumPy audio frames")
    def test_pause_clock_silence_and_long_turns(self):
        import numpy as np

        sound = np.full(mac._FRAME, 0.1, dtype="float32")
        quiet = np.zeros_like(sound)
        with patch.object(mac, "_frames", return_value=[quiet] * 100), patch.object(mac, "_snapshot") as load:
            self.assertEqual(mac.transcribe("fixture"), [])
            load.assert_not_called()
        frames = [quiet] * 50 + [sound] * 50 + [quiet] * 50 + [sound] * 50
        with patch.object(mac, "_frames", return_value=frames):
            self.assertEqual([(a, b) for a, b, _ in mac._speech_spans("fixture")], [(0.8, 2.2), (2.8, 4)])
        with patch.object(mac, "_frames", return_value=[sound] * 2650):
            spans = [(a, b) for a, b, _ in mac._speech_spans("fixture")]
            self.assertEqual(spans, [(0, 25), (25, 50), (50, 53)])


@unittest.skipUnless(find_spec("numpy") and Path(_FFMPEG).is_file() and sys.platform == "darwin",
                     "Mac with FFmpeg and NumPy")
class MacDecoderTests(unittest.TestCase):
    def test_seekable_anonymous_mp4_and_rejected_playlists(self):
        with tempfile.TemporaryFile() as fp:
            subprocess.run(
                [_FFMPEG, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1.2",
                 "-c:a", "aac", "-f", "mp4", "-fd", "1", "fd:"],
                stdout=fp, check=True,
            )
            path = f"/dev/fd/{fp.fileno()}"
            spans = list(mac._speech_spans(path))
            self.assertEqual(len(spans), 1)
            self.assertAlmostEqual(spans[0][1], 1.2, delta=0.1)
            for playlist in (
                "ffconcat version 1.0\nfile {0}\n",
                "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:1,\n{0}\n",
            ):
                with tempfile.TemporaryFile() as index:
                    index.write(playlist.format(path).encode())
                    index.flush()
                    with self.assertRaises(ValueError):
                        list(mac._frames(f"/dev/fd/{index.fileno()}"))

    @unittest.skipUnless(
        platform.machine() == "arm64" and find_spec("mlx_whisper") and find_spec("cryptography")
        and _FIXTURE.is_file() and any(mac._SNAPSHOTS.glob("*/weights.safetensors")),
        "Apple Silicon with local model and synthetic meetings fixture",
    )
    def test_mixed_recording_through_worker(self):
        from meetings import archive, worker

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, MEET_TMP=folder, HF_HUB_OFFLINE="1", MEET_VOICES=""),
            patch.object(archive, "FLOOR", 0),
        ):
            store = archive.Store(folder, os.urandom(32))
            with _FIXTURE.open("rb") as src:
                ref = store.ingest(src, _FIXTURE.name)
            self.assertTrue(worker.run_one(store, recognize=mac.transcribe))
            with store.db() as db:
                meeting = store.item(db, ref)
            self.assertEqual(meeting["status"], "ready")
            rows = meeting["segments"]
            self.assertTrue(all(b["start"] >= a["end"] for a, b in zip(rows, rows[1:])))
            self.assertIn("pátek", " ".join(r["text"] for r in rows if r["lang"] == "cs").lower())
            english = [r for r in rows if r["lang"] == "en"]
            self.assertGreater(english[0]["start"], 10)
            self.assertIn("contract on monday", " ".join(r["text"] for r in english).lower())
            self.assertFalse(worker.run_one(store, recognize=mac.transcribe))
