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


if __name__ == "__main__":
    unittest.main()
