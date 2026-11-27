import json
import re
import shutil
import unittest

from helpers import FIXTURES, REPO, TempHome, build_data, load_board, run_cli

ROOT = str(FIXTURES / "project")


class BuildFixture(unittest.TestCase):
    def test_builds_clean(self):
        data, bld = build_data()
        self.assertEqual(bld.errors, [])
        self.assertEqual(len(data["steps"]), 8)
        self.assertEqual(data["size"], [1320, 610])
        self.assertEqual(data["answers"], [])

    def test_layout_is_stable(self):
        data, _ = build_data()
        box = data["steps"][0]["draw"][0]
        self.assertEqual((box["x"], box["y"], box["w"], box["h"]), (20.0, 16.0, 180.0, 72))
        arrow = data["steps"][1]["draw"][1]
        self.assertEqual((arrow["x1"], arrow["y1"], arrow["x2"], arrow["y2"]), (207.0, 52.0, 453.0, 52.0))

    def test_missing_src_is_error(self):
        b = load_board()
        del b["steps"][0]["draw"][0]["src"]
        _, bld = build_data(b)
        self.assertEqual(len(bld.errors), 1)

    def test_src_line_past_end_is_error(self):
        b = load_board()
        b["steps"][0]["draw"][0]["src"] = "README.md:999"
        _, bld = build_data(b)
        self.assertEqual(len(bld.errors), 1)

    def test_overlap_is_error(self):
        b = load_board()
        b["steps"][1]["draw"][0].update(col=0, row=0)
        _, bld = build_data(b)
        self.assertTrue(bld.errors)

    def test_four_draws_in_one_step_is_error(self):
        b = load_board()
        b["steps"][0]["draw"] = b["steps"][0]["draw"] * 4
        _, bld = build_data(b)
        self.assertTrue(bld.errors)


class CaptionLength(unittest.TestCase):
    def warns(self, say, lang):
        b = load_board()
        b["lang"] = lang
        b["steps"][0]["say"] = say
        return [w for w in build_data(b)[1].warns if "long sentence" in w]

    def test_latin_sentences_may_be_longer_than_cjk_ones(self):
        english = "The browser sends the signup data to the server and waits for the reply to arrive."  # 83 characters
        self.assertEqual(self.warns(english, "en"), [])
        self.assertEqual(len(self.warns("x" * 111 + ".", "en")), 1)

    def test_korean_sentences_keep_the_70_limit(self):
        self.assertEqual(len(self.warns("가" * 71 + ".", "ko")), 1)
        self.assertEqual(self.warns("가" * 60 + ".", "ko"), [])


