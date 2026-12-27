"""Synthetic speech fixtures only. No model or network access required."""

import io
import os
import sys
import unittest
import wave
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import Mock, patch

from meetings import speech


def segment(text, start=0, end=2, words=(), score=-0.2):
    return SimpleNamespace(
        text=text,
        start=start,
        end=end,
        compression_ratio=1.1,
        avg_logprob=score,
        words=[SimpleNamespace(start=a, end=b, word=t) for a, b, t in words],
    )


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock(supported_languages=["cs", "en"])
        self.model.detect_language.return_value = ("cs", 0.99, [])
        self.model.transcribe.return_value = ([segment("Ahoj.")], None)
        self.load = self.enterContext(patch.object(speech, "_load_model", return_value=self.model))
        self.spans = self.enterContext(patch.object(speech, "_speech_spans", return_value=[(0, 2, b"a")]))
        self.enterContext(patch.dict(os.environ, {"MEET_MODEL": ""}))

    def test_auto_switches_per_utterance_and_keeps_source_times(self):
        self.spans.return_value = [(1, 3, b"cs"), (92, 94, b"en")]
        self.model.detect_language.side_effect = [("cs", 0.99, []), ("en", 0.92, [])]
        self.model.transcribe.side_effect = [([segment("Ahoj.")], None), ([segment("Hello!")], None)]
        result = speech.transcribe("example", speakers=[dict(start=92, end=96, speaker="Eva")])
        self.assertEqual(
            result,
            [
                dict(start=1, end=3, text="Ahoj.", speaker="Mluvčí 1", lang="cs"),
                dict(start=92, end=94, text="Hello!", speaker="Eva", lang="en"),
            ],
        )
        self.load.assert_called_once_with("small")
        self.assertEqual([c.kwargs["language"] for c in self.model.transcribe.call_args_list], ["cs", "en"])
        self.assertTrue(self.model.transcribe.call_args.kwargs["word_timestamps"])

    def test_fixed_language_and_uncertainty(self):
        with patch.dict(os.environ, {"MEET_MODEL": "/opt/models/local"}):
            self.assertEqual(speech.transcribe("demo", "en")[0]["lang"], "en")
            self.load.assert_called_once_with("/opt/models/local")
        self.model.detect_language.assert_not_called()
        self.model.detect_language.return_value = ("de", 0.44, [("de", 0.44), ("cs", 0.25)])
        self.assertEqual(speech.transcribe("demo")[0]["lang"], "und")
        self.assertEqual(self.model.transcribe.call_args.kwargs["language"], "cs")
        self.model.detect_language.return_value = ("pl", 0.6, [("pl", 0.6), ("cs", 0.1), ("en", 0.05)])
        self.assertEqual(speech.transcribe("demo")[0]["lang"], "und")
        self.assertEqual(self.model.transcribe.call_args.kwargs["language"], "cs")
        with self.assertRaises(ValueError):
            speech.transcribe("demo", "fr")
        self.model.supported_languages = ["en"]
        with self.assertRaises(ValueError):
            speech.transcribe("demo", "cs")

    def test_word_boundaries_split_turns_without_guessing_during_overlap(self):
        self.model.transcribe.return_value = (
            [
                segment(
                    "Tak ano. Fajn!",
                    words=[
                        (0, 0.5, "Tak"),
                        (0.5, 1, " ano."),
                        (1, 2, " Fajn!"),
                    ],
                )
            ],
            None,
        )
        speakers = [
            dict(start=0.8, end=2, speaker="Jan"),
            dict(start=0, end=1, speaker="Eva"),
            dict(start=0.1, end=0.5, speaker="Eva"),
            dict(start=1, end=float("nan"), speaker="Ann"),
            {},
            None,
        ]
        rows = speech.transcribe("demo", speakers=speakers)
        self.assertEqual([r["speaker"] for r in rows], ["Eva", "Mluvčí 1", "Jan"])
        self.assertEqual([r["text"] for r in rows], ["Tak", "ano.", "Fajn!"])
        self.assertEqual([r["end"] for r in rows], [0.5, 1, 2])

    def test_same_speaker_new_sentence_is_seekable(self):
        self.spans.return_value = [(2, 7, b"en")]
        self.model.transcribe.return_value = (
            [segment("We agreed. I will send it.", 0, 5, [(0, 2, "We agreed."), (2, 5, " I will send it.")])],
            None,
        )
        rows = speech.transcribe("demo", "en")
        self.assertEqual([(r["start"], r["text"]) for r in rows], [(2, "We agreed."), (4, "I will send it.")])

    def test_timeout_keeps_next_turn(self):
        self.spans.return_value = [(0, 2, b"cs"), (2.1, 2.4, b"x"), (3, 6, b"en")]
        self.model.transcribe.side_effect = [speech.SpanTimeout(), ([segment("Hello.")], None)]
        rows = speech.transcribe("fixture")
        self.assertTrue(rows[0]["gap"] and rows[1]["gap"])
        self.assertEqual(rows[2]["text"], "Hello.")
        self.assertEqual(self.model.transcribe.call_count, 2)

    def test_alarm_releases_stuck_generator(self):
        import time

        if not hasattr(speech.signal, "setitimer"):
            self.skipTest("POSIX only")

        def stuck():
            time.sleep(0.35)
            yield segment("never")

        self.model.transcribe.return_value = (stuck(), None)
        with self.assertRaises(speech.SpanTimeout):
            speech._bounded(self.model, b"foo", "cs", 0.02)
        self.assertEqual(speech.signal.getitimer(speech.signal.ITIMER_REAL)[0], 0)

    def test_partial_or_mixed_evidence_does_not_name_a_person(self):
        eva = dict(start=0, end=0.6, speaker="Eva")
        for events in [[eva], [eva, dict(start=0.6, end=2, speaker="Jan")]]:
            self.assertEqual(speech.transcribe("demo", speakers=events)[0]["speaker"], "Mluvčí 1")

    def test_gaps_only_inside_detected_speech_and_poor_decodes(self):
        self.spans.return_value = [(1, 8, b"a"), (100, 101, b"b"), (111, 113, b"c")]
        self.model.transcribe.side_effect = [
            ([segment("Ano. Ne.", 0, 7, [(0, 1, "Ano."), (5, 7, " Ne.")])], None),
            ([], None),
            ([segment("We agreed to buy it.", score=-2)], None),
        ]
        rows = speech.transcribe("demo")
        self.assertEqual(
            [(r["start"], r["end"]) for r in rows if r.get("gap")], [(2, 6), (100, 101), (111, 113)]
        )
        self.assertFalse(speech.notes(rows)["decisions"])

    def test_silence_never_loads_model_and_decode_failure_does_not_return_partial_results(self):
        self.spans.return_value = []
        self.assertEqual(speech.transcribe("demo"), [])
        self.load.assert_not_called()

        def broken():
            yield segment("Začátek.")
            raise OSError("failed")

        self.spans.return_value = [(0, 2, b"a")]
        self.model.transcribe.return_value = (broken(), None)
        with self.assertRaises(OSError):
            speech.transcribe("demo")


