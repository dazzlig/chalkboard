"""The local board server.

It serves built boards from the boards folder to a browser on this computer and
writes what the user does on a board into that board's inbox file.

What a request must pass, in order:
  1. Host is this server's own address (stops DNS rebinding).
  2. Origin, when present, is this server's own origin.
  3. Sec-Fetch-Site, when present, is same-origin or none.
  4. Everything except /ping and /open carries the session cookie.
The cookie is HttpOnly and SameSite=Strict, so a page on another site can
neither read a board through us nor post an action to us.
"""
import hmac
import http.cookies
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
from pathlib import Path

from .paths import BoardFiles

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".ttf": "font/ttf",
    ".json": "application/json; charset=utf-8",
}


class BoardServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, home, port=0, token=None, idle_seconds=7200):
        super().__init__(("127.0.0.1", port), Handler)
        self.home = Path(home).resolve()
        self.port = self.server_address[1]
        self.token = token or secrets.token_urlsafe(24)
        self.cookie_name = "chalk_%d" % self.port
        self.idle_seconds = idle_seconds
        self.last_request = time.time()
        self.clients = 0              # open event streams
        self.lock = threading.Lock()  # guards clients and writes to user files


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "chalkboard"
    sys_version = ""

    def log_message(self, *args):  # stay quiet; nothing reads our stderr
        pass

    # ---------- replies ----------

    def reply(self, status, body=b"", ctype="text/plain; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def reply_json(self, obj, status=200):
        self.reply(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), TYPES[".json"])

    def refuse(self, status):
        self.reply(status, http.server.BaseHTTPRequestHandler.responses.get(status, ("",))[0].encode("ascii"))

    def reply_file(self, path):
        try:
            body = path.read_bytes()
        except OSError:
            return self.refuse(404)
        self.reply(200, body, TYPES.get(path.suffix, "application/octet-stream"))

    # ---------- checks ----------

    def trusted(self):
        """Checks 1-3. Replies 403 and returns False when the request is not from our own page."""
        srv = self.server
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        site = self.headers.get("Sec-Fetch-Site")
        ok = (host in ("127.0.0.1:%d" % srv.port, "localhost:%d" % srv.port)
              and (origin is None or origin == "http://" + host)
              and (not site or site in ("same-origin", "none")))
        if not ok:
            self.refuse(403)
        return ok

    def has_cookie(self):
        try:
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            return False
        morsel = jar.get(self.server.cookie_name)
        return bool(morsel) and hmac.compare_digest(morsel.value.encode("utf-8"), self.server.token.encode("utf-8"))

    def route(self):
        """(path segments, query). Segments are split first and decoded after, so %2F never adds a segment."""
        url = urllib.parse.urlsplit(self.path)
        parts = [urllib.parse.unquote(p, errors="strict") for p in url.path.split("/") if p]
        return parts, urllib.parse.parse_qs(url.query)

    # ---------- GET ----------

    def do_GET(self):
        srv = self.server
        srv.last_request = time.time()
        if not self.trusted():
            return
        try:
            parts, query = self.route()
        except UnicodeDecodeError:
            return self.refuse(404)

        if parts == ["ping"]:
            return self.reply_json({"ok": True, "pid": os.getpid()})

        if len(parts) == 3 and parts[0] == "open":
            given = (query.get("k") or [""])[0]
            if not hmac.compare_digest(given.encode("utf-8"), srv.token.encode("utf-8")):
                return self.refuse(401)
            files = BoardFiles.find(srv.home, parts[1], parts[2])
            if not files:
                return self.refuse(404)
            where = "/b/%s/%s.html" % (urllib.parse.quote(files.project), urllib.parse.quote(files.topic))
            cookie = "%s=%s; HttpOnly; SameSite=Strict; Path=/" % (srv.cookie_name, srv.token)
            return self.reply(302, headers={"Location": where, "Set-Cookie": cookie})

        if parts and parts[0] in ("b", "api") and not self.has_cookie():
            return self.refuse(401)

        if len(parts) == 3 and parts[0] == "b":
            return self.get_static(parts[1], parts[2])
        self.refuse(404)

    do_HEAD = do_GET

    def get_static(self, folder, name):
        srv = self.server
        if folder == "_assets":
            if name.endswith(".ttf") and not any(c in name for c in "/\\\0") and not name.startswith("."):
                return self.reply_file(srv.home / "_assets" / name)
            return self.refuse(404)
        for suffix, attr in ((".data.js", "data_js"), (".html", "html")):
            if name.endswith(suffix):
                files = BoardFiles.find(srv.home, folder, name[:-len(suffix)])
                if files:
                    return self.reply_file(getattr(files, attr))
                break
        self.refuse(404)
