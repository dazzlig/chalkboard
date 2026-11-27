import json
import unittest

from helpers import build_data, load_board

from chalk import i18n


class Dictionaries(unittest.TestCase):
    def test_every_language_has_the_same_keys(self):
        en = set(i18n.load("en"))
        self.assertIn("ko", i18n.available())
        for lang in i18n.available():
            raw = json.loads((i18n.LANG_DIR / (lang + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(set(raw), en, lang)

    def test_pick(self):
        self.assertEqual(i18n.pick("ko-KR"), "ko")
        self.assertEqual(i18n.pick("EN"), "en")
        self.assertEqual(i18n.pick("xx"), "en")
        self.assertEqual(i18n.pick(None), "en")

    def test_load_gives_the_language_over_english(self):
        self.assertEqual(i18n.load("ko")["note.fail"], "실패하면")
        self.assertEqual(i18n.load("xx")["note.fail"], "If it fails")


class BuilderLanguage(unittest.TestCase):
    def test_board_without_lang_is_korean(self):
        data, _ = build_data()
        self.assertEqual(data["lang"], "ko")
        self.assertEqual(data["steps"][0]["draw"][0]["ref"], "[보드 1-1 <주제>.json]")
        self.assertEqual(data["steps"][2]["draw"][0]["head"], "실패하면")

    def test_english_board(self):
        b = load_board()
        b["lang"] = "en"
        data, _ = build_data(b)
        self.assertEqual(data["lang"], "en")
        self.assertTrue(data["steps"][0]["draw"][0]["ref"].startswith("[board 1-1 "))
        self.assertEqual(data["steps"][2]["draw"][0]["head"], "If it fails")

    def test_unknown_language_falls_back_to_english_and_warns(self):
        b = load_board()
        b["lang"] = "xx"
        data, bld = build_data(b)
        self.assertEqual(data["steps"][2]["draw"][0]["head"], "If it fails")
        self.assertEqual(len([w for w in bld.warns if "xx" in w]), 1)

    def test_guess_label_follows_the_language(self):
        b = load_board()
        b["lang"] = "en"
        box = b["steps"][0]["draw"][0]
        del box["src"]
        box["guess"] = True
        data, bld = build_data(b)
        self.assertEqual(bld.errors, [])
        self.assertEqual(data["steps"][0]["draw"][0]["subs"][-1], "(guess)")


if __name__ == "__main__":
    unittest.main()