class BuildCli(TempHome):
    def test_build_writes_three_files(self):
        p = self.put()
        r = run_cli("build", str(p), "--root", ROOT, home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for suf in (".html", ".data.js", ".lock.json"):
            self.assertTrue(p.with_suffix(suf).is_file(), suf)
        self.assertTrue(p.with_suffix(".data.js").read_text(encoding="utf-8").startswith('window.__chalk({"rev":"'))

    def test_offline_build_fetches_no_fonts(self):
        r = self.build(self.put())
        self.assertEqual(list((self.home / "_assets").glob("*.ttf")) if (self.home / "_assets").exists() else [], [])
        self.assertNotIn("ttf", r.stdout)

    def test_error_writes_nothing(self):
        p = self.put()
        b = json.loads(p.read_text(encoding="utf-8"))
        b["title"] = ""
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        r = run_cli("build", str(p), "--root", ROOT, home=self.home)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(p.with_suffix(".html").exists())

    def test_stale_reports_changed_source(self):
        project = self.home / "src-copy"
        shutil.copytree(str(FIXTURES / "project"), str(project))
        p = self.put()
        r = run_cli("build", str(p), "--root", str(project), home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        clean = run_cli("stale", str(p), "--root", str(project), home=self.home)
        self.assertNotIn("pipeline.py", clean.stdout)
        target = project / "app" / "pipeline.py"
        target.write_text(target.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
        r = run_cli("stale", str(p), "--root", str(project), home=self.home)
        self.assertIn("app/pipeline.py", r.stdout)


class EnglishOutput(TempHome):
    def test_no_korean_in_cli_output(self):
        p = self.put()
        b = json.loads(p.read_text(encoding="utf-8"))
        b["steps"][0]["draw"][0].pop("src")
        b["steps"][1]["pane"] = "nope"
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        r = run_cli("build", str(p), "--root", ROOT, home=self.home)
        out = r.stdout + r.stderr
        self.assertIn('error - step 1-1 "json":', out)
        self.assertIn('error - step 2: pane "nope"', out)
        self.assertIsNone(re.search("[가-힣]", out), out)

    def test_successful_build_speaks_english(self):
        r = self.build(self.put())
        self.assertTrue(r.stdout.startswith("board built: "), r.stdout)
        self.assertIsNone(re.search("[가-힣]", r.stdout), r.stdout)

    def test_path_says_new_board(self):
        r = run_cli("path", "demo", "a topic", home=self.home)
        self.assertEqual(r.stdout.splitlines()[1], "new board")

    def test_no_korean_messages_left_in_source(self):
        src = (REPO / "skills" / "chalkboard" / "scripts" / "board.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall("[가-힣]+", src), [])


class NewFields(unittest.TestCase):
    def board_with_answer(self):
        b = load_board()
        b["panes"].append({"id": "qa1", "title": "Q: lock", "of": "map"})
        b["answers"] = [{"q": "what is the lock?", "about": "n_why", "re": "a1b2c3d4",
                         "steps": [{"pane": "qa1", "say": "It stores hashes.",
                                    "draw": [{"type": "note", "id": "qa_n", "col": 0, "row": 0, "text": "hashes"}]}]}]
        return b

    def test_fields_pass_through(self):
        data, bld = build_data(self.board_with_answer())
        self.assertEqual(bld.errors, [])
        self.assertEqual(data["panes"][1]["of"], "map")
        self.assertEqual(data["panes"][0]["of"], "")
        self.assertEqual(data["answers"][0]["re"], "a1b2c3d4")

    def test_boards_without_the_fields_get_empty_values(self):
        data, _ = build_data()
        self.assertEqual(data["panes"][0]["of"], "")

    def test_of_must_name_another_pane(self):
        b = self.board_with_answer()
        b["panes"][1]["of"] = "nope"
        self.assertEqual(len(build_data(b)[1].errors), 1)
        b["panes"][1]["of"] = "qa1"
        self.assertEqual(len(build_data(b)[1].errors), 1)

    def test_re_does_not_change_the_answer_key(self):
        b = self.board_with_answer()
        k1 = build_data(b)[0]["answers"][0]["key"]
        b["answers"][0]["re"] = "ffffffff"
        self.assertEqual(build_data(b)[0]["answers"][0]["key"], k1)
        del b["answers"][0]["re"]
        data = build_data(b)[0]
        self.assertEqual(data["answers"][0]["key"], k1)
        self.assertEqual(data["answers"][0]["re"], "")


class NestedQuestionPanes(unittest.TestCase):
    def board(self):
        b = load_board()
        b["panes"] += [{"id": "qa1", "title": "Q1", "of": "map"}, {"id": "qa2", "title": "Q2", "of": "qa1"}]
        return b

    def test_a_follow_up_pane_is_grouped_under_the_first_pane(self):
        data, bld = build_data(self.board())
        self.assertEqual(bld.errors, [])
        self.assertEqual([p["of"] for p in data["panes"]], ["", "map", "map"])

    def test_panes_that_point_at_each_other_are_an_error(self):
        b = self.board()
        b["panes"][1]["of"] = "qa2"
        self.assertTrue(build_data(b)[1].errors)


if __name__ == "__main__":
    unittest.main()
