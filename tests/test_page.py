import json
import re
import unittest

from helpers import TempHome

from chalk import page


class Assemble(unittest.TestCase):
    def test_one_self_contained_file(self):
        html = page.assemble("ko")
        self.assertNotIn("@include", html)
        self.assertNotIn("/*@i18n*/", html)
        self.assertNotIn("@lang", html)
        self.assertIn('<html lang="ko">', html)
        self.assertIsNone(re.search(r'<script[^>]+src=|<link[^>]+stylesheet', html))

    def test_parts_are_in_order(self):
        html = page.assemble("en")
        marks = [html.index("/* " + name + " */") for name in page.PARTS]
        self.assertEqual(marks, sorted(marks))

    def test_dictionary_is_embedded_safely(self):
        html = page.assemble("en")
        m = re.search(r"window\.__chalkI18n = (\{.*?\});", html, re.S)
        self.assertNotIn("</", m.group(1))
        self.assertEqual(json.loads(m.group(1).replace("<\\/", "</"))["ref.board"], "board")

    def test_unknown_language_gets_the_english_page(self):
        self.assertIn('<html lang="en">', page.assemble("xx"))


class BuildUsesAssemble(TempHome):
    def test_built_html_has_board_language(self):
        p = self.put()
        b = json.loads(p.read_text(encoding="utf-8"))
        b["lang"] = "en"
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        self.build(p)
        self.assertIn('<html lang="en">', p.with_suffix(".html").read_text(encoding="utf-8"))


class Embedding(unittest.TestCase):
    def test_a_closing_script_tag_in_a_string_cannot_end_the_script(self):
        out = page.embed({"k": "</script><script>alert(1)</script>"})
        self.assertNotIn("</", out)
        self.assertEqual(json.loads(out.replace("<\\/", "</"))["k"], "</script><script>alert(1)</script>")


if __name__ == "__main__":
    unittest.main()
