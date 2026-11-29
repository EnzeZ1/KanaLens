"""Existing-instance detection with mocked Win32 APIs; no native Windows calls."""

from __future__ import annotations

import ctypes
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from kana_lens.instances import (
    CURRENT_WINDOW_TITLE, DRAG_SELECTION_WINDOW_TITLE, LEGACY_WINDOW_TITLE,
    find_existing_instances,
)


class ExistingInstanceTests(unittest.TestCase):
    def detect(self, windows=None, pids=None, current_title=CURRENT_WINDOW_TITLE):
        windows, pids = windows or {}, pids or {}

        def read_pid(handle, pointer):
            pid = pids.get(handle, 0)
            ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint32)).contents.value = pid
            return 15 if pid else 0

        api = SimpleNamespace(
            FindWindowW=Mock(side_effect=lambda class_name, title: windows.get(title, 0)),
            GetWindowThreadProcessId=Mock(side_effect=read_pid),
        )
        with patch("kana_lens.instances.sys.platform", "win32"), \
                patch("kana_lens.instances.os.getpid", return_value=123), \
                patch.object(ctypes, "WinDLL", return_value=api, create=True):
            result = find_existing_instances(current_title)
        return result, api

    def test_no_matching_window(self):
        result, api = self.detect()
        self.assertEqual(result, [])
        self.assertEqual(api.FindWindowW.call_count, 3)
        api.GetWindowThreadProcessId.assert_not_called()

    def test_legacy_window(self):
        result, _ = self.detect({LEGACY_WINDOW_TITLE: 1001}, {1001: 456})
        self.assertEqual(result, [LEGACY_WINDOW_TITLE])

    def test_current_version_window(self):
        result, _ = self.detect({CURRENT_WINDOW_TITLE: 1002}, {1002: 456})
        self.assertEqual(result, [CURRENT_WINDOW_TITLE])

    def test_previous_drag_selection_release_is_detected(self):
        result, _ = self.detect({DRAG_SELECTION_WINDOW_TITLE: 1003}, {1003: 456})
        self.assertEqual(result, [DRAG_SELECTION_WINDOW_TITLE])

    def test_own_process_is_excluded(self):
        result, _ = self.detect({LEGACY_WINDOW_TITLE: 1001, CURRENT_WINDOW_TITLE: 1002},
                                {1001: 123, 1002: 123})
        self.assertEqual(result, [])

    def test_duplicate_title_is_only_queried_once(self):
        result, api = self.detect({LEGACY_WINDOW_TITLE: 1001}, {1001: 456}, LEGACY_WINDOW_TITLE)
        self.assertEqual(result, [LEGACY_WINDOW_TITLE])
        queried_titles = [call.args[1] for call in api.FindWindowW.call_args_list]
        self.assertEqual(queried_titles.count(LEGACY_WINDOW_TITLE), 1)

    def test_same_window_is_only_reported_once(self):
        result, api = self.detect({LEGACY_WINDOW_TITLE: 1001, CURRENT_WINDOW_TITLE: 1001}, {1001: 456})
        self.assertEqual(result, [LEGACY_WINDOW_TITLE])
        self.assertEqual(api.GetWindowThreadProcessId.call_count, 1)

    def test_disappeared_window_is_ignored(self):
        result, _ = self.detect({LEGACY_WINDOW_TITLE: 1001}, {})
        self.assertEqual(result, [])

    def test_non_windows_never_loads_win32(self):
        with patch("kana_lens.instances.sys.platform", "linux"), \
                patch.object(ctypes, "WinDLL", create=True) as loader:
            self.assertEqual(find_existing_instances(), [])
        loader.assert_not_called()

    def test_unavailable_api_is_harmless(self):
        with patch("kana_lens.instances.sys.platform", "win32"), \
                patch.object(ctypes, "WinDLL", side_effect=OSError("unavailable"), create=True):
            self.assertEqual(find_existing_instances(), [])


if __name__ == "__main__":
    unittest.main()
