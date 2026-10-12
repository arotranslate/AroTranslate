'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { Document } = require('./dom.js');

const ROOT = path.resolve(__dirname, '..', '..');

function read(rel) {
  return fs.readFileSync(path.join(ROOT, rel), 'utf8');
}

/** The one inline <script> of a template, with Jinja expressions neutralised. */
function inlineScript(rel) {
  const html = read(rel);
  const blocks = [];
  const re = /<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    const type = /\btype\s*=\s*["']([^"']+)["']/.exec(m[1]);
    if (type && !/javascript|module/i.test(type[1])) continue;  // data blocks are not code
    blocks.push(m[2]);
  }
  if (!blocks.length) throw new Error(`no inline script in ${rel}`);
  return blocks.join('\n;\n').replace(/\{\{[^}]*\}\}/g, 'JINJA_PLACEHOLDER');
}

function jqueryShim(doc) {
  const wrap = (els) => ({
    length: els.length,
    on(ev, fn) { els.forEach((el) => el.addEventListener(ev, fn)); return this; },
    ready(fn) { fn(); return this; },
    text(v) { if (v === undefined) return els[0] ? els[0].textContent : ''; els.forEach((e) => { e.textContent = v; }); return this; },
    data(k, v) { if (v === undefined) return els[0] ? els[0].getAttribute('data-' + k) : null; els.forEach((e) => e.setAttribute('data-' + k, v)); return this; },
    closest() { return wrap(els); },
    find() { return wrap(els); },
    css() { return this; },
    attr(k, v) { if (v === undefined) return els[0] ? els[0].getAttribute(k) : null; els.forEach((e) => e.setAttribute(k, v)); return this; },
    hasClass() { return false; },
    addClass() { return this; },
    removeClass() { return this; },
  });
  return function $(target) {
    if (target === doc || target === undefined) return wrap([]);
    if (typeof target === 'string') return wrap(doc.querySelectorAll(target));
    return wrap([target]);
  };
}

/**
 * Build a sandbox around a parsed template and run scripts inside it.
 * `exposeNames` are re-exported because top-level class/const/let bindings
 * never land on the global object.
 */
function makeSandbox(templateRel, opts) {
  opts = opts || {};
  const doc = templateRel ? new Document(read(templateRel)) : new Document('');

  const calls = { fetch: [], clipboard: [], alerts: [], turnstile: [], timeouts: [] };
  let selection = { isCollapsed: true, rangeCount: 0, removeAllRanges() {}, addRange() {}, toString() { return ''; } };

  const errorLevels = opts.errorLevels || [
    { name: 'minor', color: '#007bff', order: 1 },
    { name: 'major', color: '#a13927', order: 2 },
  ];

  const sandbox = {
    document: doc,
    console: { log() {}, error() {}, warn() {} },
    setTimeout: (fn, ms) => { calls.timeouts.push({ fn, ms }); return calls.timeouts.length; },
    clearTimeout: () => {},
    alert: (msg) => calls.alerts.push(msg),
    navigator: { clipboard: { writeText: (t) => { calls.clipboard.push(t); return Promise.resolve(); } } },
    turnstile: {
      render: (sel, options) => { calls.turnstile.push({ action: 'render', sel, options }); return 'widget-1'; },
      reset: (id) => { calls.turnstile.push({ action: 'reset', id }); },
    },
    fetch: (url, init) => {
      calls.fetch.push({ url, init });
      if (opts.fetch) return opts.fetch(url, init);
      if (String(url).includes('/error-levels')) {
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ error_levels: errorLevels }) });
      }
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) });
    },
  };
  sandbox.window = {
    document: doc,
    location: doc.location,
    getSelection: () => selection,
    addEventListener() {},
  };
  sandbox.globalThis = sandbox;
  sandbox.$ = jqueryShim(doc);
  sandbox.jQuery = sandbox.$;
  vm.createContext(sandbox);

  return {
    doc,
    calls,
    sandbox,
    setSelection(s) { selection = s; },
    run(code, names) {
      const tail = (names || []).map((n) => `;try{globalThis.${n}=${n}}catch(e){}`).join('');
      return vm.runInContext(code + tail, sandbox, { filename: 'shipped.js' });
    },
    runFile(rel, names) { return this.run(read(rel), names); },
    runInline(rel, names) { return this.run(inlineScript(rel), names); },
    async flush(n) {
      for (let i = 0; i < (n || 4); i++) await new Promise((r) => setImmediate(r));
    },
  };
}

class Suite {
  constructor(name) {
    this.name = name;
    this.passed = 0;
    this.failures = [];
  }
  check(label, cond) {
    if (cond) this.passed++;
    else this.failures.push(label);
    return !!cond;
  }
  eq(label, actual, expected) {
    const ok = Object.is(actual, expected);
    if (ok) this.passed++;
    else this.failures.push(`${label}\n      asteptat: ${JSON.stringify(expected)}\n      primit:   ${JSON.stringify(actual)}`);
    return ok;
  }
  report() {
    const total = this.passed + this.failures.length;
    if (this.failures.length === 0) {
      console.log(`  OK  ${this.name}  (${this.passed}/${total})`);
      return true;
    }
    console.log(`  FAIL ${this.name}  (${this.passed}/${total})`);
    for (const f of this.failures) console.log(`    - ${f}`);
    return false;
  }
}

module.exports = { ROOT, read, inlineScript, makeSandbox, Suite };
