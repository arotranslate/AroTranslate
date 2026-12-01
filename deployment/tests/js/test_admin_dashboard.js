'use strict';

/**
 * templates/admin_dashboard.html.
 *
 * The dashboard carries its own copy of the escaping helpers, so it needs its
 * own checks: a fix applied only to annotations.js would leave the admin page
 * -- the one session worth stealing -- still exposed.
 */

const { makeSandbox, Suite, inlineScript } = require('./harness.js');

const SRC = inlineScript('templates/admin_dashboard.html');

function boot() {
  const s = makeSandbox('templates/admin_dashboard.html');
  s.runInline('templates/admin_dashboard.html',
    ['escapeHtml', 'escapeAttr', 'levelSlug', 'highlightAnnotations']);
  return s;
}

module.exports = async function run() {
  const t = new Suite('admin_dashboard.html -- escapare si sesiune');
  const s = boot();
  const { escapeAttr, levelSlug, highlightAnnotations } = s.sandbox;

  t.eq('escapeAttr exista pe dashboard', typeof escapeAttr, 'function');
  t.eq('levelSlug exista pe dashboard', typeof levelSlug, 'function');

  t.eq('escapeAttr: ghilimele duble', escapeAttr('a"b'), 'a&quot;b');
  t.eq('escapeAttr: apostrof', escapeAttr("a'b"), 'a&#39;b');
  t.eq('escapeAttr: ampersand', escapeAttr('a&b'), 'a&amp;b');
  t.eq('escapeAttr: paranteze unghiulare', escapeAttr('<i>'), '&lt;i&gt;');
  t.eq('levelSlug: scade la litere mici', levelSlug('Major'), 'major');
  t.eq('levelSlug: scoate ce nu e litera sau cifra', levelSlug('a"> <b'), 'ab');
  t.eq('levelSlug: pastreaza diacriticele', levelSlug('gravã'), 'gravã');

  // acelasi payload ca pe pagina publica, aici in sesiunea adminului
  const payload = 'x"><img src=q onerror=alert(1)>';
  const html = highlightAnnotations('hello world', [{ start: 0, end: 4, level: payload }]);
  t.check('nu se injecteaza tag <img> in dashboard', !html.includes('<img'));
  t.check('ghilimelele ajung escapate in atributul title', html.includes('&quot;'));
  t.check('clasa de nivel e curata', html.includes('level-ximgsrcqonerroralert1'));
  t.eq('rezultatul contine un singur span', (html.match(/<span /g) || []).length, 1);

  const clean = highlightAnnotations('hello world', [{ start: 0, end: 4, level: 'minor' }]);
  t.check('un nivel normal da aceeasi clasa ca inainte de corectie', clean.includes('annotation-highlight level-minor'));
  t.check('titlul descrie pozitia', clean.includes('title="minor error: position 0-4"'));
  t.check('textul din afara adnotarii ramane', clean.includes('world'));
  t.eq('fara adnotari se intoarce textul escapat', highlightAnnotations('a <b>', []), 'a &lt;b&gt;');

  // cererile spre API trebuie sa ceara JSON, ca serverul sa raspunda 401, nu HTML de login
  t.eq('ambele cereri spre /annotations cer JSON',
    (SRC.match(/Accept:\s*["']application\/json["']/g) || []).length, 2);
  t.eq('ambele cereri trateaza 401 separat',
    (SRC.match(/response\.status === 401/g) || []).length, 2);
  t.check('mesajul de sesiune expirata e explicit', SRC.includes('session has expired'));
  t.eq('nicio cerere spre /annotations nu a ramas fara antet',
    (SRC.match(/fetch\(\s*[`"']\/annotations/g) || []).length, 2);

  // clasele CSS generate trebuie sa foloseasca acelasi slug ca randarea
  t.eq('CSS-ul dinamic trece numele prin levelSlug',
    (SRC.match(/level-\$\{levelSlug\(level\.name\)\}/g) || []).length, 2);

  return t;
};

if (require.main === module) module.exports().then((t) => process.exit(t.report() ? 0 : 1));
