"""Тесты нарезки: синтетические сетки и эталонные скриншоты."""

import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from emoji_sorter import slicing
from emoji_sorter.models import GridOverride

PROJECT = Path(__file__).resolve().parent.parent
COLORS = [(210, 80, 70), (70, 150, 210), (90, 190, 110), (220, 180, 60),
          (160, 90, 200), (60, 190, 190)]


def make_grid(path, columns, rows, last_row=None, cell=40, gap=4, bg=(0, 0, 0), margin=8):
    """Синтетическая сетка: цветные квадраты на фоне с полями по краям."""
    w = columns * cell + (columns - 1) * gap + 2 * margin
    img = Image.new("RGB", (w, rows * cell + (rows - 1) * gap + 2 * margin), bg)
    draw = ImageDraw.Draw(img)
    n = 0
    for r in range(rows):
        count = columns if last_row is None or r < rows - 1 else last_row
        for c in range(count):
            x = margin + c * (cell + gap)
            y = margin + r * (cell + gap)
            draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=COLORS[n % len(COLORS)])
            n += 1
    img.save(path)
    return n


class SyntheticGridTests(unittest.TestCase):
    def test_five_columns_not_eight(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "grid5.png")
            expected = make_grid(path, columns=5, rows=4)
            info = slicing.analyze_grid(path, GridOverride(), 28)
            self.assertEqual(info.columns, 5, "число колонок не должно быть зашито на 8")
            self.assertEqual(info.rows, 4)
            self.assertEqual(info.total, expected)
            self.assertEqual(expected, 20)

    def test_partial_last_row(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "grid5partial.png")
            expected = make_grid(path, columns=5, rows=5, last_row=3)
            info = slicing.analyze_grid(path)
            self.assertEqual(info.columns, 5)
            self.assertEqual(info.counts[-1], 3)
            self.assertEqual(info.total, expected)
            self.assertEqual(expected, 23)

    def test_only_last_row_may_be_short(self):
        """Пустой эмодзи в конце не-последней строки не должен обрывать строку."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "short_first.png")
            cell, gap, margin, cols, rows = 40, 4, 8, 5, 3
            img = Image.new("RGB", (cols * cell + (cols - 1) * gap + 2 * margin,
                                    rows * cell + (rows - 1) * gap + 2 * margin), (0, 0, 0))
            draw = ImageDraw.Draw(img)
            n = 0
            for r in range(rows):
                count = 3 if r == 0 else cols  # первая строка заканчивается пустым эмодзи
                for c in range(count):
                    x = margin + c * (cell + gap)
                    y = margin + r * (cell + gap)
                    draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=COLORS[n % len(COLORS)])
                    n += 1
            img.save(path)
            info = slicing.analyze_grid(path)
            self.assertEqual(info.columns, 5)
            self.assertEqual(info.counts[0], 5)
            self.assertEqual(info.total, 15)

    def test_dense_39x5(self):
        """Плотная большая сетка не должна склеиваться при уменьшении маски."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "grid39x5.png")
            make_grid(path, columns=39, rows=5)
            info = slicing.analyze_grid(path)
            self.assertEqual(info.columns, 39)
            self.assertEqual(info.rows, 5)
            self.assertEqual(info.counts, [39, 39, 39, 39, 39])
            self.assertEqual(info.total, 195)

    def test_various_grid_sizes_match_actual(self):
        """?????? ??????? ????? ?????? ???????????? ?????."""
        cases = [
            (5, 4, None),
            (8, 5, None),
            (9, 6, None),
            (10, 3, None),
            (12, 8, None),
            (20, 4, None),
            (39, 5, None),
            (7, 7, 4),   # ???????? ????????? ???
            (6, 5, 2),
        ]
        with tempfile.TemporaryDirectory() as td:
            for cols, rows, last in cases:
                with self.subTest(cols=cols, rows=rows, last=last):
                    path = os.path.join(td, f"grid_{cols}x{rows}_{last}.png")
                    expected = make_grid(path, columns=cols, rows=rows, last_row=last)
                    info = slicing.analyze_grid(path, GridOverride(), 28)
                    self.assertEqual(info.columns, cols)
                    self.assertEqual(info.rows, rows)
                    self.assertEqual(info.total, expected)
                    if last is None:
                        self.assertEqual(info.counts, [cols] * rows)
                    else:
                        self.assertEqual(info.counts[-1], last)

    def test_tight_grid_without_gaps(self):
        """??????? ????? ??? ??????? (??? ???????? ??????) ?? ?????? ???????????."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "tight39x5.png")
            # No gap, small margin - similar to dense Discord emoji picker screenshots.
            make_grid(path, columns=39, rows=5, cell=24, gap=0, margin=2)
            info = slicing.analyze_grid(path, GridOverride(), 20)
            self.assertEqual(info.columns, 39)
            self.assertEqual(info.rows, 5)
            self.assertEqual(info.total, 195)

    def test_multiple_screenshots_independent_partial_last_rows(self):
        """Неполным может быть последний ряд каждого скриншота, с разным хвостом."""
        with tempfile.TemporaryDirectory() as td:
            first = os.path.join(td, "first.png")
            second = os.path.join(td, "second.png")
            third = os.path.join(td, "third.png")
            make_grid(first, columns=5, rows=3, last_row=3)   # 13
            make_grid(second, columns=5, rows=4, last_row=1)  # 16
            make_grid(third, columns=5, rows=3, last_row=4)   # 14

            first_info = slicing.analyze_grid(first)
            second_info = slicing.analyze_grid(second)
            third_info = slicing.analyze_grid(third)

            self.assertEqual(first_info.counts, [5, 5, 3])
            self.assertEqual(second_info.counts, [5, 5, 5, 1])
            self.assertEqual(third_info.counts, [5, 5, 4])
            self.assertEqual(first_info.total + second_info.total + third_info.total, 43)

    def test_manual_extra_empty_cell(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "extra.png")
            make_grid(path, columns=5, rows=3)
            info = slicing.analyze_grid(path, GridOverride(extra=[1, 0, 0]))
            self.assertEqual(info.counts[0], 6)
            self.assertEqual(info.total, 16)

    def test_disable_middle_cell_keeps_exact_column_and_order(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "disable.png")
            make_grid(path, columns=5, rows=3)
            ncols = 5
            disabled_key = 1 * ncols + 1  # вторая ячейка второй строки
            info = slicing.analyze_grid(path, GridOverride(disabled_cells=[disabled_key]))
            expected_keys = [key for key in range(15) if key != disabled_key]
            actual_keys = [row * ncols + col for row, col in slicing.positions(info)]
            self.assertEqual(actual_keys, expected_keys)
            self.assertEqual(info.total, 14)
            self.assertEqual(info.counts, [5, 4, 5])

    def test_disable_cell_in_any_row_not_only_last(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "disable-any-row.png")
            make_grid(path, columns=5, rows=4)
            disabled = [1, 7, 12, 18]  # разные строки, включая середину
            info = slicing.analyze_grid(path, GridOverride(disabled_cells=disabled))
            actual = {row * info.columns + col for row, col in slicing.positions(info)}
            self.assertEqual(actual, set(range(20)) - set(disabled))
            self.assertEqual(info.total, 16)

    def test_enable_undefined_cell_in_incomplete_last_row(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "enable-undefined.png")
            make_grid(path, columns=5, rows=3, last_row=3)
            info = slicing.analyze_grid(path, GridOverride(enabled_cells=[14]))  # последняя ячейка 3-го ряда
            self.assertIn((2, 4), list(slicing.positions(info)))
            self.assertEqual(info.total, 14)
            self.assertEqual(info.render_counts, [5, 5, 3])

    def test_disable_undefined_extra_cell(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "disable-extra.png")
            make_grid(path, columns=5, rows=3, last_row=3)
            info = slicing.analyze_grid(path, GridOverride(extra=[1], disabled_cells=[13]))
            positions = list(slicing.positions(info))
            self.assertNotIn((2, 3), positions)
            self.assertNotIn((2, 4), positions)  # незаданная и не включённая
            self.assertEqual(info.total, 13)

    def test_slice_cache_and_square(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "grid.png")
            make_grid(path, columns=5, rows=3)
            info, images = slicing.slice_grid(path)
            self.assertEqual(len(images), 15)
            self.assertTrue(all(os.path.exists(p) for p in images))
            with Image.open(images[0]) as im:
                self.assertEqual(im.size, (128, 128))
            self.assertTrue(os.path.exists(info.preview))
            _, again = slicing.slice_grid(path)
            self.assertEqual(images, again, "повторный разбор должен брать кэш")

    def test_manual_columns_override(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "grid.png")
            make_grid(path, columns=5, rows=3)
            info = slicing.analyze_grid(path, GridOverride(columns=5, rows=3))
            self.assertEqual(info.columns, 5)
            self.assertEqual(info.total, 15)


class ReferenceScreenshotTests(unittest.TestCase):
    """Эталонные файлы не хранятся в репозитории — ищем их в известных местах."""

    @staticmethod
    def find(name):
        places = [
            PROJECT / "tests" / "data" / name,
            PROJECT / "samples" / name,
            PROJECT / name,
            PROJECT.parent / name,
        ]
        for p in places:
            if p.exists():
                return str(p)
        return None

    def test_expected_cell_counts(self):
        cases = [("65015.png", 112), ("65016.png", 52)]
        for name, expected in cases:
            path = self.find(name)
            if path is None:
                self.skipTest("Нет эталонного файла " + name)
            with self.subTest(file=name):
                info = slicing.analyze_grid(path)
                self.assertEqual(info.total, expected)


if __name__ == "__main__":
    unittest.main()
