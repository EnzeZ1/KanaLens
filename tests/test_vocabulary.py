"""Language-aware collection and CSV export checks; no GUI or network needed."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from kana_lens.lookup import LookupResult, WordEntry
from kana_lens.vocabulary import collect_result, export_vocabulary


def sample(language="zh", meaning=None):
    if meaning is None:
        meaning = "掉以轻心" if language == "zh" else "Carelessness; letting your guard down"
    word = WordEntry("油断", "ゆだん", meaning, "油断する", "油断しないで。",
                     "ゆだんしないで。", "别大意。" if language == "zh" else "Don't let your guard down.")
    return LookupResult("油断するな。", "ゆだんするな。", "别大意。" if language == "zh" else "Don't let your guard down.",
                        (word,), language=language)


class VocabularyTests(unittest.TestCase):
    def test_both_languages_are_preserved_and_updated_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vocabulary.json"
            self.assertEqual(collect_result(path, sample("zh")), 1)
            self.assertEqual(collect_result(path, sample("en")), 1)
            self.assertEqual(collect_result(path, sample("en", "Carelessness")), 0)
            entries = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(entries), 2)
            self.assertEqual({item["language"]: item["meaning_zh"] for item in entries},
                             {"zh": "掉以轻心", "en": "Carelessness"})

    def test_legacy_record_is_chinese_and_not_overwritten_by_english(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vocabulary.json"
            path.write_text(json.dumps([{"surface": "油断", "reading": "ゆだん", "meaning_zh": "旧中文解释"}]), encoding="utf-8")
            self.assertEqual(collect_result(path, sample("en")), 1)
            entries = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(entries[0]["meaning_zh"], "旧中文解释")
            self.assertEqual(collect_result(path, sample("zh")), 0)
            entries = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["language"], "zh")

    def test_export_localizes_headers_but_exports_every_language(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, destination = root / "vocabulary.json", root / "words.csv"
            collect_result(source, sample("zh"))
            collect_result(source, sample("en"))
            for ui_language, heading in (("zh", "释义语言"), ("en", "Language")):
                with self.subTest(language=ui_language):
                    self.assertEqual(export_vocabulary(source, destination, language=ui_language), 2)
                    with destination.open(encoding="utf-8-sig", newline="") as stream:
                        rows = list(csv.reader(stream))
                    self.assertEqual(rows[0][-1], heading)
                    self.assertEqual([row[-1] for row in rows[1:]], ["zh", "en"])
                    self.assertEqual(rows[1][2], "掉以轻心")
                    self.assertIn("Carelessness", rows[2][2])
                    self.assertEqual(rows[1][1], "ゆだん")

    def test_export_marks_legacy_language_and_escapes_spreadsheet_formulas(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, destination = root / "vocabulary.json", root / "words.csv"
            source.write_text(json.dumps([{"surface": "油断", "reading": "ゆだん", "meaning_zh": "=1+1"}]), encoding="utf-8")
            export_vocabulary(source, destination, language="en")
            with destination.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[1][-1], "zh")
            self.assertEqual(rows[1][2], "'=1+1")

    def test_invalid_records_report_selected_language_without_replacing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, destination = root / "vocabulary.json", root / "words.csv"
            original = '{"bad": true}'
            source.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "vocabulary file is invalid"):
                collect_result(source, sample("en"))
            with self.assertRaisesRegex(ValueError, "vocabulary file is invalid"):
                export_vocabulary(source, destination, language="en")
            self.assertEqual(source.read_text(encoding="utf-8"), original)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
