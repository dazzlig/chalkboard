#!/usr/bin/env python3
"""chalkboard: 보드 JSON을 검사하고, 브라우저로 여는 보드 파일을 만든다.

  board.py path  <프로젝트> <주제>      보드 JSON 경로를 알려 준다(있는지도 표시)
  board.py build <보드.json> [--root DIR] [--refresh] [--open]
  board.py stale <보드.json> [--root DIR]   근거 파일이 바뀌었는지 본다
  board.py open  <보드.json>

build는 검사에 통과해야 <보드>.html 과 <보드>.data.js 를 쓴다.
열려 있는 보드는 data.js 가 바뀌면 스스로 새 획을 받아 온다.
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

from chalk import i18n

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "assets" / "board.html"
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


# ---------- 글자 폭 어림 ----------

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


# ---------- 도형 ----------

def clip(shape, tx, ty, margin=7):
    """shape 중심에서 (tx,ty) 쪽으로 나가다 테두리와 만나는 점."""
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


# ---------- 검사와 배치 ----------

class Builder:
    def __init__(self, board, root):
        self.b = board
        self.root = root
        self.errors, self.warns = [], []
        self.lang = board.get("lang", "ko")  # 1.0 보드에는 lang 이 없다. 그 보드는 한국어다
        self.t = i18n.load(self.lang)
        if i18n.pick(self.lang) != str(self.lang).lower().split("-")[0]:
            self.warn("보드", f"lang \"{self.lang}\" 의 사전이 없다. 보드의 고정 글은 영어로 나온다")
        self.shapes = {}      # id -> 도형(화살표가 붙는 자리)
        self.id_pane = {}
        self.placed = {}      # pane -> [(id, rect)]
        self.labels = {}      # pane -> [(id, rect)] 화살표 글 자리
        self.count = {}       # pane -> 번호
        self.boxes = {}       # pane -> 상자 수
        self.src_files = set()

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warns.append(f"{where}: {msg}")

    def check_src(self, where, e, required):
        src = e.get("src")
        if not src:
            if required and not e.get("guess"):
                self.err(where, "근거 src(\"파일:줄\")가 없다. 코드에서 확인하지 못했으면 \"guess\": true 를 적어라")
            return
        m = SRC_RE.match(src)
        if not m:
            self.err(where, f"src \"{src}\" 는 \"경로:줄\" 꼴이 아니다")
            return
        if e.get("state") == "removed":
            return
        f = self.root / m.group("file")
        if not f.is_file():
            self.err(where, f"src 파일이 없다: {m.group('file')} (기준 폴더 {self.root})")
            return
        with f.open("rb") as fh:
            n = sum(1 for _ in fh)
        if int(m.group("line")) > n:
            self.err(where, f"src 줄 번호 {m.group('line')} 이 파일 길이 {n} 줄을 넘는다")
        self.src_files.add(m.group("file"))

    def grid(self, where, e, span_default=1):
        col, row, span = e.get("col"), e.get("row"), e.get("span", span_default)
        if not isinstance(col, (int, float)) or not isinstance(row, (int, float)):
            self.err(where, "col, row 가 필요하다")
            return None
        return float(col), float(row), float(span)

    def place(self, where, pane, eid, rect):
        if rect["x"] < 0 or rect["y"] < 0 or rect["x"] + rect["w"] > W or rect["y"] + rect["h"] > H:
            self.err(where, f"보드 밖으로 나간다(col 0~{COLS - 1}, row 0~{ROWS - 1}, 아래로 긴 것은 row 를 올려라)")
        for oid, other in self.placed.setdefault(pane, []):
            if overlaps(rect, other):
                self.err(where, f"\"{oid}\" 와 겹친다. col/row 를 옮겨라")
        self.placed[pane].append((eid, rect))

    def subs(self, where, e, width):
        """상자 아래 글: 코드 이름 한 줄, 근거 한 줄. 근거는 자르지 않는다."""
        out = []
        code = e.get("code")
        if code:
            if tw(code, 12, True) > width:
                self.warn(where, f"code \"{code}\" 가 길어 잘린다({int(width / 7.2)}자까지). 이름만 적어라")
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
            self.err(where, f"of \"{of}\" 가 앞에서 그려지지 않았다")
            return None
        t = self.shapes[of]
        x1, y1 = nearest_on_rect(rect, t["cx"], t["cy"])
        x2, y2 = clip(t, x1, y1, 2)
        return [round(v, 1) for v in (x1, y1, x2, y2)]

    def element(self, where, pane, e):
        typ = e.get("type")
        state = e.get("state", "base")
        if state not in STATES:
            self.err(where, f"state 는 {sorted(STATES)} 중 하나다")
        out = {"type": typ, "state": state}

        if typ in ("ring", "mark"):
            how = "ring" if typ == "ring" else e.get("how", "ring")
            if how not in MARKS:
                self.err(where, f"how 는 {sorted(MARKS)} 중 하나다")
            t = self.shapes.get(e.get("target"))
            if not t:
                self.err(where, f"target \"{e.get('target')}\" 가 앞에서 그려지지 않았다")
                return None
            if self.id_pane.get(e["target"]) != pane:
                self.err(where, "target 이 다른 칸에 있다")
            hw, hh = max(t["hw"], 46) + 14, max(t["hh"], 18) + 12
            out.update(type="mark", how=how, x=t["cx"] - hw, y=t["cy"] - hh, w=hw * 2, h=hh * 2, id=f"mark-{where}")
            return out

        eid = e.get("id")
        if not eid or not isinstance(eid, str):
            self.err(where, "id 가 없다")
            return None
        if eid in self.id_pane:
            self.err(where, f"id \"{eid}\" 가 두 번 쓰였다")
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
                self.err(where, "label 이 없다")
            if not g or not isinstance(rows, (int, float)):
                self.err(where, "col, row, span, rows 가 필요하다")
                return None
            col, row, span = g
            x, y, w, h = col * CW + 4, row * CH + 2, span * CW - 8, rows * CH - 4
            tech = e.get("tech", "")
            title_w = 34 + tw(label, 22) + (16 + tw(tech, 12, True) if tech else 0)
            if title_w > w - 16:
                self.err(where, "구역 제목(label + tech)이 구역보다 길다. 줄이거나 span 을 늘려라")
            if x < 0 or y < 0 or x + w > W or y + h > H:
                self.err(where, "보드 밖으로 나간다")
            self.check_src(where, e, required=True)
            sub = ""
            if e.get("src"):
                sub = short_src(e["src"])
            elif e.get("guess"):
                sub = "(" + self.t["origin.guess"] + ")"
            role = e.get("role", "")
            if role and tw(role, 17) > w - 28:
                self.err(where, f"role \"{role}\" 이 구역보다 길다. 줄여라")
            band = {"x": x, "y": y, "w": min(w, max(title_w, tw(role, 17) + 12) + 16), "h": 54 if role else 32}
            self.zones = getattr(self, "zones", {})
            for zid, zband, _ in self.zones.get(pane, []):
                if overlaps(band, zband):
                    self.err(where, f"구역 제목이 구역 \"{zid}\" 의 제목과 겹친다. 안쪽 구역은 row 를 0.3 내려라")
            self.zones.setdefault(pane, []).append((eid, band, {"x": x, "y": y, "w": w, "h": h}))
            self.shapes[eid] = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            out.update(x=x, y=y, w=w, h=h, label=label, tech=tech, role=role, sub=sub, src=e.get("src", ""),
                       tx=round(x + 46 + tw(label, 22)))
            name = label

        elif typ in ("box", "fork"):
            g = self.grid(where, e)
            label = e.get("label", "")
            if not label:
                self.err(where, "label 이 없다")
            if not g:
                return None
            col, row, span = g
            if typ == "box":
                self.boxes[pane] = self.boxes.get(pane, 0) + 1
                if self.boxes[pane] > MAX_BOXES:
                    self.err(where, f"한 칸에 상자는 {MAX_BOXES}개까지다. 상자 하나를 확대한 새 칸(pane)으로 넘겨라")
                x, y, w, h = col * CW + 20, row * CH + 16, span * CW - 40, 72
                lines = wrap(label, 24, w - 20)
                shape = {"kind": "rect", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            else:
                w, h = 196, 100
                x, y = col * CW + (CW - w) / 2, row * CH + 4
                lines = wrap(label, 19, 122)
                shape = {"kind": "diamond", "cx": x + w / 2, "cy": y + h / 2, "hw": w / 2, "hh": h / 2}
            if len(lines) > 2:
                self.err(where, f"label \"{label}\" 이 두 줄을 넘는다. 줄이거나 span 을 늘려라")
            self.check_src(where, e, required=True)
            subs = self.subs(where, e, w + 30)
            below = 6 + 15 * len(subs) if subs else 0
            shape["hb"] = shape["hh"] + below  # 아래로 나가는 화살표는 근거 글씨 밑에서 시작한다
            self.shapes[eid] = shape
            self.place(where, pane, eid, {"x": x, "y": y, "w": w, "h": h + below})
            tech = e.get("tech", "")
            if tech and tw(tech, 11, True) > w - 26:
                self.warn(where, f"tech \"{tech}\" 가 길다. 기술 이름과 판만 적어라")
                tech = fit(tech, 11, w - 26)
            out.update(x=x, y=y, w=w, h=h, lines=lines, subs=subs, src=e.get("src", ""), tech=tech)
            name = e.get("code") or label

        elif typ == "arrow":
            a, b = self.shapes.get(e.get("from")), self.shapes.get(e.get("to"))
            if not a or not b:
                self.err(where, "from/to 가 앞에서(또는 같은 획의 앞쪽에서) 그려지지 않았다")
                return None
            if e["from"] == e["to"]:
                self.err(where, "from 과 to 가 같다")
                return None
            if self.id_pane.get(e["from"]) != pane or self.id_pane.get(e["to"]) != pane:
                self.err(where, "from/to 가 다른 칸에 있다. 이 칸에 그 상자를 다시 그려라")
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
                self.err(where, "label(오가는 것의 이름)이나 code 가 필요하다")
            need = max(tw(label, 21) + 22, tw(code, 12, True)) + 12
            horiz = abs(dx) >= abs(dy)
            length = math.hypot(x2 - x1, y2 - y1)
            if horiz:
                if length < need:
                    self.err(where, f"화살표가 짧아 글이 안 들어간다(길이 {length:.0f}, 필요 {need:.0f}). 상자 사이를 한 칸 띄우거나 글을 줄여라")
                below = my > (y1 + y2) / 2 + 4
                ly = my + 26 if below else my - (26 if code else 10)
                lab = {"x": mx, "y": ly, "anchor": "middle"}
                rect = {"x": mx - need / 2, "y": ly - 20, "w": need, "h": 26 + (16 if code else 0)}
            else:
                if length < 34:
                    self.err(where, f"화살표가 너무 짧다(길이 {length:.0f})")
                lab = {"x": mx + 12, "y": my + (0 if code else 6), "anchor": "start"}
                rect = {"x": mx + 12, "y": my - 20, "w": need, "h": 26 + (16 if code else 0)}
            if rect["x"] < 0 or rect["y"] < 0 or rect["x"] + rect["w"] > W or rect["y"] + rect["h"] > H:
                self.err(where, "화살표 글이 보드 밖으로 나간다. bend 를 줄이거나 상자 자리를 옮겨라")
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
                self.err(where, "origin 이 필요하다: read(코드·테스트 데이터에서 읽음) / run(실행해서 얻음) / example(지어낸 예) / guess(추정)")
            elif origin in ("read", "run"):
                self.check_src(where, e, required=True)
            if not lines or not e.get("title"):
                self.err(where, "title 과 lines 가 필요하다")
            if len(lines) > 8:
                self.err(where, "값 쪽지는 8줄까지다. 이 단계에서 뜻이 있는 필드만 남겨라")
            if not g:
                return None
            col, row, span = g
            x, y, w = col * CW + 14, row * CH + 12, span * CW - 28
            for ln in lines:
                if tw(ln, 13, True) > w - 22:
                    self.err(where, f"줄 \"{ln}\" 이 쪽지보다 길다. span 을 늘리거나 값을 줄여라(…)")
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
                self.err(where, f"kind 는 {sorted(NOTE_KINDS)} 중 하나다")
            text = e.get("text", "")
            if not text:
                self.err(where, "text 가 없다")
            if not g:
                return None
            col, row, span = g
            x, y, w = col * CW + 14, row * CH + 12, span * CW - 28
            fs, pitch = (25, 31) if kind == "key" else (21, 26)
            lines = wrap(text, fs, w - 18)
            if len(lines) > 4:
                self.err(where, "메모가 네 줄을 넘는다. 줄이거나 span 을 늘려라")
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
                self.err(where, "title 과 items 가 필요하다")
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
            self.err(where, f"type \"{typ}\" 은 없다. box / arrow / value / fork / note / list / zone / mark 중 하나다")
            return None

        out["name"] = name if len(name) <= 24 else name[:23] + "…"
        return out

    def run(self):
        b = self.b
        if not b.get("title"):
            self.err("보드", "title 이 없다")
        panes = b.get("panes") or []
        pane_ids = [p.get("id") for p in panes]
        if not panes or len(set(pane_ids)) != len(pane_ids) or not all(p.get("title") for p in panes):
            self.err("보드", "panes 는 서로 다른 id 와 title 을 가진 목록이어야 한다")
        self.id_step, self.cur_main = {}, None
        steps_out = []
        for i, s in enumerate(b.get("steps") or [], 1):
            self.cur_main = i - 1
            o = self.one_step(f"획 {i}", s, pane_ids)
            if o:
                steps_out.append(o)
        self.cur_main = None
        answers_out = []
        for k, a in enumerate(b.get("answers") or [], 1):
            q = (a.get("q") or "").strip()
            if not q:
                self.err(f"답 {k}", "q(사용자가 물은 것)가 없다")
            if a.get("about") and a["about"] not in self.id_step:
                self.err(f"답 {k}", f"about \"{a['about']}\" 이 그려진 적이 없다")
            refs, asteps = set(), []
            for j, st in enumerate(a.get("steps") or [], 1):
                for e in st.get("draw") or []:
                    refs.update(e.get(key) for key in ("from", "to", "of", "target") if e.get(key))
                o = self.one_step(f"답 {k}-획 {j}", st, pane_ids)
                if o:
                    o["ask"] = ""
                    asteps.append(o)
            if not asteps and not self.errors:
                self.err(f"답 {k}", "steps 가 비어 있다. 답은 보드에 그려야 한다")
            cands = [self.id_step[r] for r in [a.get("about"), *sorted(refs)] if self.id_step.get(r) is not None]
            key = hashlib.sha1(json.dumps(a, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
            answers_out.append({"key": key, "q": q, "anchor": max(cands) if cands else len(steps_out) - 1, "steps": asteps})
        self.answers_out = answers_out
        self.finish_checks(b, panes, steps_out)
        return {"title": b.get("title", ""), "lang": self.lang, "project": b.get("project", ""), "topic": b.get("topic", ""),
                "panes": [{"id": p.get("id"), "title": p.get("title")} for p in panes], "steps": steps_out,
                "answers": answers_out, "size": [W, H]}

    def one_step(self, where, s, pane_ids):
            pane = s.get("pane")
            if pane not in pane_ids:
                self.err(where, f"pane \"{pane}\" 이 panes 에 없다")
                return None
            say = (s.get("say") or "").strip()
            if not say:
                self.err(where, "say(자막)가 없다")
            sentences = [x for x in re.split(r"(?<=[.?!])\s+", say) if x]
            if len(sentences) > 2:
                self.warn(where, f"자막이 {len(sentences)}문장이다. 한 획에 두 문장까지가 좋다")
            for sen in sentences:
                if len(sen) > 70:
                    self.warn(where, f"문장이 길다({len(sen)}자): \"{sen[:30]}…\"")
            draw = s.get("draw") or []
            if len(draw) > MAX_DRAW:
                self.err(where, f"한 획에 {len(draw)}개를 그린다. {MAX_DRAW}개까지다. 획을 나눠라")
            els = []
            for j, e in enumerate(draw, 1):
                o = self.element(f"{where}-{j}", pane, e)
                if o:
                    o["ref"] = f"[{self.t['ref.board']} {pane_ids.index(pane) + 1}-{o['n']} {o['name']}]" if "n" in o else ""
                    els.append(o)
            return {"pane": pane, "say": say, "ask": s.get("ask", ""), "draw": els}

    def finish_checks(self, b, panes, steps_out):
        if not steps_out and not self.errors:
            self.err("보드", "steps 가 비어 있다")
        for pane, labs in self.labels.items():
            for lid, lrect in labs:
                for oid, rect in self.placed.get(pane, []):
                    if overlaps(lrect, rect):
                        self.warn(f"화살표 \"{lid}\"", f"글이 \"{oid}\" 와 겹칠 수 있다. bend 를 주거나 자리를 옮겨라")
        for pane, labs in self.labels.items():
            for i, (aid, ar) in enumerate(labs):
                for bid, br in labs[i + 1:]:
                    if overlaps(ar, br):
                        self.warn(f"화살표 \"{aid}\"", f"글이 화살표 \"{bid}\" 의 글과 겹칠 수 있다. bend 를 주거나 글을 줄여라")
        for pane, zs in getattr(self, "zones", {}).items():
            for zid, band, zrect in zs:
                for oid, r in self.placed.get(pane, []):
                    if overlaps(band, r):
                        self.err(f"구역 \"{zid}\"", f"제목 자리에 \"{oid}\" 가 겹친다. \"{oid}\" 의 row 를 더 내려라(role 이 있으면 구역 row + 0.4)")
                    elif overlaps(zrect, r) and not (zrect["x"] <= r["x"] and r["x"] + r["w"] <= zrect["x"] + zrect["w"]
                                                    and zrect["y"] <= r["y"] and r["y"] + r["h"] <= zrect["y"] + zrect["h"]):
                        self.warn(f"구역 \"{zid}\"", f"\"{oid}\" 가 구역 테두리에 걸친다. 안에 넣거나 밖으로 빼라")
        for pane, n in self.boxes.items():
            if n >= 3 and not getattr(self, "notes", {}).get(pane):
                self.warn(f"칸 \"{pane}\"", "상자가 3개 이상인데 판서(note)가 하나도 없다. 핵심·용어·까닭·주의를 적어라")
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
                    self.warn(f"화살표 \"{aid}\"", f"선이 \"{oid}\" 위를 지난다. bend 를 바꾸거나 자리를 옮겨라")


# ---------- 낡음 검사 ----------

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
    """근거 파일의 기준 폴더: --root > 지금 폴더의 git 최상위 > 지난번 build 때의 폴더."""
    if arg:
        return Path(arg).resolve()
    here = git_root(Path.cwd())
    if here:
        return here
    last = load_lock(board_json.with_suffix(".lock.json")).get("root")
    if last and Path(last).is_dir():
        return Path(last)
    sys.exit("기준 폴더를 모른다. 프로젝트 폴더에서 돌리거나 --root 를 줘라.")


# ---------- 명령 ----------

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
            print(f"글꼴 받음: {f}")
        except Exception as ex:  # 글꼴이 없어도 보드는 기본 글꼴로 열린다
            print(f"경고: 글꼴 {name} 을 받지 못했다({ex}). 기본 글꼴로 보인다.")


def cmd_path(a):
    slug = re.sub(r"[\\/:*?\"<>|\s]+", "-", a.topic.strip()).strip("-")
    p = BOARDS / a.project / f"{slug}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    print(p)
    print("있음: 이어서 그린다(먼저 stale 을 돌려라)" if p.is_file() else "없음: 새 보드")


def cmd_build(a):
    src = Path(a.board).expanduser().resolve()
    try:
        board = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as ex:
        sys.exit(f"JSON 문법 오류: {ex}")
    root = pick_root(a.root, src)
    bld = Builder(board, root)
    data = bld.run()
    for w in bld.warns:
        print("경고 -", w)
    if bld.errors:
        for e in bld.errors:
            print("오류 -", e)
        sys.exit(f"오류 {len(bld.errors)}개. 보드 파일을 쓰지 않았다.")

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
    shutil.copyfile(TEMPLATE, html)
    ensure_fonts()
    n_ask = sum(1 for s in data["steps"] if s["ask"])
    print(f"보드 만듦: {html}")
    n_ans = sum(len(a["steps"]) for a in data["answers"])
    print(f"칸 {len(data['panes'])}개, 획 {len(data['steps'])}개, 질문 {n_ask}개, 답 {len(data['answers'])}개(획 {n_ans}개), 근거 파일 {len(files)}개")
    if stale:
        print("낡음(근거 파일이 바뀜, 보드에 ⚠ 로 보임): " + ", ".join(stale))
        print("그 파일을 다시 읽고 획을 고친 뒤 build --refresh 를 돌려라.")
    if a.open:
        open_board(html)


def cmd_stale(a):
    src = Path(a.board).expanduser().resolve()
    lock = load_lock(src.with_suffix(".lock.json"))
    root = pick_root(a.root, src)
    stale = find_stale(lock, root)
    if not lock["files"]:
        print("근거 기록이 없다(아직 build 하지 않은 보드).")
    elif stale:
        print("바뀐 근거 파일:")
        for f in stale:
            print(" -", f)
    else:
        print(f"근거 파일 {len(lock['files'])}개 모두 그대로다.")


def open_board(html):
    html = Path(html)
    try:
        if sys.platform == "win32":
            os.startfile(str(html))
        elif shutil.which("wslpath"):
            win = subprocess.run(["wslpath", "-w", str(html)], capture_output=True, text=True).stdout.strip()
            subprocess.run(["explorer.exe", win])
        elif platform.system() == "Darwin":
            subprocess.run(["open", str(html)])
        else:
            subprocess.run(["xdg-open", str(html)])
        print(f"브라우저로 엶: {html}")
    except Exception as ex:
        print(f"브라우저를 열지 못했다({ex}). 직접 열어라: {html}")


def cmd_open(a):
    html = Path(a.board).expanduser().resolve().with_suffix(".html")
    if not html.is_file():
        sys.exit("보드 파일이 없다. 먼저 build 를 돌려라.")
    open_board(html)


def main():
    if sys.platform == "win32":  # 파이프로 받는 도구가 한글·기호를 cp949로 받으면 깨지거나 멈춘다
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("path"); p.add_argument("project"); p.add_argument("topic"); p.set_defaults(fn=cmd_path)
    p = sub.add_parser("build"); p.add_argument("board"); p.add_argument("--root")
    p.add_argument("--refresh", action="store_true", help="근거 파일 기록을 지금 상태로 새로 잡는다")
    p.add_argument("--open", action="store_true"); p.set_defaults(fn=cmd_build)
    p = sub.add_parser("stale"); p.add_argument("board"); p.add_argument("--root"); p.set_defaults(fn=cmd_stale)
    p = sub.add_parser("open"); p.add_argument("board"); p.set_defaults(fn=cmd_open)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
