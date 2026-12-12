"""Programmatic GUI tests for download-only UI; no visual checks."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QCloseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from emoji_sorter import storage  # noqa: E402
from emoji_sorter.app import MainWindow  # noqa: E402
from emoji_sorter.models import Cell, Group, Tag  # noqa: E402


class DownloadOnlyUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.original_session_path = storage.session_path
        self.original_cache_dir = storage.cache_dir
        self.session_file = self.root / "session.json"
        self.cache_root = self.root / "cache"
        storage.session_path = lambda: self.session_file
        storage.cache_dir = lambda: self.cache_root
        self.window = MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.deleteLater()
        self.app.processEvents()
        storage.session_path = self.original_session_path
        storage.cache_dir = self.original_cache_dir
        self.tmp.cleanup()

    def test_download_only_ui_has_no_source_mode_controls(self):
        window = self.window
        self.assertTrue(hasattr(window, "download_source"))
        self.assertFalse(window.download_source.isHidden())
        self.assertFalse(hasattr(window, "mode_screenshots"))
        self.assertFalse(hasattr(window, "mode_archive"))
        self.assertFalse(hasattr(window, "screenshot_source"))
        self.assertFalse(hasattr(window, "archive_source"))
        self.assertFalse(hasattr(window, "source_stack"))
        self.assertFalse(hasattr(window, "_set_source_mode"))

    def test_old_session_with_legacy_source_fields_restores_without_crash(self):
        window = self.window
        window.cells = {0: Cell(0, "old.png", Tag("old", "unicode", "old", "old"), source="old")}
        window.groups = [Group("g1", "?????? 1", [0])]
        window.buffer_items = []
        event = QCloseEvent(); window.closeEvent(event)
        saved = json.loads(self.session_file.read_text(encoding="utf-8"))
        # simulate legacy session shape
        saved["source_mode"] = "screenshots"
        saved["archive_path"] = "C:/tmp/old.zip"
        saved["files"] = ["C:/tmp/a.png"]
        self.session_file.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")

        restored = MainWindow(); restored.show(); self.app.processEvents()
        self.assertEqual(list(restored.cells.keys()), [0])
        self.assertEqual(restored.groups[0].items, [0])
        self.assertFalse(restored.download_source.isHidden())
        restored.deleteLater()


if __name__ == "__main__":
    unittest.main()
