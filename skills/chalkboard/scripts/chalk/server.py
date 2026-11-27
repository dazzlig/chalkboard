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
import atexit
import hmac
import http.client
import http.cookies
import http.server
import json
import os
import secrets
import select
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

from . import inbox
from .paths import BoardFiles

INFO = "_server.json"     # in the boards folder: {"port", "pid", "token"} of the running server
MAX_ACT = 64 * 1024      # bytes of one action
DRAIN = 1024 * 1024      # how much of an oversize body we still read, so the client can hear our answer
POLL = 0.5               # seconds between looks at a board's files for the event stream
KEEPALIVE = 15           # seconds between comment lines that keep an idle stream open

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".ttf": "font/ttf",
    ".json": "application/json; charset=utf-8",
}


class BoardServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind a port that is in use. We must get an error instead.
    allow_reuse_address = os.name != "nt"

    def __init__(self, home, port=0, token=None, idle_seconds=7200, watch_idle=True):
        super().__init__(("127.0.0.1", port), Handler)
        self.home = Path(home).resolve()
        self.port = self.server_address[1]
        self.token = token or secrets.token_urlsafe(24)
        self.cookie_name = "chalk_%d" % self.port
        self.idle_seconds = idle_seconds
        self.last_request = time.time()
        self.clients = 0              # open event streams
        self.lock = threading.Lock()  # guards clients and writes to user files
        self.closing = threading.Event()
        self._idle_step = min(1.0, max(0.05, self.idle_seconds / 3.0))
        self._idle, self._tick_at, self._seen_request = 0.0, None, self.last_request
        if watch_idle:
            threading.Thread(target=self._stop_when_idle, daemon=True).start()

    def server_bind(self):
        # http.server would ask the system for this computer's full name here (socket.getfqdn).
        # On macOS that lookup can take many seconds, longer than build waits for the server. We do not need the name.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def idle_tick(self, now):
        """One look at the idle clock. True when the server has been awake and idle for idle_seconds.

        Only time between two looks counts, and a gap much longer than the step means the computer
        slept: that gap is not idle time. So a board left open over a long sleep can reconnect on wake.
        """
        gap = 0.0 if self._tick_at is None else max(0.0, now - self._tick_at)
        self._tick_at = now
        if self.clients > 0 or self.last_request != self._seen_request:
            self._seen_request = self.last_request
            self._idle = 0.0
            return False
        self._idle += min(gap, self._idle_step * 3)
        return self._idle > self.idle_seconds

    def _stop_when_idle(self):
        """Stop the server after idle_seconds without a request, unless a board is still connected."""
        while not self.closing.wait(self._idle_step):
            if self.idle_tick(time.time()):
                self.shutdown()
                return

    def shutdown(self):
        self.closing.set()
        super().shutdown()


def read_user(files):
    """A board's user file: what the user did there. A missing or damaged file reads as empty."""
    try:
        data = json.loads(files.user.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("log"), list):
            data.setdefault("v", 1)
            data.setdefault("ink", [])
            return data
    except (OSError, ValueError):
        pass
    return {"v": 1, "log": [], "ink": []}


