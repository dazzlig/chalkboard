import json
import unittest
import urllib.parse

from helpers import ServerCase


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
                     "/b/_assets/secret.json", "/b/_assets/..%2f_server.json", "/b/demo/../../x.html",
                     "/b/demo/%2e%2e/%2e%2e/x.html", "/b/demo%2fboard.html", "/secret", "/"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_foreign_host_origin_and_site_are_refused(self):
        self.assertEqual(self.get("/b/demo/board.html", headers={"Host": "evil.example:%d" % self.srv.port})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Host": "127.0.0.1"})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.get("/b/demo/board.html", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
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


if __name__ == "__main__":
    unittest.main()
