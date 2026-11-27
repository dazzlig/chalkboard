/* core.js */
// The one global the board parts share: words, events, and small DOM helpers.
window.Chalk = (() => {
  'use strict';
  const strings = window.__chalkI18n || {};
  const handlers = {};

  // The text for a key in the board's language. {name} is filled from vars.
  function t(key, vars) {
    const text = key in strings ? strings[key] : key;
    return text.replace(/\{(\w+)\}/g, (whole, name) => (vars && name in vars ? vars[name] : whole));
  }

  function on(event, fn) { (handlers[event] = handlers[event] || []).push(fn); }
  function emit(event, detail) { for (const fn of handlers[event] || []) fn(detail); }

  function el(tag, props, ...kids) {
    const node = Object.assign(document.createElement(tag), props || {});
    node.append(...kids);
    return node;
  }

  // Text with `code` between backticks, as nodes.
  function rich(text) {
    return String(text).split('`').map((part, i) => (i % 2 ? el('code', { textContent: part }) : part));
  }

  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* the board works without storage */ } },
  };

  // Fill the fixed words written in board.html as data-t attributes.
  function applyStatic(root) {
    for (const n of root.querySelectorAll('[data-t]')) n.textContent = t(n.dataset.t);
    for (const [attr, name] of [['tLabel', 'aria-label'], ['tTitle', 'title'], ['tPlaceholder', 'placeholder']]) {
      for (const n of root.querySelectorAll('[data-' + attr.replace(/[A-Z]/g, c => '-' + c.toLowerCase()) + ']')) n.setAttribute(name, t(n.dataset[attr]));
    }
  }
  applyStatic(document);

  return { strings, t, on, emit, el, rich, store, $: id => document.getElementById(id) };
})();
