/* shell.js */
// The page around the board: pane strip, caption band, toolbar, notes drawer, point menu.
// It draws from Chalk.state() on every "show" and sends what the user does through Chalk.link.
(() => {
  'use strict';
  const { t, on, el, rich, store, $ } = Chalk;
  const link = Chalk.link;
  const live = link.mode === 'server';
  const layer = $('layer');
  document.body.dataset.mode = link.mode;

  // ---------- notices and copying ----------
  let noticeTimer = 0, lastNotice = '';
  function notice(msg) {
    clearTimeout(noticeTimer);
    if (msg === lastNotice) msg += ' '; // so a screen reader announces the same text again
    lastNotice = msg;
    $('status').textContent = '';
    setTimeout(() => { $('status').textContent = msg; }, 30); // a timer, not a frame: a background tab still gets the text
    noticeTimer = setTimeout(() => { $('status').textContent = ''; }, 6000);
  }
  Chalk.notice = notice;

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
    notice(t(ok ? 'ui.copied' : 'ui.copyfail', { text }));
  }

  // ---------- pane strip ----------
  const openGroups = new Set();
  function paneButton(p, viewId, isQuestion) {
    const b = el('button', { type: 'button', className: 'thumb' + (isQuestion ? ' q' : ''), textContent: p.title, title: p.title });
    b.ariaPressed = String(p.id === viewId);
    b.dataset.pane = p.id;
    b.addEventListener('click', () => Chalk.view(p.id));
    return b;
  }
  function buildStrip(st) {
    const strip = $('strip'), panes = Chalk.data.panes, reached = Chalk.reached();
    const ids = new Set(panes.map(p => p.id));
    const focused = strip.contains(document.activeElement) ? document.activeElement.dataset : null;
    const nodes = [];
    for (const p of panes) {
      if (p.of && ids.has(p.of)) continue; // a question pane is listed under the pane it came from
      const questions = panes.filter(k => k.of === p.id && reached.has(k.id));
      if (!reached.has(p.id) && !questions.length) continue;
      nodes.push(paneButton(p, st.view, false));
      if (!questions.length) continue;
      if (questions.some(k => k.id === st.view)) openGroups.add(p.id);
      const open = openGroups.has(p.id);
      const stack = el('button', { type: 'button', className: 'qstack', textContent: t('ui.questions', { n: questions.length }) });
      stack.ariaExpanded = String(open);
      stack.dataset.group = p.id;
      stack.addEventListener('click', () => {
        if (!openGroups.delete(p.id)) openGroups.add(p.id);
        buildStrip(Chalk.state());
      });
      nodes.push(stack);
      if (open) nodes.push(...questions.map(k => paneButton(k, st.view, true)));
    }
    strip.replaceChildren(...nodes);
    if (focused) {
      const again = [...strip.children].find(n => (focused.pane && n.dataset.pane === focused.pane) || (focused.group && n.dataset.group === focused.group));
      if (again) again.focus({ preventScroll: true });
    }
    const selected = strip.querySelector('[aria-pressed="true"]');
    if (selected) selected.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' });
    if (stripEdges) {
      stripEdges.disconnect();
      if (strip.firstElementChild) { stripEdges.observe(strip.firstElementChild); stripEdges.observe(strip.lastElementChild); }
    }
  }
  // Where scroll-driven animations are missing, mark which edges of the strip hide more panes.
  const stripEdges = CSS.supports('animation-timeline', 'scroll()') ? null : new IntersectionObserver(entries => {
    const strip = $('strip');
    for (const { target, intersectionRatio } of entries) {
      if (target === strip.firstElementChild) strip.classList.toggle('more-start', intersectionRatio < 1);
      if (target === strip.lastElementChild) strip.classList.toggle('more-end', intersectionRatio < 1);
    }
  }, { root: $('strip'), threshold: 1, rootMargin: '1px' });

  // ---------- caption band ----------
  const sentAnswers = new Map(); // step id -> what the user answered there
  function answerFor(st) {
    if (sentAnswers.has(st.id)) return sentAnswers.get(st.id);
    const a = link.log.find(x => x.type === 'answer' && x.at &&
      (x.at.step ? x.at.step === st.id : x.at.cur === st.cur && x.at.pane === st.pane));
    return a ? (a.dunno ? t('ui.me.dunno') : a.text) : '';
  }
  function showCaption(st) {
    $('q').hidden = !st.q;
    $('q').textContent = st.q ? t('ui.q', { text: st.q }) : '';
    $('say').replaceChildren(...rich(st.cur ? st.say : t('ui.first')));
    $('slip').hidden = !st.ask;
    if (!st.ask) return;
    setAskFree(false);
    const mine = answerFor(st);
    $('ask').replaceChildren(...rich(st.ask));
    $('answer').hidden = !live || !!mine;
    $('askChat').hidden = live;
    $('answered').hidden = !mine;
    $('answered').textContent = mine ? t('ui.ask.sent', { text: mine }) : '';
  }

  // ---------- toolbar ----------
  function buildTimeline(st) {
    $('timeline').replaceChildren(...Chalk.seq.map((s, i) => {
      const b = el('button', { type: 'button', tabIndex: -1 });
      b.className = 'tick' + (i < st.cur ? ' done' : '') + (i === st.cur - 1 ? ' now' : '') + (s.ask ? ' stop' : '') + (s.id[0] === 'a' ? ' ans' : '');
      b.title = t(s.ask ? 'ui.step.ask' : 'ui.step', { n: i + 1 });
      b.setAttribute('aria-label', b.title);
      if (i === st.cur - 1) b.setAttribute('aria-current', 'step');
      b.addEventListener('click', () => Chalk.go(i + 1));
      return b;
    }));
  }
  $('next').addEventListener('click', () => { Chalk.autoplay(false); Chalk.next(); });
  $('prev').addEventListener('click', () => { Chalk.autoplay(false); Chalk.prev(); });
  $('auto').addEventListener('click', () => Chalk.autoplay(!Chalk.autoplaying()));
  on('autoplay', e => { $('auto').ariaPressed = String(e.on); });
  on('userkey', () => Chalk.autoplay(false));
  document.addEventListener('pointerdown', e => { if (!e.target.closest('#auto')) Chalk.autoplay(false); });

  $('font').addEventListener('click', () => {
    const b = document.documentElement.dataset.font === 'b' ? 'a' : 'b';
    document.documentElement.dataset.font = b;
    store.set('chalk:font', b);
    notice(t('ui.font.' + b));
  });
  document.documentElement.dataset.font = store.get('chalk:font') || 'a';

  // One tab stop for the toolbar, arrow keys inside it. Browsers with focusgroup do this themselves.
  const nativeFocusgroup = 'focusGroup' in HTMLElement.prototype;
  if (!nativeFocusgroup) {
    const tools = () => [...$('tools').querySelectorAll('.tool:not([hidden])')];
    const rove = target => tools().forEach(b => { b.tabIndex = b === target ? 0 : -1; });
    const first = () => rove(tools().find(b => b.tabIndex === 0) || tools()[0]);
    $('tools').addEventListener('focusin', e => rove(e.target.closest('.tool')));
    $('tools').addEventListener('keydown', e => {
      const list = tools(), i = list.indexOf(document.activeElement);
      const step = getComputedStyle($('tools')).direction === 'rtl' ? -1 : 1;
      const to = { ArrowRight: i + step, ArrowLeft: i - step, Home: 0, End: list.length - 1 }[e.key];
      if (i < 0 || to == null) return;
      e.preventDefault();
      list[(to + list.length) % list.length].focus();
    });
    Chalk.roveTools = first;
    first();
  }

  // ---------- notes drawer ----------
  function myText(a) {
    if (a.type === 'answer') return a.dunno ? t('ui.me.dunno') : a.text;
    if (a.type === 'point') return a.ref + ' ' + (a.text || t('ui.menu.' + a.kind));
    return a.text;
  }
  const mine = a => el('li', { className: 'me' }, el('div', {}, el('b', { textContent: t('ui.me') }), myText(a)));
  function buildLog(st) {
    const rows = link.log.filter(a => a.at && a.at.cur <= 0).map(mine);
    Chalk.seq.slice(0, st.cur).forEach((s, i) => {
      const b = el('button', { type: 'button' }, ...rich(s.say));
      if (s.ask) b.append(el('span', { className: 'asked', textContent: t('ui.notes.asked') }));
      if (i === st.cur - 1) b.setAttribute('aria-current', 'step');
      b.addEventListener('click', () => Chalk.go(i + 1));
      rows.push(el('li', { className: 's' + (i === st.cur - 1 ? ' now' : '') }, b));
      rows.push(...link.log.filter(a => a.at && a.at.cur === i + 1).map(mine));
    });
    rows.push(...link.log.filter(a => a.at && a.at.cur > st.cur).map(mine));
    if (!rows.length) rows.push(el('li', { className: 'empty', textContent: t('ui.notes.empty') }));
    $('log').replaceChildren(...rows);
    const now = $('log').querySelector('.now');
    if (now && document.body.classList.contains('notes-open')) now.scrollIntoView({ block: 'nearest' });
  }
  function buildItems() {
    const num = g => +(g.dataset.ref.match(/-(\d+) /) || [0, 0])[1];
    const shown = [...layer.querySelectorAll('.pane:not(.off) .el[data-ref]:not(.off)')].sort((a, b) => num(a) - num(b));
    $('items').replaceChildren(...shown.map(g => {
      const b = el('button', { type: 'button', textContent: g.dataset.ref.slice(1, -1) });
      b.addEventListener('click', () => { const r = b.getBoundingClientRect(); pick(g, r.left, r.bottom); });
      for (const [enter, leave] of [['pointerenter', 'pointerleave'], ['focus', 'blur']]) {
        b.addEventListener(enter, () => g.classList.add('lit'));
        b.addEventListener(leave, () => g.classList.remove('lit'));
      }
      return el('li', {}, b);
    }));
  }
  function setNotes(open) {
    document.body.classList.toggle('notes-open', open);
    $('notes').inert = !open;
    $('notesBtn').ariaExpanded = String(open);
    if (open) { buildLog(Chalk.state() || { cur: 0 }); $('notesClose').focus(); }
    else $('notesBtn').focus();
  }
  $('notesBtn').addEventListener('click', () => setNotes(!document.body.classList.contains('notes-open')));
  $('notesClose').addEventListener('click', () => setNotes(false));
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && document.body.classList.contains('notes-open') && !$('menu').matches(':popover-open')) setNotes(false);
  });
  for (const tab of document.querySelectorAll('.notetabs [data-tab]')) {
    tab.addEventListener('click', () => {
      for (const o of document.querySelectorAll('.notetabs [data-tab]')) o.ariaPressed = String(o === tab);
      $('log').hidden = tab.dataset.tab !== 'log';
      $('items').hidden = tab.dataset.tab !== 'items';
    });
  }

  // ---------- sending ----------
  async function send(action) {
    try {
      const out = await link.send(action);
      notice(t(out.listen === 'off' ? 'ui.listen.hint' : 'ui.sent'));
      return out;
    } catch { notice(t('ui.sendfail')); return null; }
  }

  // answering the prediction question
  async function answer(action, shown) {
    const st = Chalk.state();
    if (!(await send(action))) return;
    sentAnswers.set(st.id, shown);
    $('answerText').value = '';
    showCaption(Chalk.state());
  }
  $('answer').addEventListener('submit', e => {
    e.preventDefault();
    const text = $('answerText').value.trim();
    if (!text) { $('answerText').focus(); return; }
    answer({ type: 'answer', text }, text);
  });
  $('dunno').addEventListener('click', () => answer({ type: 'answer', dunno: true }, t('ui.me.dunno')));

  // asking a free question
  function setAskFree(open) {
    $('askfree').hidden = !open;
    $('askToggle').ariaExpanded = String(open);
  }
  $('askToggle').hidden = !live;
  if (Chalk.roveTools) Chalk.roveTools();
  $('askToggle').addEventListener('click', () => {
    const open = $('askfree').hidden;
    if (open && !$('slip').hidden) { $('answerText').focus(); return; } // a question is waiting: answer that first
    setAskFree(open);
    if (open) $('freeText').focus();
  });
  $('askfree').addEventListener('submit', async e => {
    e.preventDefault();
    const text = $('freeText').value.trim();
    if (!text) { $('freeText').focus(); return; }
    if (!(await send({ type: 'ask', text }))) return;
    $('freeText').value = '';
    setAskFree(false);
    $('askToggle').focus();
  });
  $('askfree').addEventListener('keydown', e => { if (e.key === 'Escape') { setAskFree(false); $('askToggle').focus(); } });

  // pointing at a drawing
  const shortRef = ref => '[' + ref.slice(ref.indexOf(' ') + 1); // "[board 1-5 name]" -> "[1-5 name]"
  let picked = null;
  const menu = $('menu'), menuItems = $('menuItems');
  const menuButtons = () => [...menuItems.querySelectorAll('button:not([hidden])')];
  function pick(g, x, y) {
    if (!live) { copy(g.dataset.ref); return; }
    picked = g;
    $('menuRef').textContent = shortRef(g.dataset.ref);
    $('menuText').value = '';
    menuItems.querySelector('[data-kind="origin"]').hidden = g.dataset.type !== 'value';
    menuItems.querySelector('[data-copy="src"]').hidden = !g.dataset.src;
    // The menu is anchored to a zero-size element that we move to the pointer.
    const at = $('menuAt');
    at.style.left = x + 'px';
    at.style.top = y + 'px';
    menu.showPopover({ source: at });
    if (!CSS.supports('position-area', 'block-end')) { // no anchor positioning: place it from script
      const r = menu.getBoundingClientRect();
      menu.style.left = Math.max(8, Math.min(innerWidth - r.width - 8, x + 8)) + 'px';
      menu.style.top = Math.max(8, Math.min(innerHeight - r.height - 8, y + 8)) + 'px';
    }
    $('menuText').focus(); // it is a small dialog: the question field comes first
  }
  layer.addEventListener('click', e => {
    const g = e.target.closest('.el[data-ref]');
    if (g) pick(g, e.clientX, e.clientY);
  });
  menuItems.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || !picked) return;
    menu.hidePopover();
    if (b.dataset.copy === 'src') copy(picked.dataset.src);
    else if (b.dataset.copy === 'ref') copy(picked.dataset.ref);
    else send({ type: 'point', ref: shortRef(picked.dataset.ref), kind: b.dataset.kind });
  });
  // Hover follows focus, so the pointer and the arrow keys highlight the same item.
  menuItems.addEventListener('pointermove', e => {
    const b = e.target.closest('button');
    if (b && b !== document.activeElement) b.focus({ preventScroll: true });
  });
  // Browsers with focusgroup give the items their roles and arrow keys. Elsewhere we do.
  if (!nativeFocusgroup) {
    menuItems.setAttribute('role', 'menu');
    for (const b of menuItems.querySelectorAll('button')) b.setAttribute('role', 'menuitem');
    menuItems.addEventListener('keydown', e => {
      if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
      const items = menuButtons(), i = items.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const to = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1 : (i + (e.key === 'ArrowUp' ? -1 : 1) + items.length) % items.length;
      items[to].focus({ preventScroll: true });
    });
    const oneStop = target => menuButtons().forEach((b, i) => { b.tabIndex = (target ? b === target : i === 0) ? 0 : -1; });
    menuItems.addEventListener('focusin', e => oneStop(e.target.closest('button')));
    menu.addEventListener('toggle', e => { if (e.newState === 'open') oneStop(null); });
  }
  menu.addEventListener('keydown', e => {
    const inField = document.activeElement === $('menuText');
    if (inField && e.key === 'ArrowDown') { e.preventDefault(); menuButtons()[0].focus(); }
    else if (inField && e.key === 'Enter' && !e.isComposing) {
      e.preventDefault();
      const text = $('menuText').value.trim();
      if (!text || !picked) return;
      menu.hidePopover();
      send({ type: 'point', ref: shortRef(picked.dataset.ref), text });
    } else if (e.key === 'Tab' && (e.shiftKey ? inField : !inField)) {
      e.preventDefault(); // Tab leaves: close, and focus goes back to where it was before the menu opened
      menu.hidePopover();
    }
  });

  // ---------- link state ----------
  function showLink() {
    $('listen').hidden = !live;
    $('listen').dataset.state = link.listen;
    $('listen').lastElementChild.textContent = t('ui.listen.' + link.listen);
    $('wait').hidden = !(link.pending.size && link.listen !== 'off');
  }
  on('listen', showLink);
  on('pending', showLink);
  on('log', () => { const st = Chalk.state(); if (st) { buildLog(st); showCaption(st); } });
  on('offline', () => notice(t('ui.offline')));
  on('nodata', url => { $('say').textContent = t('ui.nodata', { url }); });

  // ---------- board content ----------
  on('data', info => {
    const D = Chalk.data;
    $('title').textContent = D.title;
    $('legend').hidden = !Chalk.seq.some(s => s.draw.some(e => e.state !== 'base'));
    $('stale').textContent = D.stale.length ? t('ui.stale', { n: D.stale.length, files: D.stale.join(', ') }) : '';
    if (!info.first) notice(info.fresh ? t('ui.new.answer') : info.more > 0 ? t('ui.new.strokes', { n: info.more }) : t('ui.new.changed'));
  });
  on('show', st => {
    buildStrip(st);
    showCaption(st);
    buildTimeline(st);
    buildLog(st);
    buildItems();
    $('count').textContent = t('ui.count', { cur: st.cur, total: st.total });
    document.title = t('ui.title', { title: Chalk.data.title, cur: st.cur, total: st.total });
  });
  showLink();
})();
