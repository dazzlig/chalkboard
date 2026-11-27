/* play.js */
// The stroke sequence and where the viewer is in it. This part decides what is
// drawn and shown; shell.js listens to its events and draws the page around the board.
//   events: "data" {first, fresh, more}  after new board content was taken in
//           "show" Chalk.state()         after the visible strokes changed
//           "autoplay" {on}
(() => {
  'use strict';
  const { emit, store, $ } = Chalk;
  const svg = $('svg'), layer = $('layer');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const posKey = 'chalk:pos:' + location.pathname;
  const ansKey = 'chalk:ans:' + location.pathname;

  let D = null, seq = [], cur = 0, view = null;
  let running = [], stepTL = [], paneG = {};

  // Chalk dust grain: a still texture drawn once.
  $('grainimg').setAttribute('href', 'data:image/svg+xml,' + encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' width='320' height='320'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .125  0 0 0 0 .224  0 0 0 0 .184  0 0 0 -1.5 1.02'/></filter><rect width='100%' height='100%' filter='url(#n)'/></svg>"));

  // ---------- animation ----------
  function finish() {
    for (const a of running) { try { a.finish(); } catch { /* already done */ } }
    running = [];
  }
  function play(tl) {
    let t = 0, prev = 0, left = 0;
    const add = (n, kf, opt) => {
      const a = n.animate(kf, { fill: 'backwards', easing: 'ease-out', ...opt });
      running.push(a);
      left++;
      const done = () => {
        running = running.filter(x => x !== a);
        if (--left === 0) emit('drawn', null); // once per stroke, when its last animation ends
      };
      a.finished.then(done, done);
    };
    for (const it of tl) {
      if (reduce.matches) { add(it.n, { opacity: [0, 1] }, { duration: 150 }); continue; }
      if (it.k === 's') {
        if (!it.par) t += prev;
        const len = it.n.getTotalLength();
        it.n.style.strokeDasharray = len;
        add(it.n, { strokeDashoffset: [len, 0] }, { duration: it.d, delay: t });
        prev = it.d * .8;
      } else if (it.k === 't') {
        t += prev;
        const chars = [...it.n.children];
        chars.forEach((s, i) => add(s, { fillOpacity: [0, 1] }, { duration: 70, delay: t + i * 24 }));
        prev = chars.length * 24 + 70;
      } else {
        t += prev;
        add(it.n, { opacity: [0, 1] }, { duration: it.d, delay: t });
        prev = it.d * .6;
      }
    }
    if (!tl.length) emit('drawn', null);
  }

  // ---------- sequence ----------
  const paneOf = () => (cur ? seq[cur - 1].pane : (seq[0] ? seq[0].pane : D.panes[0].id));
  const mainShown = () => seq.slice(0, cur).filter(s => s.id[0] === 'm').length;

  // An answer is spliced in right after the stroke the viewer was on. The place is remembered.
  function buildSeq(mainCount) {
    let place = {};
    try { place = JSON.parse(store.get(ansKey) || '{}'); } catch { place = {}; }
    const n = D.steps.length, at = Array.from({ length: n + 1 }, () => []), kept = {};
    let fresh = 0;
    for (const a of D.answers || []) {
      if (!(a.key in place)) { place[a.key] = Math.max(mainCount == null ? 0 : mainCount, a.anchor + 1); fresh++; }
      kept[a.key] = Math.min(n, Math.max(0, place[a.key]));
      at[kept[a.key]].push(a);
    }
    store.set(ansKey, JSON.stringify(kept));
    seq = [];
    for (let i = 0; i <= n; i++) {
      for (const a of at[i]) a.steps.forEach((s, j) => seq.push({ ...s, q: a.q, re: a.re, id: `a:${a.key}:${j}` }));
      if (i < n) seq.push({ ...D.steps[i], id: `m:${i}` });
    }
    return fresh;
  }

  function state() {
    if (!D) return null;
    const s = cur ? seq[cur - 1] : null;
    return {
      cur, total: seq.length, pane: paneOf(), view: view == null ? paneOf() : view, main: mainShown(),
      say: s ? s.say : '', ask: s ? s.ask || '' : '', q: s ? s.q || '' : '', id: s ? s.id : '',
    };
  }

  function show() {
    if (view == null) view = paneOf();
    for (const p of D.panes) paneG[p.id].g.classList.toggle('off', p.id !== view);
    for (const n of layer.querySelectorAll('.el')) n.classList.toggle('off', +n.dataset.step >= cur);
    emit('show', state());
  }

  function go(n, animate) {
    if (!D) return;
    finish();
    n = Math.max(0, Math.min(seq.length, n));
    const forward = n === cur + 1;
    cur = n; view = null;
    show();
    store.set(posKey, String(cur));
    if (animate && forward) play(stepTL[cur - 1]);
  }
  function next() {
    if (!D) return;
    if (running.length) { finish(); return; }
    go(cur + 1, true);
  }

  function load(d) {
    if (D && D.rev === d.rev) return;
    const first = !D, before = seq.length;
    const lastId = cur ? seq[cur - 1].id : null, mainCount = first ? null : mainShown();
    D = d;
    const [W, H] = d.size;
    svg.setAttribute('viewBox', `-22 -26 ${W + 44} ${H + 48}`);
    finish();
    const fresh = buildSeq(mainCount);
    const r = Chalk.render(D, seq, layer);
    paneG = r.paneG; stepTL = r.stepTL;
    if (first) {
      // "#stroke=6" in the address opens the board at that stroke; otherwise it resumes where this browser left off.
      const asked = /[#&]stroke=(\d+)/.exec(location.hash);
      cur = Math.min(asked ? +asked[1] : +store.get(posKey) || 0, seq.length);
    }
    else if (lastId) { const k = seq.findIndex(s => s.id === lastId); cur = k >= 0 ? k + 1 : Math.min(cur, seq.length); }
    else cur = Math.min(cur, seq.length);
    view = null;
    emit('data', { first, fresh, more: seq.length - before });
    show();
    store.set(posKey, String(cur));
  }

  // ---------- auto-advance ----------
  // After a stroke is drawn, rest for a time that fits its caption, then draw the next one.
  // It always stops at a prediction question and at the last stroke.
  let auto = false, autoTimer = 0;
  function autoStop() {
    clearTimeout(autoTimer);
    if (!auto) return;
    auto = false;
    emit('autoplay', { on: false });
  }
  function autoArm() {
    clearTimeout(autoTimer);
    if (!auto || document.hidden) return;
    const s = cur ? seq[cur - 1] : null;
    if ((s && s.ask) || cur >= seq.length) { autoStop(); return; }
    const pause = s ? Math.min(7000, Math.max(1800, 60 * s.say.length)) : 0;
    autoTimer = setTimeout(() => { if (auto) go(cur + 1, true); }, pause);
  }
  Chalk.on('drawn', autoArm);
  document.addEventListener('visibilitychange', () => { if (auto && !running.length) autoArm(); });

  // ---------- keys ----------
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || e.defaultPrevented) return;
    const tgt = e.target.closest ? e.target : document.body;
    if (tgt.closest('input, textarea, select, [contenteditable], [popover], [role="menu"]')) return; // typing is not navigation
    const onControl = tgt.closest('button, summary, a');
    if (onControl && (e.key === ' ' || e.key === 'Enter')) return; // leave it to the control
    if (onControl && tgt.closest('[role="toolbar"], [role="tablist"]') && /^(Arrow|Home|End)/.test(e.key)) return;
    switch (e.key) {
      case ' ': case 'ArrowRight': case 'Enter': e.preventDefault(); emit('userkey', null); next(); break;
      case 'ArrowLeft': case 'Backspace': e.preventDefault(); emit('userkey', null); go(cur - 1); break;
      case 'Home': e.preventDefault(); emit('userkey', null); go(0); break;
      case 'End': e.preventDefault(); emit('userkey', null); go(seq.length); break;
    }
  });

  Object.assign(Chalk, {
    state, go, next, load,
    prev: () => go(cur - 1),
    view: id => { if (D && paneG[id]) { view = id; show(); } },
    // Panes that have at least one shown stroke, plus the one in view.
    reached: () => new Set(seq.slice(0, cur).map(s => s.pane)).add(view == null ? paneOf() : view),
    drawing: () => running.length > 0,
    autoplaying: () => auto,
    autoplay: flag => {
      if (!D || !!flag === auto) return;
      if (!flag) { autoStop(); return; }
      auto = true;
      emit('autoplay', { on: true });
      if (running.length) return;
      const s = cur ? seq[cur - 1] : null;
      if (s && s.ask && cur < seq.length) go(cur + 1, true); // the user chose to go on from the question
      else autoArm();
    },
  });
  Object.defineProperty(Chalk, 'data', { get: () => D });
  Object.defineProperty(Chalk, 'seq', { get: () => seq });
  window.chalkState = state; // 1.0 name, read by tools that look at an open board
})();
