"""Offline regression checks; no live API, native hotkeys, or real game frames."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from kana_lens.app import MainWindow, SettingsDialog, demo_result
from kana_lens.capture import SelectionOverlay, crop_image, image_to_png
from kana_lens.settings import AppSettings, ConfigStore
from kana_lens.vocabulary import collect_result, export_vocabulary


APP = QApplication.instance() or QApplication([])


class CaptureTests(unittest.TestCase):
    def test_english_overlay_and_empty_crop_error(self):
        image = QImage(800, 600, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        overlay = SelectionOverlay(image, QRect(0, 0, 800, 600), language="en")
        self.assertIn("drag over Japanese text", overlay.help_text)
        self.assertIn("right-click to cancel", overlay.help_text)
        with self.assertRaisesRegex(ValueError, "selection is empty"):
            crop_image(image, QSize(800, 600), QRect(), language="en")
        overlay.finished = True
        overlay.close()

    def test_physical_pixels_at_five_scaling_factors(self):
        for scale in (1, 1.25, 1.5, 1.75, 2):
            image = QImage(int(800 * scale), int(600 * scale), QImage.Format.Format_RGB32)
            image.fill(QColor("red"))
            image.setDevicePixelRatio(scale)
            image.setPixelColor(int(100 * scale), int(80 * scale), QColor("blue"))
            crop = crop_image(image, QSize(800, 600), QRect(100, 80, 40, 20))
            self.assertEqual(crop.size(), QSize(int(40 * scale), int(20 * scale)))
            self.assertEqual(crop.pixelColor(0, 0), QColor("blue"))
            self.assertEqual(crop.devicePixelRatio(), 1.0)

    def test_selection_is_symmetric_in_both_drag_directions(self):
        image = QImage(800, 600, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        overlay = SelectionOverlay(image, QRect(-800, 0, 800, 600))
        overlay.origin, overlay.pointer = QPoint(100, 150), QPoint(300, 250)
        forward = overlay._selection()
        overlay.origin, overlay.pointer = overlay.pointer, overlay.origin
        self.assertEqual(forward, overlay._selection())
        self.assertEqual(forward, QRect(100, 150, 201, 101))
        overlay.finished = True
        overlay.close()

    def test_hover_click_and_tiny_drag_send_nothing_then_drag_submits(self):
        image = QImage(800, 600, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        overlay = SelectionOverlay(image, QRect(-800, 0, 800, 600))
        crops, cancelled = [], []
        overlay.selected.connect(lambda crop, point: crops.append((crop, point)))
        overlay.cancelled.connect(lambda: cancelled.append(True))
        overlay.show()
        self.assertTrue(overlay._selection().isEmpty())
        QTest.mouseMove(overlay, QPoint(400, 300))
        self.assertTrue(overlay._selection().isEmpty())
        QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=QPoint(400, 300))
        self.assertEqual(crops, [])
        self.assertFalse(overlay.finished)
        self.assertTrue(overlay.isVisible())
        self.assertTrue(overlay._selection().isEmpty())
        QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(400, 300))
        self.assertTrue(overlay._selection().isEmpty())
        QTest.mouseMove(overlay, QPoint(403, 302))
        QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(403, 302))
        self.assertEqual(crops, [])
        self.assertTrue(overlay._selection().isEmpty())
        self.assertFalse(overlay.finished)
        QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(100, 150))
        QTest.mouseMove(overlay, QPoint(300, 250))
        self.assertEqual(overlay._selection(), QRect(100, 150, 201, 101))
        QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(300, 250))
        self.assertEqual(len(crops), 1)
        self.assertEqual(crops[0][0].size(), QSize(201, 101))
        self.assertEqual(crops[0][1], QPoint(-500, 250))
        self.assertEqual(cancelled, [])
        self.assertTrue(overlay.finished)
        self.assertTrue(image_to_png(crops[0][0]).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_escape_during_drag_sends_no_crop(self):
        image = QImage(800, 600, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        overlay = SelectionOverlay(image, QRect(0, 0, 800, 600))
        crops, cancelled = [], []
        overlay.selected.connect(lambda crop, point: crops.append(crop))
        overlay.cancelled.connect(lambda: cancelled.append(True))
        overlay.show()
        QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(100, 150))
        QTest.mouseMove(overlay, QPoint(300, 250))
        QTest.keyClick(overlay, Qt.Key.Key_Escape)
        QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(300, 250))
        self.assertEqual(crops, [])
        self.assertEqual(cancelled, [True])
        self.assertFalse(overlay.isVisible())


class DesktopFlowTests(unittest.TestCase):
    def test_language_persists_and_legacy_settings_stay_chinese(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(Path(directory))
            self.assertEqual(store.load().language, "zh")
            store.save(AppSettings(language="en", model="my-vision-model", remember_key=False))
            restored = ConfigStore(Path(directory)).load()
            self.assertEqual(restored.language, "en")
            self.assertEqual(restored.model, "my-vision-model")
            self.assertFalse(restored.remember_key)
            raw = json.loads((Path(directory) / "settings.json").read_text())
            raw.pop("language")
            (Path(directory) / "settings.json").write_text(json.dumps(raw))
            self.assertEqual(store.load().language, "zh")
            raw["language"] = "unsupported"
            (Path(directory) / "settings.json").write_text(json.dumps(raw))
            self.assertEqual(store.load().language, "zh")

    def test_english_settings_keep_key_and_validate_selected_language(self):
        settings = AppSettings(language="en", remember_key=False)
        dialog = SettingsDialog(settings, "existing-key")
        self.assertEqual(dialog.windowTitle(), "Kana Lens · Settings")
        self.assertEqual(dialog.language_input.currentData(), "en")
        self.assertEqual(dialog.values().language, "en")
        self.assertIn("Remember key", dialog.remember.text())
        dialog.language_input.setCurrentIndex(dialog.language_input.findData("zh"))
        self.assertEqual(dialog.key.text(), "existing-key")
        dialog.language_input.setCurrentIndex(dialog.language_input.findData("en"))
        with patch("kana_lens.app.validate_settings") as client:
            dialog._validate()
            self.assertEqual(client.call_args.kwargs["language"], "en")
            self.assertEqual(client.call_args.args[2], "existing-key")
        dialog.close()

    def test_fresh_install_can_save_english_without_key_but_cannot_query(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.dict(os.environ, {"OPENAI_API_KEY": ""}), \
                patch("urllib.request.OpenerDirector.open") as network:
            store = ConfigStore(Path(directory))
            window = MainWindow(store=store, start_services=False)
            self.assertEqual(window.api_key, "")
            dialog = SettingsDialog(window.settings, "", window)
            dialog.language_input.setCurrentIndex(dialog.language_input.findData("en"))
            with patch("kana_lens.app.QMessageBox.warning") as warning:
                dialog._validate()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
                warning.assert_not_called()
            with patch("kana_lens.app.SettingsDialog", return_value=dialog), \
                    patch.object(dialog, "exec", return_value=QDialog.DialogCode.Accepted):
                window.open_settings()
            self.assertEqual(store.load().language, "en")
            self.assertEqual(window.settings_button.text(), "Settings")
            self.assertEqual(window.api_key, "")
            window.show_demo()
            self.assertEqual(window.current_result.language, "en")
            self.assertIn("dangerous ahead", window.current_result.translation_zh)
            window.text_input.setText("油断するな")
            with patch.object(window, "open_settings") as open_settings, \
                    patch.object(window, "_lookup") as lookup:
                window.lookup_text()
                open_settings.assert_called_once()
                lookup.assert_not_called()
            self.assertIn("API key", window.status.text())
            self.assertFalse(window.busy)
            network.assert_not_called()
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_saving_language_updates_ui_without_moving_or_losing_work(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(Path(directory))
            store.save(AppSettings(base_url="http://127.0.0.1:11434/v1", model="vision-local"))
            window = MainWindow(store=store, start_services=False)
            window._bubble_enabled = True
            window.api_key = "existing-key"
            window.move(123, 87)
            window.resize(500, 600)
            window.show_panel()
            window._complete(demo_result(), "old-result", 0.2)
            window.text_input.setText("次の言葉")
            APP.processEvents()
            position, size = window.pos(), window.size()
            history = list(window.history)
            dialog = SettingsDialog(window.settings, window.api_key, window)
            dialog.language_input.setCurrentIndex(dialog.language_input.findData("en"))
            with patch("kana_lens.app.SettingsDialog", return_value=dialog), \
                    patch.object(dialog, "exec", return_value=QDialog.DialogCode.Accepted):
                window.open_settings()
            APP.processEvents()
            self.assertEqual(window.settings.language, "en")
            self.assertEqual(store.load().language, "en")
            self.assertEqual(window.api_key, "existing-key")
            self.assertEqual(window.pos(), position)
            self.assertEqual(window.size(), size)
            self.assertEqual(window.history, history)
            self.assertIn("old-result", window.cache)
            self.assertEqual(window.text_input.text(), "次の言葉")
            self.assertEqual(window.settings_button.text(), "Settings")
            self.assertIn("Capture text", window.capture_button.text())
            self.assertIn("show / hide", window.bubble.toolTip())
            self.assertTrue(any(action.text() == "Exit" for action in window.menu.actions()))
            self.assertIn("in Chinese", " ".join(w.text() for w in window.scroll.findChildren(QLabel)))
            window.show_demo()
            self.assertEqual(window.current_result.language, "en")
            self.assertIn("dangerous ahead", window.current_result.translation_zh)
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_lookup_language_passthrough_and_cache_separation(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(Path(directory))
            store.save(AppSettings(base_url="http://127.0.0.1:11434/v1", model="vision-local"))
            window = MainWindow(store=store, start_services=False)
            calls = []

            def lookup(client, text):
                calls.append((client.language, text))
                return demo_result(client.language)

            def wait_for_lookup():
                deadline = time.monotonic() + 3
                while window.busy and time.monotonic() < deadline:
                    APP.processEvents()
                    time.sleep(.01)
                self.assertFalse(window.busy)

            with patch("kana_lens.app.LookupClient.lookup_text", autospec=True, side_effect=lookup):
                window._lookup("油断するな", image=False)
                wait_for_lookup()
                window.settings.language = "en"
                window._lookup("油断するな", image=False)
                wait_for_lookup()
                self.assertEqual(calls, [("zh", "油断するな"), ("en", "油断するな")])
                self.assertEqual(window.current_result.language, "en")
                window._lookup("油断するな", image=False)
                self.assertEqual(len(calls), 2)
                self.assertIn("session cache", window.status.text())
                window.settings.language = "zh"
                window._lookup("油断するな", image=False)
                self.assertEqual(len(calls), 2)
                self.assertEqual(window.current_result.language, "zh")
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_bubble_toggles_panel_at_same_position_even_while_busy(self):
        with tempfile.TemporaryDirectory() as directory:
            window = MainWindow(store=ConfigStore(Path(directory)), start_services=False)
            window._bubble_enabled = True
            window.move(123, 87)
            window.resize(500, 600)
            window.show_panel()
            APP.processEvents()
            position, size = window.pos(), window.size()
            with patch.object(window, "_lookup") as lookup:
                QTest.mouseClick(window.bubble, Qt.MouseButton.LeftButton)
                self.assertFalse(window.isVisible())
                self.assertTrue(window.bubble.isVisible())
                QTest.mouseClick(window.bubble, Qt.MouseButton.LeftButton)
                self.assertTrue(window.isVisible())
                self.assertEqual(window.pos(), position)
                self.assertEqual(window.size(), size)
                window._set_busy(True)
                QTest.mouseClick(window.bubble, Qt.MouseButton.LeftButton)
                self.assertFalse(window.isVisible())
                lookup.assert_not_called()
                self.assertFalse(window.capture_active)
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_capture_result_and_cancel_preserve_panel_position(self):
        with tempfile.TemporaryDirectory() as directory:
            window = MainWindow(store=ConfigStore(Path(directory)), start_services=False)
            window._bubble_enabled = True
            window.move(141, 109)
            window.resize(500, 600)
            window.show_panel()
            APP.processEvents()
            position, size = window.pos(), window.size()
            image = QImage(300, 120, QImage.Format.Format_RGB32)
            image.fill(QColor("white"))
            window.hide()
            window.capture_active = True
            with patch.object(window, "_lookup") as lookup:
                # The selection may be on a different monitor; the panel must
                # stay exactly where the user left it regardless of that anchor.
                window._image_selected(image, QPoint(3500, 1900))
                self.assertTrue(window.isVisible())
                self.assertEqual(window.pos(), position)
                self.assertEqual(window.size(), size)
                self.assertFalse(window.capture_active)
                self.assertTrue(lookup.call_args.args[0].startswith(b"\x89PNG\r\n\x1a\n"))
            window.hide()
            window._before_capture_visible = True
            window.capture_active = True
            window._cancel_capture()
            self.assertTrue(window.isVisible())
            self.assertEqual(window.pos(), position)
            window.hide()
            window._before_capture_visible = False
            window.capture_active = True
            window._cancel_capture()
            self.assertFalse(window.isVisible())
            self.assertTrue(window.bubble.isVisible())
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_async_result_cache_and_hidden_window(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(Path(directory))
            store.save(AppSettings(base_url="http://127.0.0.1:11434/v1", model="vision-local"))
            window = MainWindow(store=store, start_services=False, demo=True)
            self.assertTrue(window._ensure_ready())
            self.assertFalse(window.save_button.isEnabled())
            with patch("kana_lens.app.LookupClient.lookup_text", return_value=demo_result()) as lookup:
                window._lookup("油断するな", image=False)
                deadline = time.monotonic() + 3
                while window.busy and time.monotonic() < deadline:
                    APP.processEvents()
                    time.sleep(.01)
                self.assertFalse(window.busy)
                self.assertEqual(window.current_result.words[0].reading, "ゆだん")
                self.assertFalse(window.isVisible())
                self.assertTrue(window.save_button.isEnabled())
                window._lookup("油断するな", image=False)
                self.assertEqual(lookup.call_count, 1)
                self.assertIn("缓存", window.status.text())
            window._shutdown = True
            window.close()
            window.bubble.close()

    def test_explicit_collection_export_and_remember_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = ConfigStore(root)
            settings = AppSettings(remember_key=False)
            store.save(settings)
            self.assertFalse(ConfigStore(root).load().remember_key)
            dialog = SettingsDialog(settings, "test-key")
            self.assertFalse(dialog.remember.isChecked())
            dialog._endpoint_edited("http://127.0.0.1:11434/v1")
            self.assertEqual(dialog.key.text(), "")
            dialog.close()
            source, output = root / "vocabulary.json", root / "vocab.csv"
            self.assertEqual(collect_result(source, demo_result()), 1)
            self.assertEqual(collect_result(source, demo_result()), 0)
            self.assertEqual(export_vocabulary(source, output), 1)
            self.assertIn("ゆだん", output.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
