'use strict';

/**
 * static/js/annotations.js -- escaping and the dynamic-CSS coupling.
 *
 * The highlight class is built from annotation.level while the matching CSS
 * rule is built from error_levels.name. Two sources, one token: if they ever
 * stop agreeing, highlights silently lose their colour. Several checks below
 * exist only to pin that agreement down.
 */

const { makeSandbox, Suite } = require('./harness.js');
const { parseElements } = require('./dom.js');

async function manager(levels) {
  const s = makeSandbox('templates/index.html', { errorLevels: levels });
  s.runFile('static/js/annotations.js', ['AnnotationManager']);
  const mgr = new s.sandbox.AnnotationManager({ targetElementId: 'outputText', menuSelector: '.error-right-click-menu' });
  await s.flush();
  return { s, mgr, out: s.doc.getElementById('outputText') };
}

module.exports = async function run() {
  const t = new Suite('annotations.js -- escapare si clase CSS');
  const { s, mgr, out } = await manager();

  // escapeAttr covers the five characters that matter inside a quoted attribute
  t.eq('escapeAttr: ghilimele duble', mgr.escapeAttr('a"b'), 'a&quot;b');
  t.eq('escapeAttr: apostrof', mgr.escapeAttr("a'b"), 'a&#39;b');
  t.eq('escapeAttr: ampersand', mgr.escapeAttr('a&b'), 'a&amp;b');
  t.eq('escapeAttr: paranteze unghiulare', mgr.escapeAttr('<b>'), '&lt;b&gt;');
  t.eq('escapeAttr: ampersandul se escapeaza o singura data', mgr.escapeAttr('&lt;'), '&amp;lt;');
  t.eq('escapeAttr: text curat ramane neatins', mgr.escapeAttr('minor'), 'minor');
  t.eq('escapeAttr: accepta si non-string', mgr.escapeAttr(5), '5');

  // Documents the gap that made the fix necessary: textContent -> innerHTML
  // leaves quotes alone, so escapeHtml alone cannot guard an attribute.
  t.eq('escapeHtml NU escapeaza ghilimelele (de aici a pornit bresa)', mgr.escapeHtml('a"b'), 'a"b');
  t.eq('escapeHtml escapeaza parantezele unghiulare', mgr.escapeHtml('<img>'), '&lt;img&gt;');

  // levelSlug reduces a free-text level name to something safe as a class
  t.eq('levelSlug: scade la litere mici', mgr.levelSlug('Minor'), 'minor');
  t.eq('levelSlug: pastreaza cifre, liniuta si underscore', mgr.levelSlug('level-2_a'), 'level-2_a');
  t.eq('levelSlug: scoate ghilimelele', mgr.levelSlug('a"b'), 'ab');
  t.eq('levelSlug: scoate spatiile', mgr.levelSlug('very bad'), 'verybad');
  t.eq('levelSlug: scoate acoladele si punctul si virgula', mgr.levelSlug('a;}b{c'), 'abc');
  t.eq('levelSlug: scoate parantezele unghiulare', mgr.levelSlug('x"><img>'), 'ximg');
  t.eq('levelSlug: pastreaza diacriticele (clasa ramane lizibila)', mgr.levelSlug('gravã'), 'gravã');
  t.eq('levelSlug: nume integral nevalid da sir gol', mgr.levelSlug('<>"\''), '');

  // --- cuplajul CSS: selectorul si clasa trebuie sa iasa identice ---
  const levels = [{ name: 'minor', color: '#007bff', order: 1 }, { name: 'major', color: '#a13927', order: 2 }];
  mgr.errorLevels = levels;
  mgr.injectStyles();
  const styleEl = s.doc.getElementById('annotation-dynamic-styles');
  t.check('injectStyles creeaza elementul de stil', !!styleEl);
  const css = styleEl ? styleEl.textContent : '';
  t.check('CSS contine selectorul pentru "minor"', css.includes('.highlight-error-level-minor'));
  t.check('CSS contine selectorul pentru "major"', css.includes('.highlight-error-level-major'));

  // un nume de nivel cu caractere speciale nu are voie sa iasa din regula CSS
  mgr.errorLevels = [{ name: 'a;}b{color:red', color: '#000', order: 1 }];
  mgr.injectStyles();
  const dirtyCss = s.doc.getElementById('annotation-dynamic-styles').textContent;
  t.check('numele de nivel trece prin levelSlug si in CSS',
    dirtyCss.includes('.highlight-error-level-abcolorred'));
  t.eq('selectorul generat nu inchide regula mai devreme',
    (dirtyCss.match(/\{/g) || []).length, 1);
  mgr.errorLevels = levels;
  mgr.injectStyles();

  mgr.setText('hello world');
  mgr.setAnnotations([{ start: 0, end: 4, level: 'minor' }]);
  t.check('clasa randata se potriveste cu selectorul CSS',
    out.innerHTML.includes('class="highlight-error-level-minor"'));
  t.check('randarea nu schimba forma clasei fata de versiunea dinainte de corectie',
    out.innerHTML.includes('<span class="highlight-error-level-minor" data-start="0" data-end="4" data-level="minor">hello</span>'));
  t.check('textul din afara adnotarii ramane', out.innerHTML.endsWith(' world'));

  // --- exploatarea propriu-zisa ---
  const payload = 'x"><img src=q onerror=alert(1)>';
  mgr.setText('hello world');
  mgr.setAnnotations([{ start: 0, end: 4, level: payload }]);
  const attacked = out.innerHTML;
  t.check('nu se injecteaza niciun tag <img>', !attacked.includes('<img'));
  // Reparsing is the honest check: escaped or not, what counts is how many
  // tags a browser would end up with.
  const tags = parseElements(attacked, null).map((el) => el.tagName);
  t.eq('HTML-ul randat contine un singur tag', tags.length, 1);
  t.eq('iar acela e span-ul de evidentiere', tags[0], 'SPAN');
  t.check('ghilimelele din nivel ajung escapate in data-level', attacked.includes('&quot;'));
  t.check('clasa generata din payload e curata', attacked.includes('class="highlight-error-level-ximgsrcqonerroralert1"'));
  t.eq('randarea produce exact un <span>', (attacked.match(/<span /g) || []).length, 1);

  const quoteBreak = 'x" onmouseover="alert(1)';
  mgr.setText('hello world');
  mgr.setAnnotations([{ start: 0, end: 4, level: quoteBreak }]);
  const broken = parseElements(out.innerHTML, null);
  t.eq('nicio ghilimea nu deschide un atribut nou', broken.length, 1);
  t.check('payload-ul ramane in intregime valoarea lui data-level',
    broken[0].getAttribute('onmouseover') === null && String(broken[0].getAttribute('data-level')).includes('onmouseover'));

  // text content is escaped too
  mgr.setText('a <script>alert(1)</script> b');
  mgr.setAnnotations([]);
  t.check('textul simplu e escapat', !out.innerHTML.includes('<script'));

  mgr.setText('plain');
  t.eq('fara adnotari se afiseaza textul simplu', out.innerHTML, 'plain');

  return t;
};

if (require.main === module) module.exports().then((t) => process.exit(t.report() ? 0 : 1));
