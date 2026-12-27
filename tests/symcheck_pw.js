// The body map and the health check in Chromium (test_symcheck.py). Prints OK/NO lines.
const { chromium } = require('playwright');
const BASE = 'http://localhost:' + (process.env.PORT || '5056');
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 300)));
async function ctx(b, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang, url: BASE },
                      { name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }]);
  const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); return [c, p, errs];
}
async function tap(p, sel) {
  await p.evaluate(s => document.querySelector(s).scrollIntoView({ block: 'center' }), sel);
  await p.evaluate(s => document.querySelector(s).dispatchEvent(new MouseEvent('click', { bubbles: true })), sel);
  await p.waitForTimeout(150);
}
// English words left on a Hindi page (names and brand words allowed)
async function english(p) {
  return p.evaluate(() => {
    const ok = /^(AI|BP|Google Gemini|Test Patient|Baby Riya|Papa Ram|AK|OK|108)$/;
    const out = []; const w = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT);
    let n; while ((n = w.nextNode())) {
      const t = n.nodeValue.trim(); const pn = n.parentNode;
      if (!t || ['SCRIPT', 'STYLE', 'OPTION'].includes(pn.nodeName) || pn.closest('[hidden]')) continue;
      const left = t.replace(/Test Patient|Baby Riya|Papa Ram|Google Gemini|AI|BP|108/g, '');
      if (/[A-Za-z]{3,}/.test(left) && !ok.test(t)) out.push(t);
    }
    return out;
  });
}
(async () => {
  const b = await chromium.launch();
  // English: tap the right knee on the front picture
  let [c, p, errs] = await ctx(b, 'en');
  await p.goto(BASE + '/bodymap'); await p.waitForTimeout(300);
  ok('English captions', (await p.textContent('#bm-pb')).includes('Front view') && (await p.textContent('#bm-pb')).includes('Back view'));
  await tap(p, '#bm-bf [data-n="Right knee"]');
  ok('English: the part name shows', (await p.textContent('#bm-name')) === 'Right knee', await p.textContent('#bm-name'));
  const en = await p.$$eval('#bm-acts a', as => as.map(a => [a.textContent, decodeURIComponent(a.getAttribute('href'))]));
  ok('English: the feelings and what goes to the check', en.length === 6 && en[0][0] === 'Pain' && en[0][1] === '/check?symptom=Pain in the right knee', en);
  ok('English: no script errors', errs.length === 0, errs);
  await c.close();

  // Hindi
  [c, p, errs] = await ctx(b, 'hi');
  await p.goto(BASE + '/bodymap'); await p.waitForTimeout(1200);
  ok('Hindi captions: front and back of the body', (await p.textContent('#bm-pb')).includes('आगे से') && (await p.textContent('#bm-pb')).includes('पीछे से')
     && !(await p.textContent('#bm-pb')).includes('वापस'), await p.textContent('#bm-pb'));
  let left = await english(p);
  ok('Hindi: no English on the body map page', left.length === 0, left);
  await tap(p, '#bm-bf [data-n="Left knee"]'); await p.waitForTimeout(200);
  ok('Hindi: the part name in Hindi', (await p.textContent('#bm-name')) === 'बायाँ घुटना', await p.textContent('#bm-name'));
  ok('Hindi: the question in Hindi', (await p.textContent('#bm-q')) === 'वहाँ क्या महसूस होता है?', await p.textContent('#bm-q'));
  const hi = await p.$$eval('#bm-acts a', as => as.map(a => [a.textContent, decodeURIComponent(a.getAttribute('href'))]));
  ok('Hindi: the feelings in Hindi', hi.length === 6 && hi[0][0] === 'दर्द' && hi[5][0] === 'कुछ और', hi);
  ok('Hindi: what goes to the check is Hindi', hi[0][1] === '/check?symptom=दर्द (बायाँ घुटना)' && hi[5][1] === '/check?symptom=तकलीफ़ (बायाँ घुटना)', hi);
  await tap(p, '#bm-bb [data-n="Lower back"]'); await p.waitForTimeout(200);
  ok('Hindi: the back of the body', (await p.textContent('#bm-name')) === 'कमर (पीठ का निचला हिस्सा)', await p.textContent('#bm-name'));
  await tap(p, '#bm-bf [data-n="Head and face"]'); await p.waitForTimeout(250);
  ok('Hindi: the head view', (await p.textContent('#bm-name')) === 'सिर का कोई हिस्सा छुएँ' && (await p.textContent('#bm-whole')).includes('पूरे शरीर'), await p.textContent('#bm-name'));
  await tap(p, '#bm-ff [data-n="Teeth and gums"]'); await p.waitForTimeout(200);
  const teeth = await p.$$eval('#bm-acts a', as => as.map(a => decodeURIComponent(a.getAttribute('href'))));
  ok('Hindi: teeth', (await p.textContent('#bm-name')) === 'दाँत और मसूड़े' && teeth[0] === '/check?symptom=दाँत दर्द (दाँत और मसूड़े)', teeth);
  left = await english(p);
  ok('Hindi: no English after tapping', left.length === 0, left);
  await tap(p, '#bm-ff [data-n="Left eye"]');
  await p.click('#bm-acts a'); await p.waitForURL(/\/check/); await p.waitForTimeout(900);
  ok('Hindi: the check opens with the Hindi feeling', (await p.inputValue('input[name=symptom]')) === 'दर्द (बाईं आँख)', await p.inputValue('input[name=symptom]'));
  ok('Hindi: who is this for', (await p.textContent('label:has(#ckwho)')).includes('यह किसके लिए है?'), await p.textContent('label:has(#ckwho)'));
  left = await english(p);
  ok('Hindi: no English on the health check', left.length === 0, left);
  // choosing the baby fills the age and sex
  await p.selectOption('#ckwho', process.env.BID); await p.waitForTimeout(100);
  ok('choosing the baby fills age 0 and Female', (await p.inputValue('[name=age]')) === '0' && (await p.inputValue('[name=sex]')) === 'Female',
     [await p.inputValue('[name=age]'), await p.inputValue('[name=sex]')]);
  await p.selectOption('#ckwho', 'else'); await p.waitForTimeout(100);
  ok('someone else empties the age', (await p.inputValue('[name=age]')) === '');
  await p.selectOption('#ckwho', 'me'); await p.waitForTimeout(100);
  ok('me puts my age back', /^\d+$/.test(await p.inputValue('[name=age]')), await p.inputValue('[name=age]'));
  // an emergency result in Hindi
  await p.fill('input[name=symptom]', 'EMERG बहुत तबीयत खराब'); await p.click('[data-go]'); await p.waitForTimeout(1200);
  ok('Hindi: the emergency card first', (await p.textContent('#ck108')).includes('यह इमरजेंसी हो सकती है।') && (await p.textContent('#ck108')).includes('108'),
     await p.textContent('#ck108'));
  ok('Hindi: the urgency chip in Hindi', (await p.textContent('.chip.bad')).includes('अभी इमरजेंसी'), await p.textContent('.chip.bad'));
  ok('Hindi: no script errors', errs.length === 0, errs);
  await c.close();
  await b.close();
})();
