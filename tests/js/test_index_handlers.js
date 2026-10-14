'use strict';

/**
 * templates/index.html -- the inline handlers, run as shipped.
 *
 * Covers the three data bugs (rating sent as text, duplicate submissions, a
 * submit button that stayed disabled) and the swap behaviour, which users
 * notice immediately when it regresses.
 */

const { makeSandbox, Suite } = require('./harness.js');

function boot(opts) {
  opts = opts || {};
  const s = makeSandbox('templates/index.html', opts);
  // the page reads the already-confirmed addresses out of a JSON data block
  s.doc.getElementById('verified-emails').textContent = JSON.stringify(opts.verified || []);
  s.runFile('static/js/annotations.js', ['AnnotationManager']);
  s.runInline('templates/index.html',
    ['setLang', 'resetFeedbackArea', 'annotationManager', 'emailIsConfirmed', 'refreshVerifyArea']);
  return s;
}

function jsonResponse(body, ok, status) {
  return Promise.resolve({ ok: ok !== false, status: status || 200, json: () => Promise.resolve(body) });
}

module.exports = async function run() {
  const t = new Suite('index.html -- handlere');

  // ---------- schimbarea sensului ----------
  {
    const s = boot();
    await s.flush();
    const d = s.doc;
    d.getElementById('inputText').value = 'bunã dzua';
    d.getElementById('dropdownInputLanguage').textContent = 'Aromanian';
    d.getElementById('dropdownInputLanguage').setAttribute('data-value', 'rup');
    d.getElementById('dropdownOutputLanguage').textContent = 'Romanian';
    d.getElementById('dropdownOutputLanguage').setAttribute('data-value', 'ron');
    s.sandbox.annotationManager.setText('buna ziua');
    d.getElementById('translate_time').textContent = '0.4s';
    d.getElementById('annotation-hint').style.display = 'block';

    d.getElementById('swapButton').click();

    t.eq('textul sursa ramane dupa schimbarea sensului', d.getElementById('inputText').value, 'bunã dzua');
    t.eq('limba sursa devine cea de destinatie', d.getElementById('dropdownInputLanguage').textContent, 'Romanian');
    t.eq('limba destinatie devine cea sursa', d.getElementById('dropdownOutputLanguage').textContent, 'Aromanian');
    t.eq('data-value sursa s-a schimbat', d.getElementById('dropdownInputLanguage').getAttribute('data-value'), 'ron');
    t.eq('data-value destinatie s-a schimbat', d.getElementById('dropdownOutputLanguage').getAttribute('data-value'), 'rup');
    t.eq('traducerea veche se sterge (nu mai corespunde sensului)', s.sandbox.annotationManager.getText(), '');
    t.eq('durata traducerii se sterge', d.getElementById('translate_time').textContent, '');
    t.eq('indicatia de adnotare se ascunde', d.getElementById('annotation-hint').style.display, 'none');
    t.eq('diacriticele apar cand sursa devine aromana', d.getElementById('diacritics').style.display, 'block');
  }

  // ---------- curatarea zonei de recenzie ----------
  {
    const s = boot();
    await s.flush();
    const d = s.doc;
    d.getElementById('feedback').value = 'ceva';
    d.getElementById('email').value = 'a@b.ro';
    d.getElementById('star4').checked = true;
    d.querySelector('.hidden-urls').style.display = 'flex';
    d.getElementById('submitFeedback').disabled = true;

    s.sandbox.resetFeedbackArea();

    t.eq('resetul goleste comentariul', d.getElementById('feedback').value, '');
    t.eq('resetul goleste emailul', d.getElementById('email').value, '');
    t.eq('resetul debifeaza stelele', d.querySelectorAll('input[name="rate"]').filter((i) => i.checked).length, 0);
    t.eq('resetul ascunde butoanele de link', d.querySelector('.hidden-urls').style.display, 'none');
    t.eq('resetul redeschide butonul de trimitere', d.getElementById('submitFeedback').disabled, false);
  }

  // ---------- regresia raportata: butonul ramanea blocat ----------
  {
    const s = boot({ fetch: (url) => (String(url).includes('/error-levels') ? jsonResponse({ error_levels: [] }) : jsonResponse({ translated_text: 'x', time: 0.1 })) });
    await s.flush();
    const d = s.doc;
    d.getElementById('submitFeedback').disabled = true;
    d.getElementById('feedback').value = 'recenzie veche';
    d.getElementById('translate-button').click();
    await s.flush();
    t.eq('o traducere noua redeschide butonul de trimitere', d.getElementById('submitFeedback').disabled, false);
    t.eq('o traducere noua goleste comentariul vechi', d.getElementById('feedback').value, '');
  }

  // ---------- trimiterea dubla ----------
  {
    const s = boot({ verified: ['a@b.ro'] });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'a@b.ro';
    const btn = d.getElementById('submitFeedback');

    btn.click();
    t.eq('primul click blocheaza butonul', btn.disabled, true);
    t.eq('primul click deschide captcha o singura data', s.calls.turnstile.length, 1);

    btn.click();
    t.eq('al doilea click, cat butonul e blocat, nu face nimic', s.calls.turnstile.length, 1);

    const opts = s.calls.turnstile[0].options;
    opts['error-callback']();
    t.eq('esecul captcha redeschide butonul', btn.disabled, false);
    btn.disabled = true;
    opts['expired-callback']();
    t.eq('expirarea captcha redeschide butonul', btn.disabled, false);
  }

  // ---------- ratingul pleaca numar, nu text ----------
  {
    const bodies = [];
    const s = boot({
      verified: ['a@b.ro'],
      fetch: (url, init) => {
        if (String(url).includes('/error-levels')) return jsonResponse({ error_levels: [] });
        bodies.push(JSON.parse(init.body));
        return jsonResponse({ id: 'abc', private_id: 'secret' });
      },
    });
    await s.flush();
    const d = s.doc;
    d.getElementById('inputText').value = 'sursa';
    s.sandbox.annotationManager.setText('tradus');
    d.getElementById('star4').checked = true;
    d.getElementById('feedback').value = 'bun';
    d.getElementById('email').value = '  a@b.ro  ';

    d.getElementById('submitFeedback').click();
    s.calls.turnstile[0].options.callback('tok');
    await s.flush();

    t.eq('s-a trimis un singur POST de recenzie', bodies.length, 1);
    const body = bodies[0] || {};
    t.eq('stars e numar, nu sir', typeof body.stars, 'number');
    t.eq('stars are valoarea bifata', body.stars, 4);
    t.eq('emailul e trimis fara spatii', body.email, 'a@b.ro');
    t.eq('comentariul ajunge la server', body.feedback, 'bun');
    t.eq('tokenul captcha e inclus', body.turnstile_token, 'tok');

    t.eq('linkul public arata recenzia', d.getElementById('public-url-link').href, 'http://localhost:5003/annotation/abc');
    t.eq('linkul privat include cheia de editare', d.getElementById('private-url-link').href, 'http://localhost:5003/annotation/abc/secret');
    t.eq('butoanele de link devin vizibile', d.querySelector('.hidden-urls').style.display, 'flex');

    d.getElementById('copyPrivateUrl').click();
    await s.flush();
    t.eq('butonul de copiere pune linkul de editare in clipboard', s.calls.clipboard[0], 'http://localhost:5003/annotation/abc/secret');
  }

  // ---------- fara nota bifata ----------
  {
    const bodies = [];
    const s = boot({
      verified: ['a@b.ro'],
      fetch: (url, init) => {
        if (String(url).includes('/error-levels')) return jsonResponse({ error_levels: [] });
        bodies.push(JSON.parse(init.body));
        return jsonResponse({ id: 'abc', private_id: 'secret' });
      },
    });
    await s.flush();
    s.doc.getElementById('email').value = 'a@b.ro';
    s.doc.getElementById('inputText').value = 'sursa';
    s.sandbox.annotationManager.setText('tradus');
    s.doc.getElementById('submitFeedback').click();
    s.calls.turnstile[0].options.callback('tok');
    await s.flush();
    t.eq('fara stea bifata, stars e null', (bodies[0] || {}).stars, null);
    t.eq('si nu lista goala, cum trimitea inainte', Array.isArray((bodies[0] || {}).stars), false);
    t.eq('adresa confirmata insoteste recenzia', (bodies[0] || {}).email, 'a@b.ro');
  }

  // ---------- serverul raspunde cu eroare ----------
  {
    const s = boot({
      verified: ['a@b.ro'],
      fetch: (url) => (String(url).includes('/error-levels') ? jsonResponse({ error_levels: [] }) : jsonResponse({ error: 'nope' }, false, 400)),
    });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'a@b.ro';
    d.getElementById('inputText').value = 'sursa';
    s.sandbox.annotationManager.setText('tradus');
    d.getElementById('submitFeedback').click();
    s.calls.turnstile[0].options.callback('tok');
    await s.flush();

    t.eq('un raspuns de eroare redeschide butonul', d.getElementById('submitFeedback').disabled, false);
    t.eq('utilizatorul e anuntat', s.calls.alerts.length, 1);
    t.eq('butoanele de link raman ascunse', d.querySelector('.hidden-urls').style.display !== 'flex', true);
    t.eq('linkul privat ramane necompletat', d.getElementById('private-url-link').href, '#');
  }

  // ---------- poarta de confirmare a emailului ----------
  function bootVerify(opts) {
    opts = opts || {};
    const posted = [];
    const s = boot({
      verified: opts.verified,
      fetch: (url, init) => {
        const u = String(url);
        if (u.includes('/error-levels')) return jsonResponse({ error_levels: [] });
        posted.push({ url: u, body: init && init.body ? JSON.parse(init.body) : null });
        if (u.includes('/email-verification/request')) {
          return jsonResponse({ status: 'sent' }, opts.requestStatus === undefined, opts.requestStatus || 200);
        }
        if (u.includes('/email-verification/confirm')) {
          return jsonResponse({ status: 'verified' }, opts.confirmStatus === undefined, opts.confirmStatus || 200);
        }
        return jsonResponse({ id: 'abc', private_id: 'secret' });
      },
    });
    return { s, posted };
  }

  async function submitReview(s, email) {
    if (email) { s.doc.getElementById('email').value = email; }
    s.doc.getElementById('inputText').value = 'sursa';
    s.sandbox.annotationManager.setText('tradus');
    s.doc.getElementById('submitFeedback').click();
    const widget = s.calls.turnstile[s.calls.turnstile.length - 1];
    if (widget) { widget.options.callback('tok'); }
    await s.flush();
  }

  {
    const { s } = bootVerify();
    await s.flush();
    const d = s.doc;

    t.eq('butonul de verificare e ascuns cat timp nu e email',
      d.getElementById('requestCode').style.display, 'none');

    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');
    t.eq('butonul de verificare apare cand se scrie un email',
      d.getElementById('requestCode').style.display, 'block');
    t.eq('campul pentru cod e inca ascuns', d.getElementById('verify-row').style.display, 'none');
  }

  // trimiterea e blocata cat timp adresa nu e confirmata
  {
    const { s, posted } = bootVerify();
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');

    await submitReview(s);
    t.eq('recenzia nu pleaca cu email neconfirmat',
      posted.filter((p) => p.url.includes('/annotations')).length, 0);
    t.eq('butonul de trimitere nu ramane blocat', d.getElementById('submitFeedback').disabled, false);
    t.eq('utilizatorului i se spune ce are de facut',
      d.getElementById('verify-status').style.display, 'block');
    t.check('mesajul e marcat ca problema',
      String(d.getElementById('verify-status').className).includes('danger'));
  }

  // fluxul complet: cerere, confirmare, trimitere
  {
    const { s, posted } = bootVerify();
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = '  Cineva@Example.COM  ';
    d.getElementById('email').dispatch('input');

    d.getElementById('requestCode').click();
    await s.flush();
    const ask = posted.find((p) => p.url.includes('/request'));
    t.check('cererea de cod ajunge la server', !!ask);
    t.eq('adresa e normalizata inainte de trimitere', ask.body.email, 'cineva@example.com');
    t.check('limba interfetei insoteste cererea', !!ask.body.lang);
    t.eq('campul pentru cod devine vizibil', d.getElementById('verify-row').style.display, 'flex');

    d.getElementById('verification-code').value = '123456';
    d.getElementById('confirmCode').click();
    await s.flush();
    const conf = posted.find((p) => p.url.includes('/confirm'));
    t.eq('codul ajunge la server', conf.body.code, '123456');
    t.eq('adresa confirmata e aceeasi', conf.body.email, 'cineva@example.com');
    t.eq('campul pentru cod se ascunde dupa confirmare',
      d.getElementById('verify-row').style.display, 'none');
    t.check('confirmarea e anuntata ca reusita',
      String(d.getElementById('verify-status').className).includes('success'));

    await submitReview(s);
    const review = posted.find((p) => p.url.includes('/annotations'));
    t.check('recenzia pleaca dupa confirmare', !!review);
    t.eq('adresa confirmata insoteste recenzia', review.body.email, 'Cineva@Example.COM'.trim());
  }

  // cod gresit
  {
    const { s } = bootVerify({ confirmStatus: 400 });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');
    d.getElementById('requestCode').click();
    await s.flush();
    d.getElementById('verification-code').value = '000000';
    d.getElementById('confirmCode').click();
    await s.flush();
    t.check('codul gresit e semnalat',
      String(d.getElementById('verify-status').className).includes('danger'));
    t.eq('butonul de confirmare redevine folosibil', d.getElementById('confirmCode').disabled, false);
    t.eq('campul pentru cod ramane deschis', d.getElementById('verify-row').style.display, 'flex');
  }

  // prea multe incercari
  {
    const { s } = bootVerify({ confirmStatus: 429 });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');
    d.getElementById('requestCode').click();
    await s.flush();
    d.getElementById('confirmCode').click();
    await s.flush();
    t.check('blocarea dupa prea multe incercari are mesaj propriu',
      d.getElementById('verify-status').textContent.length > 0);
  }

  // serviciul de email nu raspunde -- nu exista ocolire
  {
    const { s, posted } = bootVerify({ requestStatus: 503 });
    await s.flush();
    const d = s.doc;
    t.eq('nu exista buton de ocolire in pagina', d.getElementById('submitWithoutEmail'), null);

    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');
    d.getElementById('requestCode').click();
    await s.flush();

    t.check('esecul e anuntat',
      String(d.getElementById('verify-status').className).includes('danger'));
    t.eq('butonul de cerere redevine folosibil', d.getElementById('requestCode').disabled, false);

    await submitReview(s);
    t.eq('recenzia nu pleaca cat timp codul nu a putut fi trimis',
      posted.filter((p) => p.url.includes('/annotations')).length, 0);
  }

  // campul gol: nu mai e o optiune
  {
    const { s, posted } = bootVerify();
    await s.flush();
    const d = s.doc;
    t.eq('fara adresa, butonul de verificare sta ascuns',
      d.getElementById('requestCode').style.display, 'none');

    await submitReview(s);
    t.eq('recenzia fara adresa e oprita',
      posted.filter((p) => p.url.includes('/annotations')).length, 0);
    t.eq('butonul de trimitere nu ramane blocat', d.getElementById('submitFeedback').disabled, false);
    t.eq('i se spune ce are de facut', d.getElementById('verify-status').style.display, 'block');
    t.check('iar mesajul cere o adresa, nu doar confirmarea',
      d.getElementById('verify-status').textContent.length > 0);
  }

  // adresa stearsa dupa confirmare inchide iar poarta
  {
    const { s, posted } = bootVerify({ verified: ['vechi@example.com'] });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'vechi@example.com';
    d.getElementById('email').dispatch('input');
    d.getElementById('email').value = '';
    d.getElementById('email').dispatch('input');

    await submitReview(s);
    t.eq('golirea adresei nu deschide o portita',
      posted.filter((p) => p.url.includes('/annotations')).length, 0);
  }

  // adresa confirmata intr-o vizita anterioara
  {
    const { s, posted } = bootVerify({ verified: ['vechi@example.com'] });
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'vechi@example.com';
    d.getElementById('email').dispatch('input');
    t.eq('o adresa deja confirmata nu cere verificare din nou',
      d.getElementById('requestCode').style.display, 'none');

    await submitReview(s);
    t.check('si recenzia pleaca direct', !!posted.find((p) => p.url.includes('/annotations')));

    d.getElementById('email').value = 'alta@example.com';
    d.getElementById('email').dispatch('input');
    t.eq('schimbarea adresei cere o confirmare noua',
      d.getElementById('requestCode').style.display, 'block');
  }

  // resetarea la o traducere noua
  {
    const { s } = bootVerify();
    await s.flush();
    const d = s.doc;
    d.getElementById('email').value = 'cineva@example.com';
    d.getElementById('email').dispatch('input');
    d.getElementById('requestCode').click();
    await s.flush();
    t.eq('pregatit: campul de cod e deschis', d.getElementById('verify-row').style.display, 'flex');

    s.sandbox.resetFeedbackArea();
    t.eq('resetul ascunde campul de cod', d.getElementById('verify-row').style.display, 'none');
    t.eq('resetul ascunde si mesajul', d.getElementById('verify-status').style.display, 'none');
    t.eq('resetul ascunde butonul de verificare', d.getElementById('requestCode').style.display, 'none');
  }

  return t;
};

if (require.main === module) module.exports().then((t) => process.exit(t.report() ? 0 : 1));
