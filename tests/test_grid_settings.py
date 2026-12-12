"""Программные проверки настроек сетки и порядка скриншотов без визуального GUI."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from emoji_sorter import slicing  # noqa: E402
from emoji_sorter.app import MainWindow, SettingsDialog, _path_key  # noqa: E402
from emoji_sorter.models import GridOverride  # noqa: E402


class GridSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_path_key_is_normalized_absolute_path(self):
        relative = os.path.join("samples", "grid_1.png")
        expected = os.path.realpath(os.path.abspath(os.path.expanduser(relative)))
        self.assertEqual(_path_key(relative), expected)

    def test_accept_saves_current_fields_without_recalculate(self):
        dialog = SettingsDialog(None, "nonexistent-grid-settings.png", GridOverride(), 28)
        dialog.cols.setValue(39)
        dialog.rows.setValue(5)
        dialog.origin_x.setValue(8)
        dialog.origin_y.setValue(9)
        dialog.gap_x.setValue(2)
        dialog.gap_y.setValue(3)
        dialog.cell_size.setValue(48)
        dialog.thr.setValue(37)
        dialog.extra.setText("1, 0, 0, 2")

        dialog.accept()

        result = dialog.result_override
        self.assertEqual(result.columns, 39)
        self.assertEqual(result.rows, 5)
        self.assertEqual(result.origin_x, 8)
        self.assertEqual(result.origin_y, 9)
        self.assertEqual(result.gap_x, 2)
        self.assertEqual(result.gap_y, 3)
        self.assertEqual(result.cell_size, 48)
        self.assertEqual(result.threshold, 37)
        self.assertEqual(result.extra, [1, 0, 0, 2])
        self.assertEqual(dialog.result_threshold, 37)

    def test_incomplete_last_row_and_middle_cells_can_toggle_and_apply(self):
        columns, rows, cell, gap, margin = 5, 3, 40, 4, 8
        width = columns * cell + (columns - 1) * gap + 2 * margin
        height = rows * cell + (rows - 1) * gap + 2 * margin
        img = Image.new("RGB", (width, height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        n = 0
        for r in range(rows):
            count = columns if r < rows - 1 else columns - 2
            for c in range(count):
                x = margin + c * (cell + gap)
                y = margin + r * (cell + gap)
                color = (180, 90 + n % 100, 120 + n % 100)
                draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=color)
                n += 1

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "incomplete.png"
            img.save(path)
            dialog = SettingsDialog(None, str(path), GridOverride(), 28)
            self.assertIsNotNone(dialog.info)
            assert dialog.info is not None
            initial_total = dialog.info.total
            ncols = dialog.info.columns
            nrows = dialog.info.rows
            capacity = ncols * nrows
            self.assertEqual(len(dialog.cells_editor._buttons), capacity)
            self.assertEqual(dialog.info.render_counts[-1], columns - 2)

            last_row_start = (nrows - 1) * ncols
            first_undefined_key = last_row_start + dialog.info.render_counts[-1]
            self.assertEqual(first_undefined_key, 13)
            buttons = dialog.cells_editor._buttons
            undefined_button = buttons[first_undefined_key]
            self.assertTrue(undefined_button.property("inactive"))
            self.assertTrue(undefined_button.property("undefined"))
            self.assertTrue(undefined_button.isEnabled(), "Выключенную визуально ячейку нужно мочь включить")
            self.assertEqual(undefined_button.text(), "·")

            undefined_button.click()
            self.assertEqual(dialog.info.total, initial_total + 1)
            self.assertIn((2, 3), list(slicing.positions(dialog.info)))
            buttons = dialog.cells_editor._buttons
            self.assertFalse(buttons[first_undefined_key].property("inactive"))
            self.assertEqual(buttons[first_undefined_key].text(), str(initial_total + 1))

            middle_key = 1
            buttons[middle_key].click()
            self.assertEqual(dialog.info.total, initial_total)  # +1 незаданная, -1 занятая
            actual_keys = {row * ncols + col for row, col in slicing.positions(dialog.info)}
            self.assertNotIn(middle_key, actual_keys)
            self.assertIn(first_undefined_key, actual_keys)
            self.assertEqual(len(actual_keys), len(set(actual_keys)))

            dialog.accept()
            result = dialog.result_override
            self.assertIn(middle_key, result.disabled_cells)
            self.assertIn(first_undefined_key, result.enabled_cells)



if __name__ == "__main__":
    unittest.main()
