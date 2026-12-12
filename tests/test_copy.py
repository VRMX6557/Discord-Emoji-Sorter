"""Тесты генерации текста копирования: буфер не должен попадать в текст."""

import unittest

from emoji_sorter.models import Cell, Tag
from emoji_sorter.tags import group_copy_text, parse_tags


def make_cells():
    tokens = [
        "<a:vrmx_wag:1193110878426513458>",
        "<:vrur_blep:1252229219388489738>",
        "🍺",
        "<:heart:42>",
    ]
    tags, errors = parse_tags(" ".join(tokens))
    assert not errors
    return {i: Cell(i, "x.png", tag) for i, tag in enumerate(tags)}


class CopyTests(unittest.TestCase):
    def test_group_only(self):
        cells = make_cells()
        text = group_copy_text(cells, [0, 2])
        self.assertEqual(text, "<a:vrmx_wag:1193110878426513458> 🍺")
        self.assertNotIn("<:vrur_blep:1252229219388489738>", text)
        self.assertNotIn("<:heart:42>", text)

    def test_buffer_excluded(self):
        cells = make_cells()
        group_items = [0, 3]
        buffer_items = [1, 2]  # эти ячейки в буфере
        text = group_copy_text(cells, group_items)
        self.assertEqual(text, "<a:vrmx_wag:1193110878426513458> <:heart:42>")
        for i in buffer_items:
            self.assertNotIn(cells[i].tag.full, text)

    def test_empty_group(self):
        self.assertEqual(group_copy_text(make_cells(), []), "")

    def test_unicode_kept_as_is(self):
        cells = make_cells()
        self.assertEqual(group_copy_text(cells, [2]), "🍺")


if __name__ == "__main__":
    unittest.main()