class DecoderTests(unittest.TestCase):
    def test_only_local_complete_models_and_int8_cpu(self):
        whisper, resolve = Mock(), Mock(return_value="/models/small")
        speech._load_model.cache_clear()
        self.addCleanup(speech._load_model.cache_clear)
        with (
            patch.dict(
                sys.modules,
                {
                    "faster_whisper": SimpleNamespace(WhisperModel=whisper),
                    "faster_whisper.utils": SimpleNamespace(download_model=resolve),
                },
            ),
            patch.object(speech.Path, "is_file", return_value=False) as exists,
        ):
            with self.assertRaisesRegex(RuntimeError, "tokenizer"):
                speech._load_model("small")
            whisper.assert_not_called()
            exists.return_value = True
            speech._load_model("small")
            resolve.assert_called_with("small", local_files_only=True)
            whisper.assert_called_once_with(
                str(speech.Path("/models/small")), device="cpu", compute_type="int8", local_files_only=True
            )

    def test_brief_packet_gap_keeps_the_utterance_and_source_clock(self):
        vad = Mock(side_effect=lambda audio, **kw: [{"start": 0, "end": len(audio)}])
        frames = [(0, [1] * 10), (12, [2] * 10)]
        deps = {
            "numpy": SimpleNamespace(concatenate=lambda parts: sum(parts, []), zeros=lambda n, **kw: [0] * n),
            "faster_whisper.vad": SimpleNamespace(get_speech_timestamps=vad),
        }
        with (
            patch.dict(sys.modules, deps),
            patch.object(speech, "_RATE", 10),
            patch.object(speech, "_frames", return_value=frames),
        ):
            spans = list(speech._speech_spans("demo"))
        self.assertEqual(spans, [(0, 2.2, [1] * 10 + [0] * 2 + [2] * 10)])

    def test_chunk_boundary_and_clock_jump(self):
        # Use 10 samples/second to test rolling windows without NumPy or model weights.
        vad = Mock(
            side_effect=[
                [{"start": 10, "end": 45}, {"start": 530, "end": 600}],
                [{"start": 0, "end": 95}],
                [{"start": 0, "end": 10}],
            ]
        )
        frames = [(0, list(range(600))), (600, list(range(600, 625))), (800, list(range(800, 810)))]
        deps = {
            "numpy": SimpleNamespace(concatenate=lambda parts: sum(parts, [])),
            "faster_whisper.vad": SimpleNamespace(get_speech_timestamps=vad),
        }
        with (
            patch.dict(sys.modules, deps),
            patch.object(speech, "_RATE", 10),
            patch.object(speech, "_frames", return_value=frames),
        ):
            spans = list(speech._speech_spans("demo"))
        self.assertEqual([(a, b) for a, b, _ in spans], [(1, 4.5), (53, 62.5), (80, 81)])
        self.assertEqual(spans[1][2], list(range(530, 625)))
        self.assertEqual(vad.call_args.kwargs["min_silence_duration_ms"], 700)

    @unittest.skipUnless(find_spec("av") and find_spec("numpy"), "Optional PyAV audio worker")
    def test_real_stereo_wav_resampling(self):
        sound = io.BytesIO()
        with wave.open(sound, "wb") as writer:
            writer.setnchannels(2)
            writer.setsampwidth(2)
            writer.setframerate(48_000)
            writer.writeframes(b"\x00" * 4 * 48_000)
        sound.seek(0)
        with patch.object(speech.Path, "open", return_value=sound):
            frames = list(speech._frames("synthetic.wav"))
        self.assertEqual(sum(len(frame) for _, frame in frames), 16_000)
        self.assertTrue(all(not frame.any() for _, frame in frames))


