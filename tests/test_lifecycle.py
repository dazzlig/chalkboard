import http.server
import json
import os
import shutil
import socket
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from helpers import FIXTURES, TempHome, load_board, run_cli

from chalk import server
from chalk.paths import BoardFiles


class Lifecycle(TempHome):
    def tearDown(self):
        run_cli("serve", "--stop", home=self.home)
        super().tearDown()

    def test_ensure_running_starts_once_and_reuses(self):
        a = server.ensure_running(self.home)
        b = server.ensure_running(self.home)
        self.assertIsNotNone(a)
        self.assertEqual((a["port"], a["pid"]), (b["port"], b["pid"]))
        self.assertNotEqual(a["pid"], os.getpid())

    def test_started_server_answers_ping_with_its_pid(self):
        info = server.ensure_running(self.home)
        with urllib.request.urlopen("http://127.0.0.1:%d/ping" % info["port"], timeout=2) as r:
            self.assertEqual(json.loads(r.read().decode("utf-8"))["pid"], info["pid"])

    def test_dead_server_info_is_discarded(self):
        (self.home / server.INFO).write_text(json.dumps({"port": 1, "pid": 999999, "token": "x"}), encoding="utf-8")
        self.assertIsNone(server.read_info(self.home))
        self.assertFalse((self.home / server.INFO).exists())

    def test_damaged_info_is_discarded(self):
        (self.home / server.INFO).write_text("{not json", encoding="utf-8")
        self.assertIsNone(server.read_info(self.home))

    def test_port_taken_by_someone_else_is_not_our_server(self):
        other = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        try:
            (self.home / server.INFO).write_text(
                json.dumps({"port": other.server_address[1], "pid": os.getpid(), "token": "x"}), encoding="utf-8")
            self.assertIsNone(server.read_info(self.home))
        finally:
            other.shutdown()
            other.server_close()

    def test_stop_removes_info_and_the_server(self):
        info = server.ensure_running(self.home)
        r = run_cli("serve", "--stop", home=self.home)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.home / server.INFO).exists())
        with self.assertRaises(OSError):
            urllib.request.urlopen("http://127.0.0.1:%d/ping" % info["port"], timeout=1)

    def test_open_url_carries_the_token_and_quotes_names(self):
        f = BoardFiles(self.put("데모", "a b"))
        url = server.open_url({"port": 4321, "pid": 1, "token": "tok"}, f)
        self.assertEqual(url, "http://127.0.0.1:4321/open/%EB%8D%B0%EB%AA%A8/a%20b?k=tok")

    def test_build_reports_interactive_url(self):
        p = self.put()
        r = run_cli("build", str(p), "--root", str(FIXTURES / "project"), home=self.home, server=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"interactive: http://127\.0\.0\.1:\d+/b/demo/board\.html")
        self.assertNotIn("k=", r.stdout)
        self.assertNotIn(server.read_info(self.home)["token"], r.stdout)

    def test_build_outside_home_is_read_only(self):
        outside = Path(tempfile.mkdtemp(prefix="chalk-out-"))
        try:
            p = outside / "board.json"
            p.write_text(json.dumps(load_board(), ensure_ascii=False), encoding="utf-8")
            r = run_cli("build", str(p), "--root", str(FIXTURES / "project"), home=self.home, server=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("interactive: off (read-only file board)", r.stdout)
            self.assertFalse((self.home / server.INFO).exists())
        finally:
            shutil.rmtree(str(outside), ignore_errors=True)

    def test_build_without_server_is_read_only(self):
        r = self.build(self.put())  # run_cli default: CHALKBOARD_NO_SERVER=1
        self.assertIn("interactive: off (read-only file board)", r.stdout)
        self.assertFalse((self.home / server.INFO).exists())


class ReviewFixes(TempHome):
    def tearDown(self):
        run_cli("serve", "--stop", home=self.home)
        super().tearDown()

    def test_a_port_that_does_not_speak_http_is_not_our_server(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)

        def answer():
            try:
                conn, _ = listener.accept()
                conn.recv(1024)
                conn.sendall(b"SSH-2.0-not-http\r\n")
                conn.close()
            except OSError:
                pass

        threading.Thread(target=answer, daemon=True).start()
        try:
            (self.home / server.INFO).write_text(
                json.dumps({"port": listener.getsockname()[1], "pid": os.getpid(), "token": "x"}), encoding="utf-8")
            self.assertIsNone(server.read_info(self.home))
        finally:
            listener.close()

    def test_the_port_is_the_same_after_a_restart(self):
        self.assertTrue(20000 <= server.preferred_port(self.home) < 40000)
        self.assertEqual(server.preferred_port(self.home), server.preferred_port(self.home))
        first = server.ensure_running(self.home)
        run_cli("serve", "--stop", home=self.home)
        second = server.ensure_running(self.home)
        self.assertNotEqual(first["pid"], second["pid"])
        self.assertEqual(first["port"], second["port"])

    def test_the_server_does_not_hold_the_folder_build_ran_in(self):
        work = Path(tempfile.mkdtemp(prefix="chalk-cwd-"))
        moved = work.with_name(work.name + "-moved")
        try:
            p = self.put()
            r = run_cli("build", str(p), "--root", str(FIXTURES / "project"), home=self.home, cwd=work, server=True)
            self.assertIn("interactive: http://", r.stdout, r.stdout + r.stderr)
            os.rename(str(work), str(moved))  # on Windows this fails while a process has the folder as its current directory
            self.assertTrue(moved.is_dir())
        finally:
            shutil.rmtree(str(work), ignore_errors=True)
            shutil.rmtree(str(moved), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
