"""Тесты разбора тегов Discord."""

import unittest

from emoji_sorter.tags import copy_text, parse_one, parse_tags


class ParseOneTests(unittest.TestCase):
    def test_regular_tag(self):
        tag, err = parse_one("<vrur_blep:1252229219388489738>")
        self.assertEqual(err, "")
        self.assertEqual(tag.kind, "custom")
        self.assertEqual(tag.name, "vrur_blep")
        self.assertEqual(tag.id, "1252229219388489738")
        self.assertEqual(tag.full, "<vrur_blep:1252229219388489738>")
        self.assertEqual(tag.caption, ":vrur_blep:")

    def test_real_discord_format_with_leading_colon(self):
        tag, err = parse_one("<:vrur_blep:1252229219388489738>")
        self.assertEqual(err, "")
        self.assertEqual(tag.kind, "custom")
        self.assertEqual(tag.name, "vrur_blep")
        self.assertEqual(tag.full, "<:vrur_blep:1252229219388489738>")
        self.assertEqual(tag.caption, ":vrur_blep:")

    def test_animated_tag(self):
        tag, err = parse_one("<a:vrmx_wag:1193110878426513458>")
        self.assertEqual(err, "")
        self.assertEqual(tag.kind, "animated")
        self.assertEqual(tag.name, "vrmx_wag")
        self.assertEqual(tag.full, "<a:vrmx_wag:1193110878426513458>")
        self.assertEqual(tag.caption, ":vrmx_wag:")

    def test_unicode_emoji(self):
        for token in ("🍺", "🐕", "👍🏽", "👨‍👩‍👧‍👦"):
            tag, err = parse_one(token)
            self.assertEqual(err, "")
            self.assertEqual(tag.kind, "unicode")
            self.assertEqual(tag.full, token)
            self.assertEqual(tag.caption, token)

    def test_invalid_tag_is_error_not_crash(self):
        for token in ("<name:not-a-number>", "<a:name>", "<> ", "<na me:123>"):
            tag, err = parse_one(token)
            self.assertNotEqual(err, "")
            self.assertIsNone(tag)


class ParseListTests(unittest.TestCase):
    def test_mixed_separators(self):
        text = "<a:one:1> <two:2>\n🍺\n<three:3> <four:4>"
        tags, errors = parse_tags(text)
        self.assertEqual(errors, [])
        self.assertEqual([t.full for t in tags],
                         ["<a:one:1>", "<two:2>", "🍺", "<three:3>", "<four:4>"])
        self.assertEqual(copy_text(tags), "<a:one:1> <two:2> 🍺 <three:3> <four:4>")

    def test_errors_are_collected(self):
        tags, errors = parse_tags("<ok:1> <bad:xyz> 🍺")
        self.assertEqual(len(tags), 2)
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