class NotesTests(unittest.TestCase):
    def test_agenda_is_not_a_promise(self):
        rows = [dict(text=t) for t in [
            "Dobrý den, dnes se domluvíme na ceně za nový web.",
            "Domluvíme se na termínu.",
            "Zítra domluvím schůzku s Janem.",
            "V pátek pošlu návrh smlouvy.",
        ]]
        self.assertEqual(speech.notes(rows)["tasks"], [2, 3])

    def test_source_links_in_both_languages(self):
        lines = [
            "Dobrý den, rád vás zase vidím.",
            "Tak jsme se dohodli na ceně 30 000 Kč.",
            "Podklady pošlu ve středu.",
            "We've agreed to use option B.",
            "I’ll send the quote.",
            "Rozhodli jsme se, že dodáme nabídku.",
            "We agreed to deliver the product.",
        ]
        rows = [dict(text=t) for t in lines]
        rows.insert(3, dict(text="I will send something.", gap=True))
        self.assertEqual(
            speech.notes(rows),
            {
                "summary": [1, 2, 4, 5, 6, 7],
                "decisions": [1, 4, 6, 7],
                "tasks": [2, 5, 6, 7],
            },
        )

    def test_questions_negation_and_tentative_ideas_are_not_commitments(self):
        rows = [
            dict(text=t)
            for t in [
                "Do we agree that I will send it?",
                "We haven't decided yet.",
                "We will not send it.",
                "Nejsem si jistý, zda mu to pošlu.",
                "Nedohodli jsme se na ceně.",
                "To je přede mnou.",
                "I don't think we agreed to this.",
                "Možná připravím nabídku.",
                "Schválili jsme to?",
                "What if I send the report.",
                "If we agreed on a price, I would send it.",
                "We haven't agreed to send it.",
                "Nebylo schváleno vydání smlouvy.",
            ]
        ]
        notes = speech.notes(rows)
        self.assertEqual(notes["decisions"], [])
        self.assertEqual(notes["tasks"], [])

    def test_full_meeting_not_just_opening_and_repeatable(self):
        rows = [dict(text=f"Předpokládané náklady na položku {i} činí šest korun.") for i in range(2500)]
        rows[0] = dict(text="We agreed on the budget.")
        rows[-1] = dict(text="Do pátku připravíme seznam.")
        links = speech.notes(rows)
        self.assertEqual(links, speech.notes(rows))
        self.assertEqual(links["decisions"], [0])
        self.assertEqual(links["tasks"], [2499])
        self.assertEqual(links["summary"][0], 0)
        self.assertEqual(links["summary"][-1], 2499)
        self.assertLessEqual(len(links["summary"]), 6)
        self.assertEqual(speech.notes([]), dict(summary=[], tasks=[], decisions=[]))
