/* link.js */
// Gets board content into the page and sends what the user does back.
//   mode "server": the page came from the local board server. Live both ways.
//   mode "file":   the page was opened as a file (or from any other host). Read-only;
//                  it re-reads the content file every 1.5 s like chalkboard 1.0.
//   events: "nodata" url     the content file could not be loaded at all
//           "listen" {state} the AI is waiting ("on"), drawing ("busy"), or away ("off")
//           "pending" {size, sent}  actions that still wait for an answer
//           "log"            the list of the user's own actions changed
//           "offline"        the server stopped answering; the board is read-only until it is opened again
(() => {
  'use strict';
  const { emit, on } = Chalk;
  const base = location.href.split(/[?#]/)[0];
  const dataUrl = base.replace(/\.html?$/, '.data.js');
  let got = false;

  window.__chalk = d => { got = true; Chalk.load(d); };

  function reload() {
    const s = document.createElement('script');
    s.src = dataUrl + '?t=' + Date.now();
    s.onload = () => s.remove();
    s.onerror = () => { s.remove(); if (!got) emit('nodata', dataUrl); };
    document.head.append(s);
  }

  const served = /^https?:$/.test(location.protocol) && location.pathname.startsWith('/b/');
  const link = Chalk.link = {
    mode: served ? 'server' : 'file',
    listen: 'off',
    pending: new Set(),
    log: [],
    reload,
    send: () => Promise.reject(new Error('read-only board')),
  };

  // Polling. In server mode it runs only while the event stream is down.
  let polling = 0;
  function poll(run) {
    clearInterval(polling);
    polling = run ? setInterval(() => { if (!(document.hidden && got)) reload(); }, 1500) : 0;
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden && polling) reload(); });

  if (!served) {
    poll(true);
    reload(); // the first load happens even in a hidden tab
    return;
  }

  // ---------- server mode ----------
  const api = location.pathname.replace(/^\/b\//, '/api/').replace(/\.html?$/, '');

  function setListen(state) {
    if (state === link.listen) return;
    link.listen = state;
    emit('listen', { state });
  }

  link.send = async action => {
    const st = Chalk.state() || { view: '', cur: 0, total: 0, id: '' };
    const body = { ...action, at: { pane: st.view, cur: st.cur, total: st.total, step: st.id } };
    const r = await fetch(api + '/act', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error('the server refused the action: ' + r.status);
    const out = await r.json();
    link.log.push({ ...body, id: out.id });
    emit('log', null);
    link.pending.add(out.id);
    setListen(out.listen);
    emit('pending', { size: link.pending.size, sent: true });
    return out;
  };

  // An action stops waiting when its answer arrives (answers[].re) or when the lecture moves on (more main strokes).
  let mainSteps = -1;
  on('data', () => {
    const D = Chalk.data, before = link.pending.size;
    for (const a of D.answers || []) link.pending.delete(a.re);
    if (mainSteps >= 0 && D.steps.length > mainSteps) link.pending.clear();
    mainSteps = D.steps.length;
    if (link.pending.size !== before) emit('pending', { size: link.pending.size, sent: false });
  });

  fetch(api + '/user').then(r => (r.ok ? r.json() : { log: [] })).then(u => {
    link.log = Array.isArray(u.log) ? u.log : [];
    emit('log', null);
  }, () => {});

  let online = false;
  const stream = new EventSource(api + '/events');
  stream.addEventListener('data', reload);
  stream.addEventListener('listen', e => setListen(JSON.parse(e.data).state));
  stream.onopen = () => { online = true; poll(false); };
  stream.onerror = () => {
    if (online) emit('offline', null);
    online = false;
    setListen('off');
    poll(true); // keep reading the content file if anything still serves it
  };
  reload();
})();
