"""Explicit local vocabulary collection; screenshots and keys are never saved."""
from __future__ import annotations

import csv
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from .lookup import LookupResult


def _validate_language(language: str) -> str:
    if language not in ("zh", "en"):
        raise ValueError("Unsupported language. Use 'zh' or 'en'.")
    return language


def _read_entries(path: Path, language: str) -> list[dict]:
    message = (
        "The vocabulary file is invalid. Back up and check vocabulary.json."
        if language == "en" else "生词本格式不正确；请先备份并检查 vocabulary.json。"
    )
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(message) from exc
    if not isinstance(entries, list) or not all(isinstance(x, dict) for x in entries):
        raise ValueError(message)
    for entry in entries:
        # Files created before English support contain Chinese explanations.
        if entry.get("language", "zh") not in ("zh", "en"):
            raise ValueError(message)
    return entries


def collect_result(path: Path, result: LookupResult) -> int:
    """Append or update words only when the user clicks the collection button."""
    language = _validate_language(result.language)
    entries = _read_entries(path, language) if path.exists() else []
    keys = {(x.get("surface"), x.get("reading"), x.get("language", "zh")): i
            for i, x in enumerate(entries)}
    count = 0
    for word in result.words:
        value = asdict(word)
        value["context"] = result.recognized_text
        value["saved_at"] = datetime.now(timezone.utc).isoformat()
        value["language"] = language
        key = (word.surface, word.reading, language)
        if key in keys:
            entries[keys[key]] = value
        else:
            keys[key] = len(entries)
            entries.append(value)
            count += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix="vocabulary-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(entries, stream, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return count


def export_vocabulary(source: Path, destination: Path, language: str = "zh") -> int:
    """Export all saved languages; ``language`` controls only CSV headings."""
    language = _validate_language(language)
    entries = _read_entries(source, language)
    fields = ["surface", "reading", "meaning_zh", "base_form", "example_ja",
              "example_reading", "example_zh", "context", "language"]
    headings = (
        ["Japanese", "Hiragana", "Meaning", "Dictionary form", "Japanese example",
         "Example reading", "Example translation", "Game dialogue", "Language"]
        if language == "en" else
        ["日语", "平假名", "释义", "原形", "日语例句", "例句读音", "例句翻译", "游戏原句", "释义语言"]
    )
    with destination.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(headings)
        for entry in entries:
            row = []
            for key in fields:
                value = str(entry.get(key, "zh" if key == "language" else ""))
                # Spreadsheet applications should treat dictionary text as data.
                if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r")):
                    value = "'" + value
                row.append(value)
            writer.writerow(row)
    return len(entries)
