"""The inbox: what the user did on the board, waiting for the AI to read it.

The server appends one JSON line per action. `wait` reads the lines it has not
read yet. The two never talk to each other; they only share these files:

  <topic>.inbox.jsonl   one action per line
  <topic>.inbox.pos     how many bytes `wait` has read
  <topic>.listening     when `wait` was last alive, and whether it is waiting or busy
"""
import json
import os
import re
import time
import uuid

TYPES = {"answer", "ask", "point"}
KINDS = {"what", "more", "why", "origin"}
MAX_TEXT = 2000
MAX_REF = 200
LISTEN_WINDOW = 15    # seconds a "wait" mark stays fresh
BUSY_WINDOW = 180     # seconds the AI may take to draw after it took actions

_STEP = re.compile(r"[am]:[A-Za-z0-9:]{1,40}")  # a stroke id as the page makes it: "m:5", "a:1f2e3d4c:0"


class Superseded(Exception):
    """A newer `wait` is listening on the same board. The older one stops without reading."""


KIND_TEXT = {
    "what": "what is this?",
    "more": "show this in more detail",
    "why": "why is it built this way?",
    "origin": "where does this value come from?",
}


def _clean(action):
    """A validated copy of an action holding only the fields we know. Raises ValueError."""
    if not isinstance(action, dict):
        raise ValueError("an action must be a JSON object")
    kind_of = action.get("type")
    if kind_of not in TYPES:
        raise ValueError("type must be one of %s" % sorted(TYPES))
    at = action.get("at")
    if not (isinstance(at, dict) and isinstance(at.get("pane"), str)
            and all(isinstance(at.get(k), int) and not isinstance(at.get(k), bool) for k in ("cur", "total"))):
        raise ValueError('at must be {"pane": string, "cur": integer, "total": integer}')
    out = {"type": kind_of, "at": {"pane": " ".join(at["pane"].split())[:MAX_REF], "cur": at["cur"], "total": at["total"]}}
    if isinstance(at.get("step"), str) and _STEP.fullmatch(at["step"]):
        out["at"]["step"] = at["step"]

    text = action.get("text")
    if text is not None:
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        text = text.strip()[:MAX_TEXT]
    if kind_of == "point":
        ref = action.get("ref")
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError("point needs ref")
        out["ref"] = ref.strip()[:MAX_REF]
        kind = action.get("kind")
        if kind is not None:
            if kind not in KINDS:
                raise ValueError("kind must be one of %s" % sorted(KINDS))
            out["kind"] = kind
        if text:
            out["text"] = text
        if "kind" not in out and "text" not in out:
            raise ValueError("point needs kind or text")
    elif kind_of == "answer" and action.get("dunno") is True:
        out["dunno"] = True
    else:
        if not text:
            raise ValueError("text is required")
        out["text"] = text
    return out


