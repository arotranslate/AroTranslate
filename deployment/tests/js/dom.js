'use strict';

/**
 * A DOM shim just large enough to run the application's real scripts.
 *
 * It parses the shipped HTML into a tree and serves elements by id, class and
 * attribute. There is no layout, no CSS cascade and no event bubbling -- only
 * what the handlers under test actually touch.
 */

function escapeText(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function stripTags(s) {
  return String(s).replace(/<[^>]*>/g, '');
}

class El {
  constructor(tagName, attrs, doc) {
    this.tagName = String(tagName || 'div').toUpperCase();
    this.attributes = Object.assign({}, attrs || {});
    this.children = [];
    this.style = {};
    this.dataset = {};
    this._handlers = {};
    this._mode = 'text';
    this._text = '';
    this._html = '';
    this._doc = doc || null;
    this.value = this.attributes.value !== undefined ? this.attributes.value : '';
    this.checked = 'checked' in this.attributes;
    this.disabled = 'disabled' in this.attributes;
    this.href = this.attributes.href || '';
  }

  get id() { return this.attributes.id || ''; }
  set id(v) {
    this.attributes.id = String(v);
    if (this._doc) this._doc._byId.set(String(v), this);
  }

  get className() { return this.attributes.class || ''; }
  set className(v) { this.attributes.class = String(v); }

  // textContent and innerHTML mirror how a browser round-trips them: text set
  // through textContent comes back from innerHTML with &, < and > escaped --
  // and nothing else. That omission is what escapeAttr exists to cover.
  get textContent() { return this._mode === 'html' ? stripTags(this._html) : this._text; }
  set textContent(v) { this._mode = 'text'; this._text = String(v); }

  get innerHTML() { return this._mode === 'html' ? this._html : escapeText(this._text); }
  set innerHTML(v) { this._mode = 'html'; this._html = String(v); }

  setAttribute(k, v) { this.attributes[k] = String(v); if (k === 'href') this.href = String(v); }
  getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null; }
  hasAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attributes, k); }
  removeAttribute(k) { delete this.attributes[k]; }

  appendChild(child) { this.children.push(child); if (this._doc) this._doc._all.push(child); return child; }
  remove() { if (this._doc) this._doc._detach(this); }

  addEventListener(ev, fn) { (this._handlers[ev] = this._handlers[ev] || []).push(fn); }
  dispatch(ev, payload) {
    const list = this._handlers[ev] || [];
    for (const fn of list) fn.call(this, payload || { target: this, preventDefault() {}, stopPropagation() {} });
    return list.length;
  }
  click(payload) { return this.dispatch('click', payload); }

  select() { this._selected = true; }
  focus() {}

  get descendants() {
    const out = [];
    const walk = (el) => el.children.forEach((c) => { out.push(c); walk(c); });
    walk(this);
    return out;
  }
  querySelector(sel) { return this._doc ? this._doc._match(sel, this.descendants)[0] || null : null; }
  querySelectorAll(sel) { return this._doc ? this._doc._match(sel, this.descendants) : []; }
}

const VOID_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
  'link', 'meta', 'param', 'source', 'track', 'wbr']);

