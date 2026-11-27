/* draw.js */
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';

  const f = v => Math.round(v * 10) / 10;
  function S(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) if (attrs[k] != null) n.setAttribute(k, attrs[k]);
    if (parent) parent.append(n);
    return n;
  }
  function rng(seed) {
    let h = 2166136261;
    for (const ch of String(seed)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); }
    return () => {
      h += 0x6D2B79F5;
      let t = h;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // ---------- hand-drawn shapes ----------
  function stroke(c, d, len, cls, par) {
    const n = S('path', { d, class: 'stk ' + (cls || '') }, c.g);
    c.tl.push({ k: 's', n, d: Math.max(110, Math.min(650, len * 1.1)), par });
  }
  function curve(c, x1, y1, cx, cy, x2, y2, cls) {
    const len = Math.hypot(x2 - x1, y2 - y1);
    const j = () => (c.r() - .5) * 3.2, o = () => (c.r() - .5) * Math.min(9, len * .035 + 2);
    for (let k = 0; k < 2; k++) {
      stroke(c, `M${f(x1 + j())} ${f(y1 + j())}Q${f(cx + o())} ${f(cy + o())} ${f(x2 + j())} ${f(y2 + j())}`, len, (cls || '') + (k ? ' p2' : ''), k === 1);
    }
  }
  const line = (c, x1, y1, x2, y2, cls) => curve(c, x1, y1, (x1 + x2) / 2, (y1 + y2) / 2, x2, y2, cls);
  function rect(c, x, y, w, h, cls) {
    line(c, x - 3, y, x + w + 3, y, cls); line(c, x + w, y - 3, x + w, y + h + 3, cls);
    line(c, x + w + 3, y + h, x - 3, y + h, cls); line(c, x, y + h + 3, x, y - 3, cls);
  }
  function diamond(c, x, y, w, h) {
    const mx = x + w / 2, my = y + h / 2;
    line(c, mx, y, x + w, my); line(c, x + w, my, mx, y + h); line(c, mx, y + h, x, my); line(c, x, my, mx, y);
  }
  function hand(c, x, y, str, size, anchor, n) {
    const t = S('text', { x: f(x), y: f(y), 'text-anchor': anchor || 'start', class: 'hand', style: `--fs:${size}px` }, c.g);
    if (n != null) S('tspan', { class: 'bn' }, t).textContent = n + ' ';
    for (const ch of str) S('tspan', {}, t).textContent = ch;
    c.tl.push({ k: 't', n: t });
  }
  function mono(c, x, y, str, size, anchor, cls, full) {
    const t = S('text', { x: f(x), y: f(y), 'text-anchor': anchor || 'start', class: 'mono ' + (cls || ''), 'font-size': size }, c.g);
    t.textContent = str;
    if (full) S('title', {}, t).textContent = full;
    c.tl.push({ k: 'f', n: t, d: 160 });
  }
  const hit = (c, e) => S('rect', { x: e.x, y: e.y, width: e.w, height: e.h, class: 'hit' }, c.g);
  const badge = (c, e) => mono(c, e.x - 2, e.y - 7, String(e.n), 11, 'start', 'badge');
  const staleMark = () => Chalk.t('ui.stale.mark') + ' ';
  const subText = e => (e.stale ? staleMark() : '') + e.sub;
  function subs(c, e) {
    e.subs.forEach((ln, i) => {
      const last = i === e.subs.length - 1;
      mono(c, e.x + e.w / 2, e.y + e.h + 17 + 15 * i, (last && e.stale ? staleMark() : '') + ln, 12, 'middle', last && e.stale ? 'stale' : '', e.src);
    });
  }
  function tether(c, e) {
    if (!e.tether) return;
    const [x1, y1, x2, y2] = e.tether;
    const n = S('path', { d: `M${x1} ${y1}L${x2} ${y2}`, class: 'dot' }, c.g);
    c.tl.push({ k: 'f', n, d: 160 });
  }
  function strike(c, e) {
    if (e.state === 'removed') line(c, e.x - 6, e.y + e.h * .75, e.x + e.w + 6, e.y + e.h * .25);
  }

  const draw = {
    zone(c, e) {
      rect(c, e.x, e.y, e.w, e.h, 'zline');
      hand(c, e.x + 12, e.y + 24, e.label, 22, 'start', e.n);
      if (e.tech) mono(c, e.tx, e.y + 23, e.tech, 12, 'start', 'tech');
      if (e.role) hand(c, e.x + 14, e.y + 46, e.role, 17);
      if (e.sub) mono(c, e.x + e.w - 8, e.y + e.h - 7, (e.stale ? staleMark() : '') + e.sub, 11, 'end', e.stale ? 'stale' : '', e.src);
    },
    box(c, e) {
      hit(c, e); rect(c, e.x, e.y, e.w, e.h);
      if (e.tech) mono(c, e.x + e.w, e.y - 7, e.tech, 11, 'end', 'tech');
      e.lines.forEach((ln, i) => hand(c, e.x + e.w / 2, e.y + e.h / 2 + (i - (e.lines.length - 1) / 2) * 27 + 8, ln, 24, 'middle'));
      subs(c, e);
      badge(c, e); strike(c, e);
    },
    fork(c, e) {
      hit(c, e); diamond(c, e.x, e.y, e.w, e.h);
      e.lines.forEach((ln, i) => hand(c, e.x + e.w / 2, e.y + e.h / 2 + (i - (e.lines.length - 1) / 2) * 22 + 7, ln, 19, 'middle'));
      subs(c, e);
      badge(c, e); strike(c, e);
    },
    arrow(c, e) {
      S('path', { d: `M${f(e.x1)} ${f(e.y1)}Q${f(e.cx)} ${f(e.cy)} ${f(e.x2)} ${f(e.y2)}`, class: 'hitline' }, c.g);
      curve(c, e.x1, e.y1, e.cx, e.cy, e.x2, e.y2);
      const a = Math.atan2(e.y2 - e.cy, e.x2 - e.cx);
      for (const s of [-1, 1]) line(c, e.x2, e.y2, e.x2 - 15 * Math.cos(a + s * .42), e.y2 - 15 * Math.sin(a + s * .42));
      const L = e.lab;
      hand(c, L.x, L.y, e.label, 21, L.anchor, e.n);
      if (e.code) mono(c, L.x, L.y + 16, e.code, 12, L.anchor);
    },
    value(c, e) {
      tether(c, e);
      const rot = f((c.r() - .5) * 2.2), cx = e.x + e.w / 2, cy = e.y + e.h / 2;
      const g = S('g', { class: 'paper', transform: `rotate(${rot} ${f(cx)} ${f(cy)})` }, c.g);
      S('rect', { x: e.x, y: e.y, width: e.w, height: e.h, rx: 2, class: 'sheet' }, g);
      S('rect', { x: f(cx - 22), y: e.y - 7, width: 44, height: 14, class: 'tape' }, g);
      c.tl.push({ k: 'f', n: g, d: 220 });
      const p = { ...c, g };
      mono(p, e.x + 10, e.y + 22, e.n + ' ' + e.title, 13, 'start', 'ptitle');
      if (e.tag) mono(p, e.x + e.w - 10, e.y + 22, `(${e.tag})`, 12, 'end', 'ptag');
      e.lines.forEach((ln, i) => mono(p, e.x + 10, e.y + 44 + 18 * i, ln, 13, 'start', 'pline'));
      if (e.sub) mono(p, e.x + 10, e.y + e.h - 9, subText(e), 11, 'start', 'psub' + (e.stale ? ' stale' : ''), e.src);
    },
    note(c, e) {
      tether(c, e); hit(c, e);
      const head = e.head ? 18 : 0;
      if (head) mono(c, e.x + 12, e.y + 12, e.head, 11, 'start', 'nhead');
      line(c, e.x + 2, e.y + 2, e.x + 2, e.y + e.h - 4);
      e.lines.forEach((ln, i) => {
        const by = e.y + head + e.pitch - 6 + e.pitch * i;
        hand(c, e.x + 12, by, ln, e.fs);
        if (e.kind === 'key') line(c, e.x + 10, by + 7, e.x + 16 + e.lw[i], by + 7);
      });
      if (e.sub) mono(c, e.x + 12, e.y + e.h - 3, subText(e), 11, 'start', e.stale ? 'stale' : '', e.src);
      badge(c, e);
    },
    list(c, e) {
      hit(c, e);
      hand(c, e.x + 6, e.y + 34, e.title, 30);
      line(c, e.x + 4, e.y + 46, e.x + e.w - 8, e.y + 46);
      e.rows.forEach((r, i) => hand(c, e.x + (r.first ? 8 : 28), e.y + 82 + 32 * i, (r.first ? '· ' : '') + r.t, 24));
      badge(c, e);
    },
    mark(c, e) {
      if (e.how === 'underline') {
        line(c, e.x + 8, e.y + e.h - 2, e.x + e.w - 8, e.y + e.h - 2, 'ring');
        return;
      }
      if (e.how === 'star') {
        const sx = e.x + e.w - 2, sy = e.y + 2, pts = [];
        for (let i = 0; i < 5; i++) pts.push([sx + 15 * Math.sin(i * 2 * Math.PI / 5), sy - 15 * Math.cos(i * 2 * Math.PI / 5)]);
        for (let i = 0; i < 5; i++) { const a = pts[i], b = pts[(i + 2) % 5]; line(c, a[0], a[1], b[0], b[1]); }
        return;
      }
      const rx = e.w / 2, ry = e.h / 2, cx = e.x + rx, cy = e.y + ry;
      const len = 2 * Math.PI * Math.sqrt((rx * rx + ry * ry) / 2);
      stroke(c, `M${f(cx - rx)} ${f(cy)}A${f(rx)} ${f(ry)} 0 1 1 ${f(cx + rx)} ${f(cy + 3)}A${f(rx)} ${f(ry)} 0 1 1 ${f(cx - rx - 5)} ${f(cy - 6)}`, len, 'ring');
    },
  };

  // Draws every step of the sequence into the layer (all hidden until shown).
  // Returns the pane groups and, per step, the timeline its animation plays.
  Chalk.render = (D, seq, layer) => {
    const [W, H] = D.size, paneG = {}, stepTL = [];
    layer.replaceChildren();
    for (const p of D.panes) {
      const g = S('g', { class: 'pane off' }, layer);
      const a = S('g', {}, g);
      S('rect', { x: -4000, y: -4000, width: W + 8000, height: H + 8000, fill: 'url(#grain)', class: 'grain' }, g);
      paneG[p.id] = { g, a, b: S('g', {}, g) };
    }
    seq.forEach((s, i) => {
      const tl = [];
      for (const e of s.draw) {
        if (!draw[e.type]) continue;
        const P = paneG[s.pane];
        const g = S('g', { class: `el off t-${e.type} s-${e.state}` + (e.kind ? ` k-${e.kind}` : ''), 'data-step': i, 'data-ref': e.ref || null, 'data-id': e.id, 'data-type': e.type, 'data-src': e.src || null }, e.type === 'value' ? P.b : P.a);
        draw[e.type]({ g, r: rng(e.id + D.title), tl }, e);
      }
      stepTL.push(tl);
    });
    return { paneG, stepTL };
  };
})();
