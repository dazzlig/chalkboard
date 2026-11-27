/* play.js */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const svg = $('svg'), layer = $('layer');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* 저장 못 해도 보드는 동작한다 */ } },
  };
  const base = location.href.split(/[?#]/)[0];
  const dataUrl = base.replace(/\.html?$/, '.data.js');
  const posKey = 'chalk:pos:' + location.pathname;
  const ansKey = 'chalk:ans:' + location.pathname;

  let D = null, seq = [], cur = 0, view = null, W = 1320, H = 610;
  let running = [], stepTL = [], paneG = {};

  // 분필 가루 결: 한 번 그려 두는 정지 무늬
  $('grainimg').setAttribute('href', 'data:image/svg+xml,' + encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' width='320' height='320'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .125  0 0 0 0 .224  0 0 0 0 .184  0 0 0 -1.5 1.02'/></filter><rect width='100%' height='100%' filter='url(#n)'/></svg>"));

  function render() {
    const r = Chalk.render(D, seq, layer);
    paneG = r.paneG; stepTL = r.stepTL;
    $('title').textContent = D.title;
    $('legend').hidden = !seq.some(s => s.draw.some(e => e.state !== 'base'));
    $('stale').textContent = D.stale.length ? `⚠ 근거 파일 ${D.stale.length}개가 바뀌었습니다: ${D.stale.join(', ')}` : '';
  }

  // ---------- 진행 ----------
  function rich(text) {
    return text.split('`').map((part, i) => {
      if (i % 2 === 0) return part;
      const code = document.createElement('code');
      code.textContent = part;
      return code;
    });
  }
  function finish() {
    for (const a of running) { try { a.finish(); } catch { /* 이미 끝남 */ } }
    running = [];
  }
  function play(tl) {
    let t = 0, prev = 0;
    const add = (n, kf, opt) => {
      const a = n.animate(kf, { fill: 'backwards', easing: 'ease-out', ...opt });
      running.push(a);
      a.finished.then(() => { running = running.filter(x => x !== a); }, () => {});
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
  }
  const paneOf = () => (cur ? seq[cur - 1].pane : (seq[0] ? seq[0].pane : D.panes[0].id));
  const mainShown = () => seq.slice(0, cur).filter(s => s.id[0] === 'm').length;
  // 질문의 답은 사용자가 보던 자리 바로 다음에 끼운다. 한 번 정한 자리는 기억한다.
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
      for (const a of at[i]) a.steps.forEach((s, j) => seq.push({ ...s, q: a.q, id: `a:${a.key}:${j}` }));
      if (i < n) seq.push({ ...D.steps[i], id: `m:${i}` });
    }
    return fresh;
  }

  function show() {
    const total = seq.length;
    if (view == null) view = paneOf();
    for (const p of D.panes) paneG[p.id].g.classList.toggle('off', p.id !== view);
    for (const n of layer.querySelectorAll('.el')) n.classList.toggle('off', +n.dataset.step >= cur);

    const reached = new Set(seq.slice(0, cur).map(s => s.pane)).add(view);
    $('panes').replaceChildren(...D.panes.filter(p => reached.has(p.id)).map(p => {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = p.title; b.ariaPressed = String(p.id === view);
      b.addEventListener('click', () => { view = p.id; show(); });
      return b;
    }));

    const num = g => +g.dataset.ref.match(/-(\d+) /)[1];
    $('items').replaceChildren(...[...paneG[view].g.querySelectorAll('.el[data-ref]:not(.off)')].sort((a, b) => num(a) - num(b)).map(g => {
      const li = document.createElement('li'), b = document.createElement('button');
      b.type = 'button'; b.textContent = g.dataset.ref.slice(1, -1);
      b.addEventListener('click', () => copy(g.dataset.ref));
      for (const [on, off] of [['pointerenter', 'pointerleave'], ['focus', 'blur']]) {
        b.addEventListener(on, () => g.classList.add('lit'));
        b.addEventListener(off, () => g.classList.remove('lit'));
      }
      li.append(b);
      return li;
    }));

    const s = cur ? seq[cur - 1] : null;
    $('q').hidden = !(s && s.q);
    $('q').textContent = s && s.q ? '질문: ' + s.q : '';
    $('say').replaceChildren(...rich(s ? s.say : 'Space 키나 [다음 획]을 누르면 첫 획을 그립니다.'));
    $('ask').hidden = !(s && s.ask);
    if (s && s.ask) {
      const small = document.createElement('small');
      small.textContent = ' 채팅에서 답하세요. 모르면 "모르겠음"이라고 답해도 됩니다.';
      $('ask').replaceChildren('❓ ', ...rich(s.ask), document.createElement('br'), small);
    }
    $('end').hidden = !(cur === total && total > 0) || !!(s && s.ask);
    const pi = D.panes.findIndex(p => p.id === paneOf());
    $('count').textContent = `획 ${cur} / ${total} · ${pi + 1}번 칸`;
    document.title = `${D.title} · 획 ${cur}/${total}`;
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

  // ---------- 복사와 알림 ----------
  let noticeTimer = 0, lastNotice = '';
  function notice(msg) {
    clearTimeout(noticeTimer);
    if (msg === lastNotice) msg += ' ';
    lastNotice = msg;
    $('status').textContent = '';
    requestAnimationFrame(() => { $('status').textContent = msg; });
    noticeTimer = setTimeout(() => { $('status').textContent = ''; }, 6000);
  }
  function legacyCopy(text) {
    const previous = document.activeElement;
    const field = Object.assign(document.createElement('textarea'), { value: text });
    field.setAttribute('readonly', '');
    field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
    document.body.append(field);
    field.select();
    try { return document.execCommand('copy'); }
    finally { field.remove(); if (previous) previous.focus({ preventScroll: true }); }
  }
  async function copy(text) {
    let ok = true;
    try { await navigator.clipboard.writeText(text); }
    catch { try { ok = legacyCopy(text); } catch { ok = false; } }
    notice(ok ? `복사했습니다: ${text}` : `복사하지 못했습니다. 이 표시를 직접 적어 주세요: ${text}`);
  }

  // ---------- 입력 ----------
  layer.addEventListener('click', e => {
    const g = e.target.closest('.el[data-ref]');
    if (g) copy(g.dataset.ref);
  });
  $('next').addEventListener('click', next);
  $('prev').addEventListener('click', () => go(cur - 1));
  $('font').addEventListener('click', () => {
    const b = document.documentElement.dataset.font === 'b' ? 'a' : 'b';
    document.documentElement.dataset.font = b;
    store.set('chalk:font', b);
    notice(b === 'b' ? '글씨: 나눔손글씨 펜' : '글씨: Gaegu');
  });
  document.documentElement.dataset.font = store.get('chalk:font') || 'a';
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    const onControl = e.target.closest && e.target.closest('button, summary, a, input, textarea, select');
    if (onControl && (e.key === ' ' || e.key === 'Enter')) return; // 버튼 자체의 동작에 맡긴다
    switch (e.key) {
      case ' ': case 'ArrowRight': case 'Enter': e.preventDefault(); next(); break;
      case 'ArrowLeft': case 'Backspace': e.preventDefault(); go(cur - 1); break;
      case 'Home': e.preventDefault(); go(0); break;
      case 'End': e.preventDefault(); go(seq.length); break;
    }
  });

  // ---------- 내용 받기: data.js 가 바뀌면 새 획을 받는다 ----------
  window.__chalk = d => {
    if (D && D.rev === d.rev) return;
    const first = !D, before = seq.length;
    const lastId = cur ? seq[cur - 1].id : null, mainCount = first ? null : mainShown();
    D = d; [W, H] = d.size;
    svg.setAttribute('viewBox', `-22 -26 ${W + 44} ${H + 48}`);
    finish();
    const fresh = buildSeq(mainCount);
    render();
    if (first) cur = Math.min(+store.get(posKey) || 0, seq.length);
    else if (lastId) { const k = seq.findIndex(s => s.id === lastId); cur = k >= 0 ? k + 1 : Math.min(cur, seq.length); }
    view = null; show();
    store.set(posKey, String(cur));
    if (!first) {
      const more = seq.length - before;
      notice(fresh ? '질문의 답이 보드에 도착했습니다. Space 로 봅니다.'
        : more > 0 ? `새 획 ${more}개가 도착했습니다. Space 로 이어 봅니다.` : '보드 내용이 고쳐졌습니다.');
    }
  };
  window.chalkState = () => D && ({ cur, total: seq.length, pane: paneOf(), say: cur ? seq[cur - 1].say : '', answer: cur ? seq[cur - 1].q || '' : '' });
  function load() {
    if (document.hidden && D) return; // 처음 한 번은 가려진 탭에서도 받는다
    const s = document.createElement('script');
    s.src = dataUrl + '?t=' + Date.now();
    s.onload = () => s.remove();
    s.onerror = () => { s.remove(); if (!D) $('say').textContent = '보드 내용 파일을 찾지 못했습니다: ' + dataUrl; };
    document.head.append(s);
  }
  setInterval(load, 1500);
  document.addEventListener('visibilitychange', load);
  load();
})();