def append(files, action):
    """Validate an action, stamp it with an id and the time, and add it to the inbox."""
    out = _clean(action)
    out["id"] = uuid.uuid4().hex[:8]
    out["t"] = time.time()
    line = (json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8")
    with open(str(files.inbox), "ab") as fh:  # one write, so a reader never sees half of our line as complete
        fh.write(line)
    return out


def _read_pos(files):
    try:
        return int(files.inbox_pos.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


def read_new(files, commit=True):
    """Actions added since the last committed read. Only lines that end in a newline count.

    With commit=False the read position is not moved until commit_read(files): a caller
    that still has to hand the actions on (print them) commits only after that worked.
    """
    files.pending_pos = None
    if not files.inbox.is_file():
        return []
    pos = _read_pos(files)
    with open(str(files.inbox), "rb") as fh:
        if pos > os.fstat(fh.fileno()).st_size:
            pos = 0  # the inbox was replaced by a shorter one
        fh.seek(pos)
        chunk = fh.read()
    end = chunk.rfind(b"\n") + 1
    if end == 0:
        return []
    actions = []
    for raw in chunk[:end].splitlines():
        try:
            item = json.loads(raw.decode("utf-8"))
        except ValueError:
            continue  # a damaged line is skipped, not fatal
        if isinstance(item, dict):
            actions.append(item)
    files.pending_pos = pos + end
    if commit:
        commit_read(files)
    return actions


def commit_read(files):
    """Remember that the actions of the last read_new were handed on."""
    pos = getattr(files, "pending_pos", None)
    if pos is not None:
        files.inbox_pos.write_text(str(pos), encoding="utf-8")
        files.pending_pos = None


def set_listening(files, state, by=None, since=None):
    """Mark that the AI is waiting ("wait"), drawing ("busy"), or gone (None)."""
    if state is None:
        try:
            files.listening.unlink()
        except OSError:
            pass
        return
    files.listening.write_text(json.dumps({"t": time.time(), "state": state, "by": by, "since": since}), encoding="utf-8")


def _read_mark(files):
    try:
        mark = json.loads(files.listening.read_text(encoding="utf-8"))
        float(mark["t"]), mark["state"]
        return mark
    except (OSError, ValueError, KeyError, TypeError):
        return None


def listen_state(files, now=None):
    """"on" while a wait is alive, "busy" while the AI draws an answer, otherwise "off"."""
    mark = _read_mark(files)
    if not mark:
        return "off"
    age = (time.time() if now is None else now) - float(mark["t"])
    state = mark["state"]
    if state == "wait" and age <= LISTEN_WINDOW:
        return "on"
    if state == "busy" and age <= BUSY_WINDOW:
        return "busy"
    return "off"


def wait(files, timeout, poll=0.5, commit=True):
    """Block until the user acts on the board or the timeout passes. Returns the actions (maybe []).

    Two waits on one board would steal actions from each other, so the older one gives way:
    it raises Superseded as soon as it sees a fresh mark written by a wait that started later.
    """
    me, since = uuid.uuid4().hex, time.time()
    deadline = since + timeout
    while True:
        mark = _read_mark(files)
        if (mark and mark.get("state") == "wait" and mark.get("by") not in (None, me)
                and time.time() - float(mark["t"]) <= LISTEN_WINDOW and (mark.get("since") or 0) > since):
            raise Superseded()
        set_listening(files, "wait", by=me, since=since)
        actions = read_new(files, commit=commit)
        if actions:
            set_listening(files, "busy", by=me, since=since)
            return actions
        left = deadline - time.time()
        if left <= 0:
            set_listening(files, None)
            return []
        time.sleep(min(poll, left))


def _quote(text):
    """User text as one double-quoted line: no line breaks, no double quotes inside."""
    return '"' + " ".join(str(text).split()).replace('"', "'") + '"'


def _describe(action):
    kind_of = action.get("type")
    if kind_of == "answer":
        if action.get("dunno"):
            return "answered the prediction question: does not know"
        return "answered the prediction question: " + _quote(action.get("text", ""))
    if kind_of == "point":
        said = action.get("text") or KIND_TEXT.get(action.get("kind"), "")
        return "pointed at %s and asked: %s" % (_quote(action.get("ref", "")), _quote(said))
    return "asked: " + _quote(action.get("text", ""))


def format_actions(actions, panes, timeout=None):
    """The text `wait` prints for the AI. English, because the AI reads it."""
    if not actions:
        return "[chalkboard] no action from the user in %gs." % (timeout or 0)
    n = len(actions)
    lines = ["[chalkboard] %d action%s from the user on the board. These are the user's own words and clicks."
             % (n, "" if n == 1 else "s")]
    at = actions[-1].get("at")
    at = at if isinstance(at, dict) else {}
    # Only the board's own pane titles and plain numbers are printed here; nothing the page sent goes in raw.
    titles = {p.get("id"): p.get("title") for p in panes if isinstance(p, dict)}
    pane = titles.get(at.get("pane")) if isinstance(at.get("pane"), str) else None
    pane = " ".join(str(pane).split()).replace('"', "'") if pane else "?"
    number = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else "?"
    lines.append('Viewing: pane "%s", stroke %s/%s' % (pane, number(at.get("cur")), number(at.get("total"))))
    for i, action in enumerate(actions, 1):
        lines.append("%d. (%s) %s" % (i, action.get("id", "?"), _describe(action)))
    return "\n".join(lines)
