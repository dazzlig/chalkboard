import json
import time
import unittest
import urllib.parse

from helpers import ServerCase, TempHome, start, stream

from chalk import inbox
from chalk.paths import BoardFiles
from chalk.server import BoardServer


class Static(ServerCase):
    def test_ping_needs_no_cookie_and_leaks_nothing(self):
        st, _, body = self.get("/ping", cookie=False)
        self.assertEqual(st, 200)
        self.assertEqual(set(json.loads(body)), {"ok", "pid"})

    def test_open_sets_cookie_and_redirects(self):
        st, h, _ = self.get("/open/demo/board?k=" + self.srv.token, cookie=False)
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], "/b/demo/board.html")
        self.assertIn("%s=%s" % (self.srv.cookie_name, self.srv.token), h["Set-Cookie"])
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])

    def test_open_with_wrong_token_is_refused(self):
        self.assertEqual(self.get("/open/demo/board?k=nope", cookie=False)[0], 401)
        self.assertEqual(self.get("/open/demo/board", cookie=False)[0], 401)

    def test_open_unknown_board_is_not_found(self):
        self.assertEqual(self.get("/open/demo/nope?k=" + self.srv.token, cookie=False)[0], 404)

    def test_board_files_need_the_cookie(self):
        self.assertEqual(self.get("/b/demo/board.data.js", cookie=False)[0], 401)
        self.assertEqual(self.get("/b/demo/board.data.js", cookie=False, headers={"Cookie": self.srv.cookie_name + "=wrong"})[0], 401)
        st, h, body = self.get("/b/demo/board.data.js")
        self.assertEqual(st, 200)
        self.assertTrue(body.startswith(b"window.__chalk("))
        self.assertEqual(h["Cache-Control"], "no-store")

    def test_html_is_served_as_utf8_html(self):
        st, h, body = self.get("/b/demo/board.html")
        self.assertEqual(st, 200)
        self.assertEqual(h["Content-Type"], "text/html; charset=utf-8")
        self.assertIn(b"<!doctype html>", body[:20])

    def test_fonts_are_served_from_assets(self):
        (self.home / "_assets").mkdir(exist_ok=True)
        (self.home / "_assets" / "Test.ttf").write_bytes(b"font")
        st, h, body = self.get("/b/_assets/Test.ttf")
        self.assertEqual((st, body), (200, b"font"))
        self.assertEqual(self.get("/b/_assets/Missing.ttf")[0], 404)

    def test_source_json_and_inbox_are_never_served(self):
        (self.home / "_server.json").write_text("{}", encoding="utf-8")
        (self.home / "_assets").mkdir(exist_ok=True)
        (self.home / "_assets" / "secret.json").write_text("{}", encoding="utf-8")
        for path in ("/b/demo/board.json", "/b/demo/board.inbox.jsonl", "/b/demo/board.lock.json", "/b/_server.json",
                     "/b/_assets/secret.json", "/b/_assets/..%2f_server.json", "/b/_assets/..%2f..%2fx.ttf", "/b/_assets/..%5c..%5cx.ttf",
                     "/b/_assets/.hidden.ttf", "/b/demo/board.lock.html", "/b/demo/bo%3Frd.html", "/b/demo/../../x.html",
                     "/b/demo/%2e%2e/%2e%2e/x.html", "/b/demo%2fboard.html", "/secret", "/"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_foreign_host_origin_and_site_are_refused(self):
        self.assertEqual(self.get("/b/demo/board.html", headers={"Host": "evil.example:%d" % self.srv.port})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Host": "127.0.0.1"})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        # another port on localhost is "same-site": cookies ignore ports, so this is the case that matters
        self.assertEqual(self.get("/b/demo/board.data.js", headers={"Sec-Fetch-Site": "same-site"})[0], 403)
        self.assertEqual(self.post("/api/demo/board/act", {"type": "ask", "text": "x", "at": {"pane": "map", "cur": 1, "total": 8}},
                                   headers={"Sec-Fetch-Site": "same-site"})[0], 403)
        self.assertEqual(self.get("/ping", cookie=False, headers={"Host": "evil.example"})[0], 403)

    def test_same_origin_and_localhost_are_accepted(self):
        me = "127.0.0.1:%d" % self.srv.port
        self.assertEqual(self.get("/b/demo/board.html", headers={"Origin": "http://" + me, "Sec-Fetch-Site": "same-origin"})[0], 200)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Host": "localhost:%d" % self.srv.port})[0], 200)

    def test_korean_project_and_topic(self):
        self.build(self.put("데모", "보드가-만들어지는-길"))
        st, _, _ = self.get("/b/" + urllib.parse.quote("데모/보드가-만들어지는-길.html"))
        self.assertEqual(st, 200)
        st, h, _ = self.get("/open/" + urllib.parse.quote("데모/보드가-만들어지는-길") + "?k=" + self.srv.token, cookie=False)
        self.assertEqual(st, 302)
        self.assertEqual(urllib.parse.unquote(h["Location"]), "/b/데모/보드가-만들어지는-길.html")
        self.assertTrue(h["Location"].isascii())


class Api(ServerCase):
    ACT = {"type": "ask", "text": "왜 data.js야?", "at": {"pane": "map", "cur": 6, "total": 8}}

    def files(self):
        return BoardFiles(self.board_json)

    def test_act_lands_in_inbox_and_user_log(self):
        st, _, body = self.post("/api/demo/board/act", self.ACT)
        self.assertEqual(st, 200, body)
        got = json.loads(body)
        self.assertEqual(got["listen"], "off")
        self.assertEqual(inbox.read_new(self.files())[0]["id"], got["id"])
        log = json.loads(self.get("/api/demo/board/user")[2])["log"]
        self.assertEqual([(a["id"], a["text"]) for a in log], [(got["id"], "왜 data.js야?")])

    def test_two_acts_keep_both_in_the_log(self):
        self.post("/api/demo/board/act", self.ACT)
        self.post("/api/demo/board/act", dict(self.ACT, text="second"))
        self.assertEqual(len(json.loads(self.get("/api/demo/board/user")[2])["log"]), 2)

    def test_act_reports_listening(self):
        inbox.set_listening(self.files(), "wait")
        self.assertEqual(json.loads(self.post("/api/demo/board/act", self.ACT)[2])["listen"], "on")

    def test_act_is_refused_without_cookie_from_other_origin_or_when_invalid(self):
        self.assertEqual(self.post("/api/demo/board/act", self.ACT, cookie=False)[0], 401)
        self.assertEqual(self.post("/api/demo/board/act", self.ACT, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/demo/board/act", self.ACT, headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.post("/api/demo/board/act", {"type": "ink"})[0], 400)
        self.assertEqual(self.post("/api/demo/board/act", self.ACT, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.post("/api/demo/board/act", {"type": "ask", "text": "x" * 70000, "at": self.ACT["at"]})[0], 413)
        self.assertEqual(self.post("/api/nope/board/act", self.ACT)[0], 404)
        self.assertEqual(self.post("/api/demo/board/nope", self.ACT)[0], 404)
        self.assertEqual(inbox.read_new(self.files()), [])

    def test_act_with_broken_json_is_bad_request(self):
        from helpers import request
        st, _, _ = request(self.srv, "POST", "/api/demo/board/act", body=b"{not json")
        self.assertEqual(st, 400)

    def test_user_defaults_to_empty(self):
        self.assertEqual(json.loads(self.get("/api/demo/board/user")[2]), {"v": 1, "log": [], "ink": []})
        self.assertEqual(self.get("/api/demo/board/user", cookie=False)[0], 401)

    def test_events_announce_listen_changes(self):
        with self.stream("/api/demo/board/events") as ev:
            self.assertEqual(ev.next("listen"), {"state": "off"})
            inbox.set_listening(self.files(), "wait")
            self.assertEqual(ev.next("listen", timeout=3), {"state": "on"})

    def test_events_announce_rebuild(self):
        with self.stream("/api/demo/board/events") as ev:
            first = ev.next("data")["mtime"]
            self.rebuild()
            self.assertGreater(ev.next("data", timeout=5)["mtime"], first)

    def test_events_need_the_cookie(self):
        self.assertEqual(self.get("/api/demo/board/events", cookie=False)[0], 401)


class Idle(TempHome):
    def test_shuts_down_when_idle_and_no_board_is_connected(self):
        srv = start(BoardServer(self.home, idle_seconds=0.3))
        srv.thread.join(3)
        self.assertFalse(srv.thread.is_alive())
        srv.server_close()

    def test_stays_up_while_a_board_is_connected(self):
        self.build(self.put())
        srv = start(BoardServer(self.home, idle_seconds=0.3))
        with stream(srv, "/api/demo/board/events") as ev:
            ev.next("listen")
            time.sleep(1.2)
            self.assertTrue(srv.thread.is_alive())
        srv.thread.join(4)
        self.assertFalse(srv.thread.is_alive(), "the server should stop once the board disconnects")
        srv.server_close()


class ReviewFixes(ServerCase):
    ACT = {"type": "ask", "text": "q", "at": {"pane": "map", "cur": 6, "total": 8}}

    def test_act_succeeds_even_when_the_user_file_cannot_be_written(self):
        from chalk import server as server_module
        real = server_module.write_user

        def broken(files, data):
            raise PermissionError("the file is open elsewhere")

        server_module.write_user = broken
        try:
            st, _, body = self.post("/api/demo/board/act", self.ACT)
        finally:
            server_module.write_user = real
        self.assertEqual(st, 200, body)
        self.assertEqual(len(inbox.read_new(BoardFiles(self.board_json))), 1)

    def test_starting_does_not_look_up_the_host_name(self):
        # http.server asks the system for this computer's full name when it binds. On macOS that
        # lookup can take longer than build is willing to wait for the server.
        import socket
        real = socket.getfqdn

        def slow(*args):
            raise AssertionError("the server must not call socket.getfqdn")

        socket.getfqdn = slow
        try:
            srv = BoardServer(self.home, watch_idle=False)
        finally:
            socket.getfqdn = real
        srv.closing.set()
        srv.server_close()

    def test_time_asleep_does_not_count_as_idle(self):
        srv = BoardServer(self.home, idle_seconds=7200)
        try:
            t0 = 1000.0
            self.assertFalse(srv.idle_tick(t0))
            self.assertFalse(srv.idle_tick(t0 + 1))
            # the computer slept for three hours between two looks
            self.assertFalse(srv.idle_tick(t0 + 1 + 3 * 3600))
            # awake and idle for the full time: now it may stop
            now = t0 + 1 + 3 * 3600
            stopped = False
            for _ in range(7300):
                now += 1
                if srv.idle_tick(now):
                    stopped = True
                    break
            self.assertTrue(stopped)
        finally:
            srv.closing.set()   # never served, so shutdown() would wait forever
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
