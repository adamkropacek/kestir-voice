"""Offline language routing and source links with synthetic model output."""

import json
import unittest
from unittest.mock import Mock, patch

from meetings import archive, capture, speech
from meetings.tests.test_speech import segment


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock(supported_languages=["cs", "en", "sk", "de"])
        self.model.transcribe.return_value = ([segment("Test.")], None)
        self.enterContext(patch.object(speech, "_load_model", return_value=self.model))
        self.spans = self.enterContext(patch.object(speech, "_speech_spans", return_value=[(0, 2, b"x")]))

    def test_multi_detects_each_span_in_original_language(self):
        codes = ["cs", "en", "sk", "de", "sk"]
        self.spans.return_value = [(i * 3, i * 3 + 2, b"x") for i in range(len(codes))]
        self.model.detect_language.side_effect = [(code, 0.9, []) for code in codes]
        rows = speech.transcribe("fixture", "multi")
        self.assertEqual([r["lang"] for r in rows], codes)
        self.assertEqual([r["start"] for r in rows], [0, 3, 6, 9, 12])
        self.assertEqual([c.kwargs["language"] for c in self.model.transcribe.call_args_list], codes)

    def test_auto_still_prefers_czech_for_slovak(self):
        self.model.detect_language.return_value = ("sk", 0.9, [])
        self.assertEqual(speech.transcribe("fixture")[0]["lang"], "cs")
        self.assertEqual(self.model.transcribe.call_args.kwargs["language"], "cs")

    def test_multi_filters_foreign_language_and_retains_uncertainty(self):
        self.model.detect_language.return_value = ("nl", 0.58, [("nl", 0.58), ("de", 0.26), ("cs", 0.1)])
        self.assertEqual(speech.transcribe("fixture", "multi")[0]["lang"], "und")
        self.assertEqual(self.model.transcribe.call_args.kwargs["language"], "de")

    def test_forced_languages_and_incomplete_model(self):
        for code in ("sk", "de"):
            self.assertEqual(speech.transcribe("fixture", code)[0]["lang"], code)
            self.assertEqual(self.model.transcribe.call_args.kwargs["language"], code)
        self.model.detect_language.assert_not_called()
        self.model.supported_languages = ["en", "cs"]
        for code in ("sk", "de", "multi"):
            with self.assertRaises(ValueError):
                speech.transcribe("fixture", code)
        self.assertEqual(speech.transcribe("fixture", "cs")[0]["lang"], "cs")

    def test_import_preserves_locale_but_not_mode_as_segment_label(self):
        words = [
            {"start": i, "word": "Test", "lang": code}
            for i, code in enumerate(("sk-SK", "de-DE", "fr", ""))
        ]
        rows, *_ = archive.parse(json.dumps(words), "test.json", "multi")
        self.assertEqual([r["lang"] for r in rows], ["sk", "de", "und"])
        rows, *_ = archive.parse(json.dumps([words[-1]]), "test.json", "de")
        self.assertEqual(rows[0]["lang"], "de")

    def test_modes_reach_capture_backend(self):
        self.assertEqual(set(archive.LANGS), {"auto", "multi", "cs", "en", "sk", "de"})
        self.assertEqual(set(archive.LANGS), set(capture._NAMES))
        for mode in archive.LANGS:
            data = {"language": mode, "url": "https://meet.google.com/abc-defg-hij"}
            _, name = capture._settings(data, False)
            self.assertEqual(name, capture._NAMES[mode])
            self.assertTrue(name.startswith("KESTIR Voice"))
            self.assertRegex(name, "Záznam|Recording|Aufnahme")

    def test_decisions_tasks_and_tentative_statements(self):
        lines = [
            "Dohodli sme sa na termíne.",
            "Pošlem vám podklady zajtra.",
            "Wir haben beschlossen, den Termin zu verschieben.",
            "Ich schicke Ihnen morgen den Vertrag.",
            "Možno pošlem návrh zajtra.",
            "Wir haben noch nicht entschieden.",
            "Vielleicht schicke ich morgen den Vertrag.",
            "Ich schicke Ihnen keinen Vertrag.",
            "Schicken wir den Vertrag?",
        ]
        notes = speech.notes([{"text": text} for text in lines])
        self.assertEqual(notes["decisions"], [0, 2])
        self.assertEqual(notes["tasks"], [1, 3])
