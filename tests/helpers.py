"""Shared helpers for chalkboard tests. Standard library only."""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures"
SCRIPTS = REPO / "skills" / "chalkboard" / "scripts"
BOARD_PY = SCRIPTS / "board.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import board  # noqa: E402  (needs SCRIPTS on sys.path)

_FIXTURE_BOARD = json.loads((FIXTURES / "board.json").read_text(encoding="utf-8"))


def load_board():
    """A fresh copy of the fixture board that a test may change."""
    return copy.deepcopy(_FIXTURE_BOARD)


def build_data(board_json=None, root=None):
    """Run the Builder in-process. Returns (data, builder)."""
    bld = board.Builder(load_board() if board_json is None else board_json, Path(root or FIXTURES / "project"))
    return bld.run(), bld


def run_cli(*args, home, cwd=None, server=False):
    """Run board.py as a user would. No network, and no server unless asked."""
    env = dict(os.environ, CHALKBOARD_HOME=str(home), CHALKBOARD_OFFLINE="1", PYTHONIOENCODING="utf-8")
    env.pop("CHALKBOARD_NO_SERVER", None)
    if not server:
        env["CHALKBOARD_NO_SERVER"] = "1"
    return subprocess.run([sys.executable, str(BOARD_PY)] + [str(a) for a in args], env=env, cwd=str(cwd or REPO),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8")


class TempHome(unittest.TestCase):
    """Gives each test its own boards folder at self.home."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="chalk-test-")
        self.home = Path(self._tmp).resolve()

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def put(self, project="demo", topic="board"):
        """Copy the fixture board to home/<project>/<topic>.json and return that path."""
        p = self.home / project / (topic + ".json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(load_board(), ensure_ascii=False), encoding="utf-8")
        return p

    def build(self, path):
        r = run_cli("build", str(path), "--root", str(FIXTURES / "project"), home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r
