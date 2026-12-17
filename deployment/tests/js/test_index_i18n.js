'use strict';

/**
 * templates/index.html -- setLang.
 *
 * setLang walks arrays of ids and writes into whatever getElementById returns,
 * with no null guard. One id without an element and the function throws
 * part-way through, leaving the whole page in the previous language. The
 * checks below pin that down, including a positive control that proves this
 * suite would actually notice.
 */

const { makeSandbox, Suite, inlineScript } = require('./harness.js');

const SRC = inlineScript('templates/index.html');
const LANGS = ['ron', 'en', 'rup'];

function idsArrays() {
  return [...SRC.matchAll(/ids\s*=\s*\[([^\]]*)\]/g)]
    .map((m) => [...m[1].matchAll(/"([^"]+)"/g)].map((x) => x[1]));
}

// the page also has a `messages` object keyed by language, so the dictionaries
// are read from the `contents` literal only
const CONTENTS = SRC.slice(SRC.indexOf('let contents = {'));

function dictKeys(lang) {
  const m = new RegExp('"' + lang + '":\\s*\\{([^}]*)\\}').exec(CONTENTS);
  // keys are quoted either way in this file, and only ever identifiers
  return m ? [...m[1].matchAll(/^\s*["']([\w-]+)["']\s*:/gm)].map((x) => x[1]) : [];
}

function boot() {
  const s = makeSandbox('templates/index.html');
  s.runFile('static/js/annotations.js', ['AnnotationManager']);
  s.runInline('templates/index.html', ['setLang']);
  return s;
}

module.exports = async function run() {
  const t = new Suite('index.html -- traducerea interfetei');
  const [mainIds, starIds] = idsArrays();
  const placeholderIds = [...(/placeholderIds\s*=\s*\[([^\]]*)\]/.exec(SRC) || [, ''])[1]
    .matchAll(/"([^"]+)"/g)].map((x) => x[1]);
  t.check('lista de placeholder-uri a fost gasita', placeholderIds.length > 0);

  t.check('exista doua bucle de traducere, nu trei', idsArrays().length === 2);
  t.check('cheile butoanelor de link sunt in lista principala',
    mainIds.includes('public-url') && mainIds.includes('private-url'));
  t.eq('o singura cautare dupa label[for=...], cea pentru stele',
    (SRC.match(/label\[for=/g) || []).length, 1);

  // dictionarele trebuie sa acopere exact aceleasi chei
  const keys = Object.fromEntries(LANGS.map((l) => [l, dictKeys(l)]));
  t.check('dictionarul roman a fost gasit', keys.ron.length > 0);
  for (const lang of ['en', 'rup']) {
    const missing = keys.ron.filter((k) => !keys[lang].includes(k));
    const extra = keys[lang].filter((k) => !keys.ron.includes(k));
    t.eq(`dictionarul ${lang} nu are chei lipsa`, missing.join(','), '');
    t.eq(`dictionarul ${lang} nu are chei in plus`, extra.join(','), '');
  }
  for (const lang of LANGS) {
    const missing = mainIds.concat(starIds, ['outputText']).filter((id) => !keys[lang].includes(id));
    t.eq(`dictionarul ${lang} acopera toate id-urile traduse`, missing.join(','), '');
  }

  // fiecare id trebuie sa existe in pagina, altfel setLang arunca
  {
    const d = boot().doc;
    const missingIds = mainIds.filter((id) => !d.getElementById(id));
    t.eq('toate id-urile din bucla principala exista in pagina', missingIds.join(','), '');
    const missingLabels = starIds.filter((id) => !d.querySelector(`label[for='${id}']`));
    t.eq('toate etichetele de stele exista', missingLabels.join(','), '');
  }

  // comutarea propriu-zisa, pe toate cele trei limbi
  for (const lang of LANGS) {
    const s = boot();
    const d = s.doc;
    let threw = null;
    try { s.sandbox.setLang(lang); } catch (e) { threw = e.message; }
    t.eq(`setLang('${lang}') nu arunca`, threw, null);

    const texts = mainIds
      .filter((id) => !placeholderIds.includes(id))
      .map((id) => ({ id, text: d.getElementById(id).textContent }));
    t.eq(`setLang('${lang}') nu lasa niciun text "undefined"`,
      texts.filter((x) => x.text === 'undefined').map((x) => x.id).join(','), '');
    t.eq(`setLang('${lang}') nu lasa niciun text gol`,
      texts.filter((x) => !x.text).map((x) => x.id).join(','), '');
    // the last id proves the loop ran to the end rather than throwing part-way
    const lastId = mainIds[mainIds.length - 1];
    const lastEl = d.getElementById(lastId);
    const lastValue = placeholderIds.includes(lastId) ? lastEl.getAttribute('placeholder') : lastEl.textContent;
    t.eq(`setLang('${lang}') ajunge la ultimul id (${lastId})`,
      !!lastValue && lastValue !== 'undefined', true);

    for (const id of placeholderIds) {
      t.check(`${id} primeste placeholder in ${lang}`, !!d.getElementById(id).getAttribute('placeholder'));
    }
    // the address is required, so no wording may still promise otherwise
    t.check(`placeholderul de email nu mai zice "optional" in ${lang}`,
      !/op[tțs]+ional/i.test(d.getElementById('email').getAttribute('placeholder')));
    t.check(`outputText primeste data-placeholder in ${lang}`,
      !!d.getElementById('outputText').getAttribute('data-placeholder'));
    const starTitles = starIds.map((id) => d.querySelector(`label[for='${id}']`).getAttribute('title'));
    t.eq(`stelele primesc title in ${lang}`,
      starTitles.filter((x) => !x || x === 'undefined').length, 0);
    t.eq(`titlul primei stele e tradus in ${lang}`, starTitles[0],
      { ron: '1 stea', rup: '1 steauã', en: '1 star' }[lang]);
  }

  // iconitele stau pe ancora, textul pe span -- altfel traducerea le-ar sterge
  {
    const s = boot();
    s.sandbox.setLang('ron');
    const link = s.doc.getElementById('private-url-link');
    t.check('iconita de editare supravietuieste traducerii', !!link.querySelector('i'));
    t.eq('eticheta tradusa nu se termina cu doua puncte',
      /:$/.test(s.doc.getElementById('private-url').textContent), false);
    t.eq('textul romanesc al butonului de editare',
      s.doc.getElementById('private-url').textContent, 'Editează review-ul');
  }

  // control pozitiv: fara elementul lipsa, suita de mai sus n-ar demonstra nimic
  {
    const s = boot();
    s.doc._byId.delete('private-url');
    let threw = false;
    try { s.sandbox.setLang('ron'); } catch (e) { threw = true; }
    t.check('control: un id lipsa chiar face setLang sa arunce', threw);
    t.eq('control: iar paginile raman netraduse pana la capat',
      s.doc.getElementById('public-url').textContent, 'Vezi review-ul lăsat');
  }

  return t;
};

if (require.main === module) module.exports().then((t) => process.exit(t.report() ? 0 : 1));