function parseAttrs(src) {
  const attrs = {};
  const re = /([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>`]+)))?/g;
  let a;
  while ((a = re.exec(src)) !== null) {
    attrs[a[1]] = a[2] !== undefined ? a[2] : a[3] !== undefined ? a[3] : a[4] !== undefined ? a[4] : '';
  }
  return attrs;
}

function parseStyle(src) {
  const out = {};
  for (const part of String(src || '').split(';')) {
    const i = part.indexOf(':');
    if (i < 0) continue;
    const prop = part.slice(0, i).trim().replace(/-([a-z])/g, (_, c) => c.toUpperCase());
    if (prop) out[prop] = part.slice(i + 1).trim();
  }
  return out;
}

/** Parse HTML into a tree and return every element in document order. */
function parseElements(html, doc) {
  const out = [];
  const root = new El('root', {}, doc);
  const stack = [root];
  const re = /<!--[\s\S]*?-->|<!DOCTYPE[^>]*>|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:[^<>"']|"[^"]*"|'[^']*')*)>/gi;
  let last = 0;
  let m;
  const addText = (text) => {
    if (!text) return;
    for (let i = 1; i < stack.length; i++) stack[i]._text += text;
  };

  while ((m = re.exec(html)) !== null) {
    addText(html.slice(last, m.index));
    last = re.lastIndex;

    if (m[1]) {
      for (let i = stack.length - 1; i > 0; i--) {
        if (stack[i].tagName === m[1].toUpperCase()) { stack.length = i; break; }
      }
      continue;
    }
    if (!m[2]) continue;

    const tag = m[2];
    const attrSrc = m[3] || '';
    const el = new El(tag, parseAttrs(attrSrc), doc);
    if (el.attributes.style) el.style = parseStyle(el.attributes.style);
    stack[stack.length - 1].children.push(el);
    out.push(el);

    const lower = tag.toLowerCase();
    if (lower === 'script' || lower === 'style') {
      const close = new RegExp('</' + lower + '\\s*>', 'i').exec(html.slice(re.lastIndex));
      if (close) { re.lastIndex += close.index + close[0].length; last = re.lastIndex; }
      continue;
    }
    if (!VOID_TAGS.has(lower) && !/\/\s*$/.test(attrSrc)) stack.push(el);
  }
  addText(html.slice(last));
  return out;
}

class Document {
  constructor(html) {
    this._all = [];
    this._byId = new Map();
    this.head = new El('head', {}, this);
    this.body = new El('body', {}, this);
    this._all.push(this.head, this.body);
    if (html) {
      for (const el of parseElements(html, this)) {
        this._all.push(el);
        if (el.attributes.id && !this._byId.has(el.attributes.id)) this._byId.set(el.attributes.id, el);
      }
    }
    this._handlers = {};
    this.location = { origin: 'http://localhost:5003' };
  }

  _detach(el) {
    const i = this._all.indexOf(el);
    if (i >= 0) this._all.splice(i, 1);
    if (el.attributes.id) this._byId.delete(el.attributes.id);
  }

  createElement(tag) { return new El(tag, {}, this); }
  createRange() { return { selectNodeContents() {} }; }

  getElementById(id) { return this._byId.get(id) || null; }

  addEventListener(ev, fn) { (this._handlers[ev] = this._handlers[ev] || []).push(fn); }
  execCommand() { return true; }

  /** Supports the selector shapes the application actually uses. */
  _match(sel, pool) {
    const list = pool || this._all;
    const s = String(sel).trim();
    let wantChecked = false;
    let core = s;
    if (core.endsWith(':checked')) { wantChecked = true; core = core.slice(0, -':checked'.length); }

    let test;
    const idM = /^#([-\w]+)$/.exec(core);
    const clsM = /^\.([-\w]+)$/.exec(core);
    const attrM = /^([a-zA-Z][\w-]*)?\[([-\w]+)=["']?([^\]"']*)["']?\]$/.exec(core);
    const tagM = /^([a-zA-Z][\w-]*)$/.exec(core);

    if (idM) test = (el) => el.attributes.id === idM[1];
    else if (clsM) test = (el) => String(el.attributes.class || '').split(/\s+/).includes(clsM[1]);
    else if (attrM) test = (el) => (!attrM[1] || el.tagName === attrM[1].toUpperCase()) && el.getAttribute(attrM[2]) === attrM[3];
    else if (tagM) test = (el) => el.tagName === tagM[1].toUpperCase();
    else test = () => false;

    return list.filter((el) => test(el) && (!wantChecked || el.checked === true));
  }

  querySelector(sel) { return this._match(sel)[0] || null; }
  querySelectorAll(sel) { return this._match(sel); }
}

module.exports = { Document, El, escapeText, stripTags, parseElements, parseAttrs };
