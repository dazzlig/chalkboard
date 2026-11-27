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


# ---------- server helpers ----------

import http.client  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402


def start(srv):
    """Run a BoardServer in a daemon thread. The thread is at srv.thread."""
    srv.thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    srv.thread.start()
    return srv


def request(srv, method, path, body=None, cookie=True, headers=None):
    """One HTTP request to the server. Returns (status, headers, body bytes)."""
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    try:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        sent = {"Host": "127.0.0.1:%d" % srv.port}
        if cookie:
            sent["Cookie"] = "%s=%s" % (srv.cookie_name, srv.token)
        if body is not None:
            sent["Content-Type"] = "application/json"
            sent["Content-Length"] = str(len(body))
        sent.update(headers or {})
        for k, v in sent.items():
            conn.putheader(k, v)
        conn.endheaders(body)
        resp = conn.getresponse()
        return resp.status, resp.headers, resp.read()
    finally:
        conn.close()


class stream:
    """Reads a server-sent event stream line by line. Use as a context manager."""

    def __init__(self, srv, path):
        self.conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
        self.conn.request("GET", path, headers={"Cookie": "%s=%s" % (srv.cookie_name, srv.token)})
        self.resp = self.conn.getresponse()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.resp.close()
        self.conn.close()

    def next(self, event, timeout=2):
        """The JSON data of the next event with this name."""
        deadline = time.time() + timeout
        name = None
        while time.time() < deadline:
            line = self.resp.fp.readline().decode("utf-8").rstrip("\r\n")
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:") and name == event:
                return json.loads(line[5:].strip())
            elif line == "":
                name = None
        raise AssertionError("no %r event within %ss" % (event, timeout))


class ServerCase(TempHome):
    """A built fixture board at home/demo/board.json and a running server at self.srv."""

    def setUp(self):
        super().setUp()
        from chalk.server import BoardServer
        self.board_json = self.put()
        self.build(self.board_json)
        self.srv = start(BoardServer(self.home))

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def get(self, path, cookie=True, headers=None):
        return request(self.srv, "GET", path, cookie=cookie, headers=headers)

    def post(self, path, obj, cookie=True, headers=None):
        return request(self.srv, "POST", path, body=json.dumps(obj, ensure_ascii=False).encode("utf-8"), cookie=cookie, headers=headers)

    def stream(self, path):
        return stream(self.srv, path)

    def rebuild(self):
        """Add one stroke to the board and build it again."""
        b = json.loads(self.board_json.read_text(encoding="utf-8"))
        n = len(b["steps"])
        b["steps"].append({"pane": "map", "say": "One more stroke.", "draw": [
            {"type": "note", "id": "extra%d" % n, "col": 2, "row": 3.3, "span": 1.8, "kind": "info", "text": "extra %d" % n}]})
        self.board_json.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.05)  # so the data file's modification time moves on coarse clocks
        self.build(self.board_json)
