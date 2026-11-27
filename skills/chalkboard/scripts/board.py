#!/usr/bin/env python3
"""chalkboard: check a board JSON and build the board files a browser opens.

  board.py path  <project> <topic>     print the board JSON path, and whether it exists
  board.py build <board.json> [--root DIR] [--refresh] [--open]
  board.py stale <board.json> [--root DIR]   check whether the source files changed
  board.py open  <board.json>
  board.py wait  <board.json> [--timeout 540]   wait for what the user does on the board
  board.py serve [--port N] [--idle 7200] | --stop   run or stop the local board server

build writes <board>.html and <board>.data.js only when every check passes.
An open board picks up new strokes by itself when data.js changes.
"""
import argparse
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import webbrowser

from chalk import i18n, inbox, page, paths, server
from chalk.paths import BoardFiles

SKILL = Path(__file__).resolve().parent.parent
BOARDS = Path(os.environ.get("CHALKBOARD_HOME", str(Path.home() / "boards")))
FONTS = {
    "Gaegu-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/gaegu/Gaegu-Regular.ttf",
    "NanumPenScript-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/nanumpenscript/NanumPenScript-Regular.ttf",
}

COLS, ROWS, CW, CH = 6, 4, 220, 150
W, H = COLS * CW, ROWS * CH + 10
MAX_BOXES = 6
MAX_DRAW = 3
STATES = {"base", "new", "changed", "removed"}
ORIGINS = {"read", "run", "example", "guess"}
NOTE_KINDS = {"key", "term", "why", "fail", "warn", "info"}
MARKS = {"ring", "underline", "star"}
SRC_RE = re.compile(r"^(?P<file>[^:]+):(?P<line>\d+)(-\d+)?$")


# ---------- text width estimate ----------

def tw(s, size, mono=False):
    t = 0.0
    for ch in s:
        if ch == " ":
            t += 0.6 if mono else 0.32
        elif ord(ch) > 0x2E7F:
            t += 1.0 if mono else 0.92
        else:
            t += 0.6 if mono else 0.52
    return t * size


def wrap(s, size, width, mono=False):
    lines, cur = [], ""
    for word in s.split(" "):
        cand = (cur + " " + word).strip()
        if tw(cand, size, mono) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = word
        while tw(cur, size, mono) > width:
            cut = len(cur)
            while cut > 1 and tw(cur[:cut], size, mono) > width:
                cut -= 1
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        lines.append(cur)
    return lines


# ---------- shapes ----------

def clip(shape, tx, ty, margin=7):
    """The point where a line from the shape's center toward (tx, ty) meets its border."""
    cx, cy = shape["cx"], shape["cy"]
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    hw = shape["hw"] + margin
    hh = (shape.get("hb", shape["hh"]) if dy > 0 else shape["hh"]) + margin
    if shape["kind"] == "point":
        return cx, cy
    if shape["kind"] == "diamond":
        k = 1.0 / (abs(dx) / hw + abs(dy) / hh)
    else:
        k = min(hw / abs(dx) if dx else math.inf, hh / abs(dy) if dy else math.inf)
    return cx + dx * k, cy + dy * k


def nearest_on_rect(r, tx, ty):
    return min(max(tx, r["x"]), r["x"] + r["w"]), min(max(ty, r["y"]), r["y"] + r["h"])


def overlaps(a, b):
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"]
                or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])


def short_src(src):
    m = SRC_RE.match(src)
    if not m:
        return src
    parts = m.group("file").split("/")
    return "/".join(parts[-2:]) + src[len(m.group("file")):]


def fit(s, size, width):
    if tw(s, size, True) <= width:
        return s
    while s and tw(s + "…", size, True) > width:
        s = s[:-1]
    return s + "…"


# ---------- checks and layout ----------

