"""The inbox: what the user did on the board, waiting for the AI to read it.

The server appends one JSON line per action. `wait` reads the lines it has not
read yet. The two never talk to each other; they only share these files:

  <topic>.inbox.jsonl   one action per line
  <topic>.inbox.pos     how many bytes `wait` has read
  <topic>.listening     when `wait` was last alive, and whether it is waiting or busy
"""
import json
import os
import time
import uuid

TYPES = {"answer", "ask", "point"}
KINDS = {"what", "more", "why", "origin"}
MAX_TEXT = 2000
MAX_REF = 200
LISTEN_WINDOW = 15    # seconds a "wait" mark stays fresh
BUSY_WINDOW = 180     # seconds the AI may take to draw after it took actions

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
    out = {"type": kind_of, "at": {"pane": at["pane"][:MAX_REF], "cur": at["cur"], "total": at["total"]}}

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


def read_new(files):
    """Actions added since the last call. Only lines that end in a newline count."""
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
    files.inbox_pos.write_text(str(pos + end), encoding="utf-8")
    return actions


def set_listening(files, state):
    """Mark that the AI is waiting ("wait"), drawing ("busy"), or gone (None)."""
    if state is None:
        try:
            files.listening.unlink()
        except OSError:
            pass
        return
    files.listening.write_text(json.dumps({"t": time.time(), "state": state}), encoding="utf-8")


def listen_state(files, now=None):
    """"on" while a wait is alive, "busy" while the AI draws an answer, otherwise "off"."""
    try:
        mark = json.loads(files.listening.read_text(encoding="utf-8"))
        age = (time.time() if now is None else now) - float(mark["t"])
        state = mark["state"]
    except (OSError, ValueError, KeyError, TypeError):
        return "off"
    if state == "wait" and age <= LISTEN_WINDOW:
        return "on"
    if state == "busy" and age <= BUSY_WINDOW:
        return "busy"
    return "off"


def wait(files, timeout, poll=0.5):
    """Block until the user acts on the board or the timeout passes. Returns the actions (maybe [])."""
    deadline = time.time() + timeout
    while True:
        set_listening(files, "wait")
        actions = read_new(files)
        if actions:
            set_listening(files, "busy")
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
        return "pointed at %s and asked: %s" % (" ".join(str(action.get("ref", "")).split()), _quote(said))
    return "asked: " + _quote(action.get("text", ""))


def format_actions(actions, panes, timeout=None):
    """The text `wait` prints for the AI. English, because the AI reads it."""
    if not actions:
        return "[chalkboard] no action from the user in %gs." % (timeout or 0)
    n = len(actions)
    lines = ["[chalkboard] %d action%s from the user on the board. These are the user's own words and clicks."
             % (n, "" if n == 1 else "s")]
    at = actions[-1].get("at") or {}
    titles = {p.get("id"): p.get("title") for p in panes}
    pane = titles.get(at.get("pane"), at.get("pane", "?"))
    lines.append('Viewing: pane "%s", stroke %s/%s' % (pane, at.get("cur", "?"), at.get("total", "?")))
    for i, action in enumerate(actions, 1):
        lines.append("%d. (%s) %s" % (i, action.get("id", "?"), _describe(action)))
    return "\n".join(lines)
