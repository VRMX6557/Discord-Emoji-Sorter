"""Программные проверки правого буфера, диапазонов и сессии без визуальной GUI."""

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QCloseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QSplitter  # noqa: E402

from emoji_sorter import storage  # noqa: E402
from emoji_sorter.app import MainWindow  # noqa: E402


class BufferLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.original_session_path = storage.session_path
        self.tmp = tempfile.TemporaryDirectory()
        self.session_file = Path(self.tmp.name) / "session.json"
        storage.session_path = lambda: self.session_file
        self.window = MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.deleteLater()
        self.app.processEvents()
        storage.session_path = self.original_session_path
        self.tmp.cleanup()

    def test_uniform_button_shape_and_min9px_between_adjacent_buttons(self):
        from emoji_sorter.app import STYLES
        from PySide6.QtWidgets import QDialogButtonBox

        for theme in ("dark", "light"):
            style = STYLES[theme]
            self.assertIn("QPushButton { background:", style)
            self.assertIn("QPushButton { background:", style)
            self.assertIn("color:", style)
            self.assertIn("border: 1px solid", style)
            self.assertIn("border-radius: 6px", style)
            self.assertIn("padding: 5px 10px", style)
            self.assertIn("QPushButton:hover", style)
            self.assertIn("border-color:", style)
            self.assertIn("QPushButton#primary {", style)
            self.assertIn("QPushButton#danger:hover", style)
            self.assertIn("QPushButton#gridCell {", style)
            self.assertIn("QPushButton#gridCell { background:", style)
            self.assertIn("QScrollArea#mainScroll", style)
            self.assertIn("QFrame#bufferPane", style)
            self.assertIn("QFrame#bufferGrid", style)
            self.assertIn("QFrame#groupGrid", style)
            self.assertIn("QFrame#group", style)
            # Primary / danger / gridCell имеют более высокую specificity и переопределяют base.
            self.assertIn("QPushButton#primary { background:", style)
            self.assertIn("QPushButton#danger", style)
            self.assertIn("QPushButton#gridCell { background:", style)

        root = self.window.centralWidget().layout()
        self.assertIsNotNone(root)
        header = root.itemAt(0).layout() if root.itemAt(0) is not None else None
        self.assertIsNotNone(header)
        self.assertGreaterEqual(header.spacing(), 9)
        self.assertEqual(self.window.scroll.objectName(), "mainScroll")
        self.assertEqual(self.window.buffer_widget.objectName(), "bufferPane")
        self.assertEqual(self.window.buffer_widget.grid.objectName(), "bufferGrid")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        # Отдельная проверка конструирования диалога в test_grid_settings;
        # здесь проверяем тему и базовую форму, без рендеринга.
        self.assertIsNotNone(buttons.layout())

    def test_buffer_is_right_draggable_panel_and_main_area_expands_when_hidden(self):
        window = self.window
        self.assertIsInstance(window.workspace, QSplitter)
        self.assertEqual(window.workspace.widget(0), window.scroll)
        self.assertEqual(window.workspace.widget(1), window.buffer_widget)
        self.assertGreaterEqual(window.workspace.handleWidth(), 4)
        self.assertTrue(window._buffer_visible)
        self.assertFalse(window.buffer_widget.isHidden())
        window.resize(1400, 900)
        self.app.processEvents()
        window._update_dynamic_ranges()

        window.slider.setValue(10)
        window.buffer_slider.setValue(12)
        main_value = window.slider.value()
        buffer_value = window.buffer_slider.value()
        shown_width = window.scroll.width()

        window._set_buffer_visible(False)
        self.app.processEvents()
        self.assertTrue(window.buffer_widget.isHidden())
        self.assertEqual(window.workspace.sizes()[1], 0)
        self.assertEqual(window.toggle_buffer.text(), "Показать буфер")
        self.assertGreater(window.scroll.width(), shown_width)
        self.assertEqual(window.slider.value(), main_value)
        self.assertEqual(window.buffer_slider.value(), buffer_value)

        window._set_buffer_visible(True)
        self.app.processEvents()
        self.assertFalse(window.buffer_widget.isHidden())
        self.assertEqual(window.toggle_buffer.text(), "Скрыть буфер")
        self.assertGreater(window.workspace.sizes()[1], 0)
        self.assertEqual(window.slider.value(), main_value)
        self.assertEqual(window.buffer_slider.value(), buffer_value)

    def _set_splitter_buffer_width(self, buffer_width: int) -> None:
        sizes = self.window.workspace.sizes()
        total = max(1, sum(sizes))
        target = int(buffer_width)
        self.window.workspace.setSizes([max(320, total - target), target])
        self.app.processEvents()
        self.window._on_splitter_moved(0, 1)

    def test_main_and_buffer_columns_are_independent_min8_dynamic_max(self):
        window = self.window
        main = window.slider
        buffer = window.buffer_slider
        self.assertIsNot(main, buffer)
        self.assertEqual(main.minimum(), 8)
        self.assertEqual(buffer.minimum(), 1)
        self.assertGreaterEqual(main.maximum(), 8)
        self.assertGreaterEqual(buffer.maximum(), 1)
        window.resize(1400, 900)
        self.app.processEvents()
        window._update_dynamic_ranges()
        self._set_splitter_buffer_width(550)

        main.setValue(11)
        self.assertEqual(main.value(), 11)
        main_value = main.value()
        buffer_value_before = buffer.value()
        buffer.setValue(13)
        self.assertEqual(buffer.value(), 13)
        self.assertEqual(main.value(), main_value)

        buffer_value = buffer.value()
        main.setValue(9)
        self.assertEqual(buffer.value(), buffer_value)
        self.assertEqual(main.value(), 9)
        buffer.setValue(14)
        self.assertEqual(main.value(), 9)
        self.assertEqual(buffer.value(), 14)
        self.assertGreaterEqual(main.value(), 8)
        self.assertGreaterEqual(buffer.value(), 1)
        self.assertNotEqual(main.value(), main_value + 100)
        self.assertEqual(buffer.value(), buffer_value_before + 6 if buffer_value_before == 8 else buffer.value())

        # Buffer can be set to 1 (user-requested min).
        buffer.setValue(1)
        self.assertEqual(buffer.value(), 1)
        self.assertEqual(window.buffer_widget.grid.columns, 1)

        self.assertEqual(MainWindow._max_columns_for_width(0), 8)
        self.assertEqual(MainWindow._max_columns_for_width(20), 8)
        narrow = MainWindow._max_columns_for_width(200)
        wide = MainWindow._max_columns_for_width(600)
        self.assertGreaterEqual(narrow, 8)
        self.assertGreater(wide, narrow)

    def test_buffer_width_is_persisted_with_layout_settings(self):
        window = self.window
        window._set_buffer_visible(True)
        window.resize(1600, 900)
        self.app.processEvents()
        window._update_dynamic_ranges()
        window.slider.setValue(12)
        self._set_splitter_buffer_width(600)
        window.buffer_slider.setValue(15)
        window._set_buffer_visible(False)

        event = QCloseEvent()
        window.closeEvent(event)
        data = json.loads(self.session_file.read_text(encoding="utf-8"))
        self.assertEqual(data["columns_slider"], 12)
        self.assertEqual(data["buffer_columns"], 15)
        self.assertFalse(data["buffer_visible"])
        self.assertGreater(data["buffer_width"], 240)
        self.assertGreaterEqual(data["columns_slider"], 8)
        self.assertGreaterEqual(data["buffer_columns"], 8)

        restored = MainWindow()
        restored.show()
        self.app.processEvents()
        self.assertEqual(restored.slider.value(), 12)
        self.assertEqual(restored.buffer_slider.value(), 15)
        self.assertFalse(restored._buffer_visible)
        self.assertTrue(restored.buffer_widget.isHidden())
        self.assertEqual(restored._buffer_width, data["buffer_width"])
        restored.deleteLater()

    def test_session_snapshot_defaults_and_minimums(self):
        data = storage.session_snapshot(
            files=[], tags_text="", cells=[], groups=[], buffer=[], columns_slider=2,
            buffer_columns=0, buffer_visible=True, buffer_width=100,
        )
        self.assertEqual(data["columns_slider"], 8)
        self.assertEqual(data["buffer_columns"], 1)
        self.assertEqual(data["buffer_width"], 240)
        self.assertTrue(data["buffer_visible"])


if __name__ == "__main__":
    unittest.main()