class Builder:
    def __init__(self, board, root):
        self.b = board
        self.root = root
        self.errors, self.warns = [], []
        self.lang = board.get("lang", "ko")  # 1.0 boards have no lang; they are Korean
        self.t = i18n.load(self.lang)
        if i18n.pick(self.lang) != str(self.lang).lower().split("-")[0]:
            self.warn("board", f"there is no dictionary for lang \"{self.lang}\". The fixed words on the board will be English")
        self.shapes = {}      # id -> shape (where arrows attach)
        self.id_pane = {}
        self.placed = {}      # pane -> [(id, rect)]
        self.labels = {}      # pane -> [(id, rect)] arrow label areas
        self.count = {}       # pane -> running number
        self.boxes = {}       # pane -> number of boxes
        self.src_files = set()

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warns.append(f"{where}: {msg}")

    def check_src(self, where, e, required):
        src = e.get("src")
        if not src:
            if required and not e.get("guess"):
                self.err(where, "src (\"file:line\") is missing. If you could not confirm this in the code, set \"guess\": true")
            return
        m = SRC_RE.match(src)
        if not m:
            self.err(where, f"src \"{src}\" is not in the form \"path:line\"")
            return
        if e.get("state") == "removed":
            return
        f = self.root / m.group("file")
        if not f.is_file():
            self.err(where, f"src file not found: {m.group('file')} (root folder {self.root})")
            return
        with f.open("rb") as fh:
            n = sum(1 for _ in fh)
        if int(m.group("line")) > n:
            self.err(where, f"src line {m.group('line')} is past the end of the file ({n} lines)")
        self.src_files.add(m.group("file"))

    def grid(self, where, e, span_default=1):
        col, row, span = e.get("col"), e.get("row"), e.get("span", span_default)
        if not isinstance(col, (int, float)) or not isinstance(row, (int, float)):
            self.err(where, "col and row are required")
            return None
        return float(col), float(row), float(span)

    def place(self, where, pane, eid, rect):
        if rect["x"] < 0 or rect["y"] < 0 or rect["x"] + rect["w"] > W or rect["y"] + rect["h"] > H:
            self.err(where, f"it goes off the board (col 0-{COLS - 1}, row 0-{ROWS - 1}; move a tall item to a smaller row)")
        for oid, other in self.placed.setdefault(pane, []):
            if overlaps(rect, other):
                self.err(where, f"it overlaps \"{oid}\". Change col or row")
        self.placed[pane].append((eid, rect))

    def subs(self, where, e, width):
        """Text under a box: one line for the code name, one for the source. The source is never cut."""
        out = []
        code = e.get("code")
        if code:
            if tw(code, 12, True) > width:
                self.warn(where, f"code \"{code}\" is too long and will be cut (up to {int(width / 7.2)} characters). Write only the name")
            out.append(fit(code, 12, width))
        if e.get("src"):
            src = short_src(e["src"])
            if tw(src, 12, True) > width:
                src = src.split("/")[-1]
            out.append(src)
        elif e.get("guess"):
            out.append("(" + self.t["origin.guess"] + ")")
        return out

    def tether(self, where, e, rect):
        of = e.get("of")
        if not of:
            return None
        if of not in self.shapes:
            self.err(where, f"of \"{of}\" has not been drawn before this")
            return None
        t = self.shapes[of]
        x1, y1 = nearest_on_rect(rect, t["cx"], t["cy"])
        x2, y2 = clip(t, x1, y1, 2)
        return [round(v, 1) for v in (x1, y1, x2, y2)]

    def element(self, where, pane, e):
        typ = e.get("type")
        state = e.get("state", "base")
        if state not in STATES:
            self.err(where, f"state must be one of {sorted(STATES)}")
        out = {"type": typ, "state": state}

        if typ in ("ring", "mark"):
            how = "ring" if typ == "ring" else e.get("how", "ring")
            if how not in MARKS:
                self.err(where, f"how must be one of {sorted(MARKS)}")
            t = self.shapes.get(e.get("target"))
            if not t:
                self.err(where, f"target \"{e.get('target')}\" has not been drawn before this")
                return None
            if self.id_pane.get(e["target"]) != pane:
                self.err(where, "target is on a different pane")
            hw, hh = max(t["hw"], 46) + 14, max(t["hh"], 18) + 12
            out.update(type="mark", how=how, x=t["cx"] - hw, y=t["cy"] - hh, w=hw * 2, h=hh * 2, id=f"mark-{where}")
            return out

        eid = e.get("id")
        if not eid or not isinstance(eid, str):
            self.err(where, "id is missing")
            return None
        if eid in self.id_pane:
            self.err(where, f"id \"{eid}\" is used twice")
            return None
        where = f"{where} \"{eid}\""
        self.id_pane[eid] = pane
        self.id_step[eid] = self.cur_main
        self.count[pane] = self.count.get(pane, 0) + 1
        out.update(id=eid, n=self.count[pane])
        name = ""

        if typ == "zone":
            g = self.grid(where, e, 2)
            label, rows = e.get("label", ""), e.get("rows", 1)
            if not label:
                self.err(where, "label is missing")
            if not g or not isinstance(rows, (int, float)):
                self.err(where, "col, row, span and rows are required")
                return None
            col, row, span = g
            x, y, w, h = col * CW + 4, row * CH + 2, span * CW - 8, rows * CH - 4
            tech = e.get("tech", "")
            title_w = 34 + tw(label, 22) + (16 + tw(tech, 12, True) if tech else 0)
            if title_w > w - 16:
                self.err(where, "the zone title (label + tech) is wider than the zone. Shorten it or increase span")
            if x < 0 or y < 0 or x + w > W or y + h > H:
                self.err(where, "it goes off the board")
            self.check_src(where, e, required=True)
            sub = ""
            if e.get("src"):
                sub = short_src(e["src"])
            elif e.get("guess"):
                sub = "(" + self.t["origin.guess"] + ")"
            role = e.get("role", "")
            if role and tw(role, 17) > w - 28:
                self.err(where, f"role \"{role}\" is wider than the zone. Shorten it")
            band = {"x": x, "y": y, "w": min(w, max(title_w, tw(role, 17) + 12) + 16), "h": 54 if role else 32}
            self.zones = getattr(self, "zones", {})
            for zid, zband, _ in self.zones.get(pane, []):
                if overlaps(band, zband):
                    self.err(where, f"the zone title overlaps the title of zone \"{zid}\". Move the inner zone down by row 0.3")
            self.zones.setdefault(pane, []).append((eid, band, {"x": x, "y": y, "w": w, "h": h}))
            self.shapes[eid] = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            out.update(x=x, y=y, w=w, h=h, label=label, tech=tech, role=role, sub=sub, src=e.get("src", ""),
                       tx=round(x + 46 + tw(label, 22)))
            name = label

        elif typ in ("box", "fork"):
            g = self.grid(where, e)
            label = e.get("label", "")
            if not label:
                self.err(where, "label is missing")
            if not g:
                return None
            col, row, span = g
            if typ == "box":
                self.boxes[pane] = self.boxes.get(pane, 0) + 1
                if self.boxes[pane] > MAX_BOXES:
                    self.err(where, f"a pane holds up to {MAX_BOXES} boxes. Open a new pane that zooms into one box")
                x, y, w, h = col * CW + 20, row * CH + 16, span * CW - 40, 72
                lines = wrap(label, 24, w - 20)
                shape = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            else:
                w, h = 196, 100
                x, y = col * CW + (CW - w) / 2, row * CH + 4
                lines = wrap(label, 19, 122)
                shape = {"kind": "diamond", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            if len(lines) > 2:
                self.err(where, f"label \"{label}\" takes more than two lines. Shorten it or increase span")
            self.check_src(where, e, required=True)
            subs = self.subs(where, e, w + 30)
            below = 6 + 15 * len(subs) if subs else 0
            shape["hb"] = shape["hh"] + below  # an arrow that leaves downward starts below the source text
            self.shapes[eid] = shape
            self.place(where, pane, eid, {"x": x, "y": y, "w": w, "h": h + below})
            tech = e.get("tech", "")
            if tech and tw(tech, 11, True) > w - 26:
                self.warn(where, f"tech \"{tech}\" is too long. Write only the technology name and version")
                tech = fit(tech, 11, w - 26)
            out.update(x=x, y=y, w=w, h=h, lines=lines, subs=subs, src=e.get("src", ""), tech=tech)
            name = e.get("code") or label

        elif typ == "arrow":
            a, b = self.shapes.get(e.get("from")), self.shapes.get(e.get("to"))
            if not a or not b:
                self.err(where, "from/to has not been drawn before this (or earlier in the same step)")
                return None
            if e["from"] == e["to"]:
                self.err(where, "from and to are the same")
                return None
            if self.id_pane.get(e["from"]) != pane or self.id_pane.get(e["to"]) != pane:
                self.err(where, "from/to is on a different pane. Draw that box again on this pane with a new id")
            dx, dy = b["cx"] - a["cx"], b["cy"] - a["cy"]
            dist = math.hypot(dx, dy) or 1.0
            bend = float(e.get("bend", 0))
            px, py = (0.0, 1.0) if abs(dx) >= abs(dy) else (1.0, 0.0)
            cx = (a["cx"] + b["cx"]) / 2 + px * bend * 2
            cy = (a["cy"] + b["cy"]) / 2 + py * bend * 2
            x1, y1 = clip(a, cx, cy)
            x2, y2 = clip(b, cx, cy)
            mx, my = 0.25 * x1 + 0.5 * cx + 0.25 * x2, 0.25 * y1 + 0.5 * cy + 0.25 * y2
            label, code = e.get("label", ""), e.get("code", "")
            if e.get("guess"):
                code = (code + " (" + self.t["origin.guess"] + ")").strip()
            if not label and not code:
                self.err(where, "label (the name of what moves) or code is required")
            need = max(tw(label, 21) + 22, tw(code, 12, True)) + 12
            horiz = abs(dx) >= abs(dy)
            length = math.hypot(x2 - x1, y2 - y1)
            if horiz:
                if length < need:
                    self.err(where, f"the arrow is too short for its text (length {length:.0f}, needs {need:.0f}). Leave one column between the boxes or shorten the text")
                below = my > (y1 + y2) / 2 + 4
                ly = my + 26 if below else my - (26 if code else 10)
                lab = {"x": mx, "y": ly, "anchor": "middle"}
                rect = {"x": mx - need / 2, "y": ly - 20, "w": need, "h": 26 + (16 if code else 0)}
            else:
                if length < 34:
                    self.err(where, f"the arrow is too short (length {length:.0f})")
                lab = {"x": mx + 12, "y": my + (0 if code else 6), "anchor": "start"}
                rect = {"x": mx + 12, "y": my - 20, "w": need, "h": 26 + (16 if code else 0)}
            if rect["x"] < 0 or rect["y"] < 0 or rect["x"] + rect["w"] > W or rect["y"] + rect["h"] > H:
                self.err(where, "the arrow text goes off the board. Reduce bend or move the boxes")
            self.labels.setdefault(pane, []).append((eid, rect))
            self.shapes[eid] = {"kind": "point", "cx": mx, "cy": my, "hw": need / 2, "hh": 14}
            self.paths = getattr(self, "paths", {})
            self.paths.setdefault(pane, []).append((eid, e["from"], e["to"], (x1, y1, cx, cy, x2, y2)))
            self.check_src(where, e, required=False)
            out.update(x1=x1, y1=y1, x2=x2, y2=y2, cx=cx, cy=cy, label=label, code=code, lab=lab)
            name = label or code

        elif typ == "value":
            g = self.grid(where, e)
            lines = e.get("lines") or []
            origin = e.get("origin")
            if origin not in ORIGINS:
                self.err(where, "origin is required: read (read from code or test data) / run (got by running) / example (made up) / guess")
            elif origin in ("read", "run"):
                self.check_src(where, e, required=True)
            if not lines or not e.get("title"):
                self.err(where, "title and lines are required")
            if len(lines) > 8:
                self.err(where, "a value slip holds up to 8 lines. Keep only the fields that matter at this step")
            if not g:
                return None
            col, row, span = g
            x, y, w = col * CW + 14, row * CH + 12, span * CW - 28
            for ln in lines:
                if tw(ln, 13, True) > w - 22:
                    self.err(where, f"line \"{ln}\" is wider than the slip. Increase span or shorten the value (...)")
            sub = fit(short_src(e["src"]), 11, w - 20) if e.get("src") else ""
            h = 34 + 18 * len(lines) + (16 if sub else 0) + 8
            rect = {"x": x, "y": y, "w": w, "h": h}
            self.place(where, pane, eid, rect)
            self.shapes[eid] = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            out.update(x=x, y=y, w=w, h=h, title=e.get("title", ""), lines=lines, sub=sub,
                       src=e.get("src", ""), tag=self.t.get("origin." + str(origin), ""), tether=self.tether(where, e, rect))
            name = e.get("title", "")

        elif typ == "note":
            g = self.grid(where, e)
            kind = e.get("kind", "info")
            if kind not in NOTE_KINDS:
                self.err(where, f"kind must be one of {sorted(NOTE_KINDS)}")
            text = e.get("text", "")
            if not text:
                self.err(where, "text is missing")
            if not g:
                return None
            col, row, span = g
            x, y, w = col * CW + 14, row * CH + 12, span * CW - 28
            fs, pitch = (25, 31) if kind == "key" else (21, 26)
            lines = wrap(text, fs, w - 18)
            if len(lines) > 4:
                self.err(where, "the note takes more than four lines. Shorten it or increase span")
            self.check_src(where, e, required=False)
            head = 18 if kind != "info" else 0
            sub = fit(short_src(e["src"]), 11, w) if e.get("src") else ""
            h = head + pitch * len(lines) + (16 if sub else 0) + 8
            rect = {"x": x, "y": y, "w": w, "h": h}
            self.place(where, pane, eid, rect)
            self.shapes[eid] = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            self.notes = getattr(self, "notes", {})
            self.notes[pane] = self.notes.get(pane, 0) + 1
            out.update(x=x, y=y, w=w, h=h, kind=kind, lines=lines, sub=sub, src=e.get("src", ""),
                       fs=fs, pitch=pitch, head=self.t.get("note." + str(kind), ""), lw=[round(tw(ln, fs)) for ln in lines],
                       tether=self.tether(where, e, rect))
            name = text[:14]

        elif typ == "list":
            g = self.grid(where, e, 2)
            items = e.get("items") or []
            if not e.get("title") or not items:
                self.err(where, "title and items are required")
            if not g:
                return None
            col, row, span = g
            x, y, w = col * CW + 14, row * CH + 12, span * CW - 28
            rows = []
            for it in items:
                for i, ln in enumerate(wrap(str(it), 24, w - 40)):
                    rows.append({"t": ln, "first": i == 0})
            h = 52 + 32 * len(rows) + 8
            rect = {"x": x, "y": y, "w": w, "h": h}
            self.place(where, pane, eid, rect)
            self.shapes[eid] = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            out.update(x=x, y=y, w=w, h=h, title=e.get("title", ""), rows=rows)
            name = e.get("title", "")

        else:
            self.err(where, f"there is no type \"{typ}\". Use box / arrow / value / fork / note / list / zone / mark")
            return None

        out["name"] = name if len(name) <= 24 else name[:23] + "…"
        return out

    def run(self):
        b = self.b
        if not b.get("title"):
            self.err("board", "title is missing")
        panes = b.get("panes") or []
        pane_ids = [p.get("id") for p in panes]
        if not panes or len(set(pane_ids)) != len(pane_ids) or not all(p.get("title") for p in panes):
            self.err("board", "panes must be a list where each pane has its own id and a title")
        by_id = {p.get("id"): p for p in panes}

        def root_of(pid):
            """The top pane a question pane hangs under ("" for a top pane, None when `of` is wrong)."""
            seen, cur = {pid}, by_id[pid].get("of") or ""
            while cur:
                if cur in seen or cur not in by_id:
                    return None
                seen.add(cur)
                above = by_id[cur].get("of") or ""
                if not above:
                    return cur
                cur = above
            return ""

        pane_root = {}
        for p in panes:
            pane_root[p.get("id")] = root_of(p.get("id")) if p.get("id") in by_id else ""
            if pane_root[p.get("id")] is None:
                self.err(f"pane \"{p.get('id')}\"", f"of \"{p.get('of')}\" must be the id of another pane (the pane the question came from), and panes must not point at each other")
        self.id_step, self.cur_main = {}, None
        steps_out = []
        for i, s in enumerate(b.get("steps") or [], 1):
            self.cur_main = i - 1
            o = self.one_step(f"step {i}", s, pane_ids)
            if o:
                steps_out.append(o)
        self.cur_main = None
        answers_out = []
        for k, a in enumerate(b.get("answers") or [], 1):
            q = (a.get("q") or "").strip()
            if not q:
                self.err(f"answer {k}", "q (what the user asked) is missing")
            if a.get("about") and a["about"] not in self.id_step:
                self.err(f"answer {k}", f"about \"{a['about']}\" has never been drawn")
            refs, asteps = set(), []
            for j, st in enumerate(a.get("steps") or [], 1):
                for e in st.get("draw") or []:
                    refs.update(e.get(key) for key in ("from", "to", "of", "target") if e.get(key))
                o = self.one_step(f"answer {k}-step {j}", st, pane_ids)
                if o:
                    o["ask"] = ""
                    asteps.append(o)
            if not asteps and not self.errors:
                self.err(f"answer {k}", "steps is empty. An answer must be drawn on the board")
            cands = [self.id_step[r] for r in [a.get("about"), *sorted(refs)] if self.id_step.get(r) is not None]
            # "re" only links the answer to the user's action. It must not move an answer the user already saw.
            body = {k: v for k, v in a.items() if k != "re"}
            key = hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
            answers_out.append({"key": key, "q": q, "re": str(a.get("re") or ""),
                                "anchor": max(cands) if cands else len(steps_out) - 1, "steps": asteps})
        self.answers_out = answers_out
        self.finish_checks(b, panes, steps_out)
        return {"title": b.get("title", ""), "lang": self.lang, "project": b.get("project", ""), "topic": b.get("topic", ""),
                "panes": [{"id": p.get("id"), "title": p.get("title"), "of": pane_root.get(p.get("id")) or ""} for p in panes], "steps": steps_out,
                "answers": answers_out, "size": [W, H]}

    def one_step(self, where, s, pane_ids):
            pane = s.get("pane")
            if pane not in pane_ids:
                self.err(where, f"pane \"{pane}\" is not in panes")
                return None
            say = (s.get("say") or "").strip()
            if not say:
                self.err(where, "say (the caption) is missing")
            sentences = [x for x in re.split(r"(?<=[.?!])\s+", say) if x]
            if len(sentences) > 2:
                self.warn(where, f"the caption has {len(sentences)} sentences. Keep it to two per step")
            for sen in sentences:
                # Wide scripts (Korean, Japanese, Chinese) say more per character, so their limit is lower.
                wide = sum(1 for ch in sen if ord(ch) > 0x2E7F)
                if len(sen) > (70 if wide * 2 > len(sen) else 110):
                    self.warn(where, f"long sentence ({len(sen)} characters): \"{sen[:30]}...\"")
            draw = s.get("draw") or []
            if len(draw) > MAX_DRAW:
                self.err(where, f"this step draws {len(draw)} items. The limit is {MAX_DRAW}. Split the step")
            els = []
            for j, e in enumerate(draw, 1):
                o = self.element(f"{where}-{j}", pane, e)
                if o:
                    o["ref"] = f"[{self.t['ref.board']} {pane_ids.index(pane) + 1}-{o['n']} {o['name']}]" if "n" in o else ""
                    els.append(o)
            return {"pane": pane, "say": say, "ask": s.get("ask", ""), "draw": els}

    def finish_checks(self, b, panes, steps_out):
        if not steps_out and not self.errors:
            self.err("board", "steps is empty")
        for pane, labs in self.labels.items():
            for lid, lrect in labs:
                for oid, rect in self.placed.get(pane, []):
                    if overlaps(lrect, rect):
                        self.warn(f"arrow \"{lid}\"", f"its text may overlap \"{oid}\". Add bend or move it")
        for pane, labs in self.labels.items():
            for i, (aid, ar) in enumerate(labs):
                for bid, br in labs[i + 1:]:
                    if overlaps(ar, br):
                        self.warn(f"arrow \"{aid}\"", f"its text may overlap the text of arrow \"{bid}\". Add bend or shorten the text")
        for pane, zs in getattr(self, "zones", {}).items():
            for zid, band, zrect in zs:
                for oid, r in self.placed.get(pane, []):
                    if overlaps(band, r):
                        self.err(f"zone \"{zid}\"", f"\"{oid}\" overlaps the zone title. Move \"{oid}\" to a larger row (zone row + 0.4 when the zone has a role)")
                    elif overlaps(zrect, r) and not (zrect["x"] <= r["x"] and r["x"] + r["w"] <= zrect["x"] + zrect["w"]
                                                    and zrect["y"] <= r["y"] and r["y"] + r["h"] <= zrect["y"] + zrect["h"]):
                        self.warn(f"zone \"{zid}\"", f"\"{oid}\" crosses the zone border. Put it fully inside or fully outside")
        for pane, n in self.boxes.items():
            if n >= 3 and not getattr(self, "notes", {}).get(pane):
                self.warn(f"pane \"{pane}\"", "three or more boxes and no note. Write the key point, terms, reasons and warnings as notes")
        for pane, paths in getattr(self, "paths", {}).items():
            for aid, a_from, a_to, (x1, y1, cx, cy, x2, y2) in paths:
                hitset = set()
                for k in range(1, 20):
                    t = k / 20
                    qx = (1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2
                    qy = (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2
                    for oid, r in self.placed.get(pane, []):
                        if oid not in (a_from, a_to) and r["x"] < qx < r["x"] + r["w"] and r["y"] < qy < r["y"] + r["h"]:
                            hitset.add(oid)
                for oid in sorted(hitset):
                    self.warn(f"arrow \"{aid}\"", f"its line passes over \"{oid}\". Change bend or move it")


# ---------- stale check ----------

def sha(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def find_stale(lock, root):
    stale = []
    for f, old in lock.get("files", {}).items():
        p = root / f
        if not p.is_file() or sha(p) != old:
            stale.append(f)
    return sorted(stale)


def load_lock(path):
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"files": {}}


def git_root(start):
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()
        return Path(out)
    except Exception:
        return None


def pick_root(arg, board_json):
    """Root folder for source files: --root > git top level of the current folder > the folder of the last build."""
    if arg:
        return Path(arg).resolve()
    here = git_root(Path.cwd())
    if here:
        return here
    last = load_lock(board_json.with_suffix(".lock.json")).get("root")
    if last and Path(last).is_dir():
        return Path(last)
    sys.exit("Cannot tell the project root. Run this from the project folder or pass --root.")


# ---------- commands ----------

def ensure_fonts():
    if os.environ.get("CHALKBOARD_OFFLINE"):
        return
    dest = BOARDS / "_assets"
    dest.mkdir(parents=True, exist_ok=True)
    for name, url in FONTS.items():
        f = dest / name
        if f.is_file() and f.stat().st_size > 100_000:
            continue
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                f.write_bytes(r.read())
            print(f"font downloaded: {f}")
        except Exception as ex:  # without the fonts the board still opens with default fonts
            print(f"warning - could not download font {name} ({ex}). The board will use a default font.")


def cmd_path(a):
    slug = re.sub(r"[\\/:*?\"<>|\s]+", "-", a.topic.strip()).strip("-")
    p = BOARDS / a.project / f"{slug}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    print(p)
    print("exists: continue this board (run stale first)" if p.is_file() else "new board")


def cmd_build(a):
    src = Path(a.board).expanduser().resolve()
    try:
        board = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as ex:
        sys.exit(f"JSON syntax error: {ex}")
    root = pick_root(a.root, src)
    bld = Builder(board, root)
    data = bld.run()
    for w in bld.warns:
        print("warning -", w)
    if bld.errors:
        for e in bld.errors:
            print("error -", e)
        sys.exit(f"{len(bld.errors)} error(s). No board files were written.")

    lock_path = src.with_suffix(".lock.json")
    lock = load_lock(lock_path)
    stale = [] if a.refresh else [f for f in find_stale(lock, root) if f in bld.src_files]
    files = {} if a.refresh else {f: h for f, h in lock["files"].items() if f in bld.src_files}
    for f in sorted(bld.src_files):
        if f not in files:
            files[f] = sha(root / f)
    lock_path.write_text(json.dumps({"root": str(root), "files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in data["steps"] + [st for a in data["answers"] for st in a["steps"]]:
        for e in s["draw"]:
            m = SRC_RE.match(e.get("src") or "")
            e["stale"] = bool(m and m.group("file") in stale)
    data["stale"] = stale
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    data_js = '{"rev":"%s",%s' % (hashlib.sha1(body.encode()).hexdigest()[:10], body[1:])
    src.with_suffix(".data.js").write_text(f"window.__chalk({data_js});\n", encoding="utf-8")
    html = src.with_suffix(".html")
    html.write_text(page.assemble(data["lang"]), encoding="utf-8")
    ensure_fonts()
    n_ask = sum(1 for s in data["steps"] if s["ask"])
    print(f"board built: {html}")
    n_ans = sum(len(a["steps"]) for a in data["answers"])
    print(f"{len(data['panes'])} pane(s), {len(data['steps'])} step(s), {n_ask} question(s), {len(data['answers'])} answer(s) ({n_ans} step(s)), {len(files)} source file(s)")
    if stale:
        print("stale (source files changed; marked on the board): " + ", ".join(stale))
        print("Read those files again, fix the steps, then run build --refresh.")
    info = live_server(src)
    if info:
        print(f"interactive: {server.board_url(info, BoardFiles(src))} (to open it in a browser: board.py open <board.json>)")
    else:
        print("interactive: off (read-only file board)")
    if a.open:
        open_board(html, info)


def live_server(board_json):
    """The local server's info when this board can be served by it, else None. Starts the server if needed."""
    if os.environ.get("CHALKBOARD_NO_SERVER"):
        return None
    files = BoardFiles(board_json)
    found = BoardFiles.find(paths.home(), files.project, files.topic)
    if not found or found.json != files.json.resolve():
        return None  # only boards under the boards folder are served
    return server.ensure_running(paths.home())


def cmd_stale(a):
    src = Path(a.board).expanduser().resolve()
    lock = load_lock(src.with_suffix(".lock.json"))
    root = pick_root(a.root, src)
    stale = find_stale(lock, root)
    if not lock["files"]:
        print("no source record (this board has not been built yet).")
    elif stale:
        print("changed source files:")
        for f in stale:
            print(" -", f)
    else:
        print(f"all {len(lock['files'])} source file(s) are unchanged.")


def open_board(html, info=None):
    """Open the board in the browser: through the server when it runs, else as a file."""
    html = Path(html)
    try:
        if info:
            webbrowser.open(server.open_url(info, BoardFiles(html.with_suffix(".json"))))
            print(f"opened in the browser: {server.board_url(info, BoardFiles(html.with_suffix('.json')))}")
            return
        if sys.platform == "win32":
            os.startfile(str(html))
        elif shutil.which("wslpath"):
            win = subprocess.run(["wslpath", "-w", str(html)], capture_output=True, text=True).stdout.strip()
            subprocess.run(["explorer.exe", win])
        elif platform.system() == "Darwin":
            subprocess.run(["open", str(html)])
        else:
            subprocess.run(["xdg-open", str(html)])
        print(f"opened in the browser: {html}")
    except Exception as ex:
        print(f"could not open the browser ({ex}). Open it yourself: {html}")


def cmd_open(a):
    src = Path(a.board).expanduser().resolve().with_suffix(".json")
    html = src.with_suffix(".html")
    if not html.is_file():
        sys.exit("There is no board file. Run build first.")
    open_board(html, live_server(src))


def cmd_serve(a):
    if a.stop:
        print("server stopped." if server.stop(paths.home()) else "no server was running.")
        return
    server.serve(paths.home(), a.port, a.idle)


def cmd_wait(a):
    src = Path(a.board).expanduser().resolve()
    try:
        panes = json.loads(src.read_text(encoding="utf-8")).get("panes") or []
    except (OSError, ValueError) as ex:
        sys.exit(f"Cannot read the board JSON: {ex}")
    files = BoardFiles(src)
    try:
        actions = inbox.wait(files, a.timeout, commit=False)
    except inbox.Superseded:
        print("[chalkboard] a newer wait took over this board. This one stopped and read nothing.")
        return
    print(inbox.format_actions(actions, panes, timeout=a.timeout))
    sys.stdout.flush()
    inbox.commit_read(files)  # only now: an action is never dropped between reading it and printing it


def main():
    if sys.platform == "win32":  # a tool reading our pipe as cp949 would garble or choke on non-ASCII text
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("path"); p.add_argument("project"); p.add_argument("topic"); p.set_defaults(fn=cmd_path)
    p = sub.add_parser("build"); p.add_argument("board"); p.add_argument("--root")
    p.add_argument("--refresh", action="store_true", help="record the source files as they are now")
    p.add_argument("--open", action="store_true"); p.set_defaults(fn=cmd_build)
    p = sub.add_parser("stale"); p.add_argument("board"); p.add_argument("--root"); p.set_defaults(fn=cmd_stale)
    p = sub.add_parser("open"); p.add_argument("board"); p.set_defaults(fn=cmd_open)
    p = sub.add_parser("wait"); p.add_argument("board")
    p.add_argument("--timeout", type=float, default=540, help="seconds to wait before giving up"); p.set_defaults(fn=cmd_wait)
    p = sub.add_parser("serve"); p.add_argument("--port", type=int, default=0)
    p.add_argument("--idle", type=float, default=7200, help="seconds without a request or an open board before the server stops")
    p.add_argument("--stop", action="store_true"); p.set_defaults(fn=cmd_serve)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