def write_user(files, data):
    tmp = files.user.with_name(files.user.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(str(tmp), str(files.user))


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
        if len(parts) == 4 and parts[0] == "api":
            files = BoardFiles.find(srv.home, parts[1], parts[2])
            if files and parts[3] == "user":
                with srv.lock:
                    data = read_user(files)
                return self.reply_json(data)
            if files and parts[3] == "events" and self.command == "GET":
                return self.get_events(files)
        self.refuse(404)

    do_HEAD = do_GET

    def get_events(self, files):
        """A server-sent event stream: tells the board when its content or the listening state changes."""
        srv = self.server
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        with srv.lock:
            srv.clients += 1
        try:
            seen, last_write = {}, time.time()
            while not srv.closing.is_set():
                try:
                    mtime = files.data_js.stat().st_mtime
                except OSError:
                    mtime = 0
                now = {"data": {"mtime": mtime}, "listen": {"state": inbox.listen_state(files)}}
                out = "".join("event: %s\ndata: %s\n\n" % (k, json.dumps(v)) for k, v in now.items() if seen.get(k) != v)
                seen = now
                if not out and time.time() - last_write > KEEPALIVE:
                    out = ": keep\n\n"
                if out:
                    self.wfile.write(out.encode("utf-8"))
                    self.wfile.flush()
                    last_write = time.time()
                # Sleep until the next look, but notice at once when the board closes its end.
                if select.select([self.connection], [], [], POLL)[0] and not self.connection.recv(1, socket.MSG_PEEK):
                    break
        except OSError:
            pass  # the board went away
        finally:
            with srv.lock:
                srv.clients -= 1
            srv.last_request = time.time()  # the idle clock starts when the last board leaves

    # ---------- POST ----------

    def do_POST(self):
        srv = self.server
        srv.last_request = time.time()
        # Read the body before any refusal. Closing a socket with unread data resets the
        # connection, and the client would then never see our status code.
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        body = self.rfile.read(min(length, DRAIN)) if length > 0 else b""
        if not self.trusted():
            return
        try:
            parts, _ = self.route()
        except UnicodeDecodeError:
            return self.refuse(404)
        if not self.has_cookie():
            return self.refuse(401)
        files = BoardFiles.find(srv.home, parts[1], parts[2]) if len(parts) == 4 and parts[0] == "api" else None
        if not files or parts[3] != "act":
            return self.refuse(404)
        if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
            return self.refuse(415)
        if length < 0:
            return self.refuse(411)
        if length > MAX_ACT:
            return self.refuse(413)
        try:
            action = inbox.append(files, json.loads(body.decode("utf-8")))
        except ValueError:  # bad JSON, bad UTF-8, or an action that fails the checks
            return self.refuse(400)
        # The action is in the inbox now, so the AI will get it. The log for the notes drawer is second:
        # if its file cannot be replaced right now (Windows, while something reads it), the send still succeeded.
        with srv.lock:
            try:
                data = read_user(files)
                data["log"].append(action)
                write_user(files, data)
            except OSError:
                pass
        self.reply_json({"id": action["id"], "listen": inbox.listen_state(files)})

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


# ---------- starting and finding the server ----------

_BOARD_PY = Path(__file__).resolve().parent.parent / "board.py"
_started = []
atexit.register(lambda: [child.poll() for child in _started])  # reap the ones that already ended
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never send localhost through a proxy


def _load_info(home):
    try:
        info = json.loads((Path(home) / INFO).read_text(encoding="utf-8"))
        if isinstance(info.get("port"), int) and isinstance(info.get("pid"), int) and isinstance(info.get("token"), str):
            return info
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _alive(info):
    """True when the port in info answers /ping as the same process. Another program on that port is not us."""
    try:
        with _DIRECT.open("http://127.0.0.1:%d/ping" % info["port"], timeout=1) as r:
            return json.loads(r.read().decode("utf-8")).get("pid") == info["pid"]
    except (OSError, ValueError, AttributeError, http.client.HTTPException):  # not there, or not an HTTP server at all
        return False


def preferred_port(home):
    """A port that stays the same for a boards folder, so a board's address (and what the browser
    remembers for it: the stroke you were on, where answers sit) survives a server restart."""
    return 20000 + zlib.crc32(str(Path(home).resolve()).lower().encode("utf-8")) % 20000


def _forget(home):
    try:
        (Path(home) / INFO).unlink()
    except OSError:
        pass


def read_info(home):
    """The running server for this boards folder, or None. A record of a dead server is removed."""
    info = _load_info(home)
    if info and _alive(info):
        return info
    _forget(home)
    return None


def serve(home, port=0, idle_seconds=7200):
    """Run the server until it is idle or stopped. Writes the info file while it runs."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    if read_info(home):
        return  # one is already running for this folder
    try:
        srv = BoardServer(home, port or preferred_port(home), idle_seconds=idle_seconds)
    except OSError:
        if port:
            raise
        srv = BoardServer(home, 0, idle_seconds=idle_seconds)  # the usual port is taken: any free one
    info_path = home / INFO
    tmp = info_path.with_name(INFO + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps({"port": srv.port, "pid": os.getpid(), "token": srv.token}), encoding="utf-8")
    if os.name == "posix":
        os.chmod(str(tmp), 0o600)
    os.replace(str(tmp), str(info_path))
    try:
        srv.serve_forever(poll_interval=0.2)
    finally:
        mine = _load_info(home)
        if mine and mine["pid"] == os.getpid():
            _forget(home)
        srv.server_close()


def ensure_running(home, wait_seconds=8):
    """The running server's info, starting a detached server first when there is none. None if it cannot start."""
    home = Path(home)
    info = read_info(home)
    if info:
        return info
    env = dict(os.environ, CHALKBOARD_HOME=str(home))
    home.mkdir(parents=True, exist_ok=True)
    # cwd: the server must not sit in the project folder build ran in, or that folder cannot be renamed or removed.
    kwargs = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": env,
              "close_fds": True, "cwd": str(home)}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        # The server outlives us on purpose. Keeping the handle stops Python from warning that a child is still running.
        _started.append(subprocess.Popen([sys.executable, str(_BOARD_PY), "serve"], **kwargs))
    except OSError:
        return None
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        info = _load_info(home)  # do not remove the file here: the new server may be a moment from answering
        if info and _alive(info):
            return info
        time.sleep(0.1)
    return None


def stop(home, wait_seconds=3):
    """Stop the server of this boards folder. True when one was running."""
    info = read_info(home)
    if not info:
        return False
    try:
        os.kill(info["pid"], signal.SIGTERM)
    except OSError:
        pass
    deadline = time.time() + wait_seconds
    while time.time() < deadline and _alive(info):
        time.sleep(0.1)
    _forget(home)
    return True


def board_url(info, files):
    """The board's address without the token. It only opens in a browser that already has the cookie."""
    return "http://127.0.0.1:%d/b/%s/%s.html" % (info["port"], urllib.parse.quote(files.project), urllib.parse.quote(files.topic))


def open_url(info, files):
    """The address that signs a browser in and then shows the board. It carries the token: do not print it."""
    return "http://127.0.0.1:%d/open/%s/%s?k=%s" % (
        info["port"], urllib.parse.quote(files.project), urllib.parse.quote(files.topic), urllib.parse.quote(info["token"]))
