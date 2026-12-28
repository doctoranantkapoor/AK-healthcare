// My health checks in Chromium (test_chkhist.py). Prints OK/NO lines. Needs HID (a saved check) and BABY (another one).
const { chromium } = require('playwright');
const BASE = 'http://localhost:' + (process.env.PORT || '5056');
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 300)));
async function ctx(b, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang, url: BASE },
                      { name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }]);
  const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); return [c, p, errs];
}
// English words left on a Hindi page: names, what the patient typed and the (English) test AI answer are allowed
async function english(p) {
  return p.evaluate(() => {
    const allow = /Test Patient|Baby Riya|Google Gemini|headache since morning|EMERG not feeding|WhatsApp|SMS|AI|BP|108/g;
    const out = []; const w = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT);
    let n; while ((n = w.nextNode())) {
      const t = n.nodeValue.trim(); const pn = n.parentNode;
      if (!t || ['SCRIPT', 'STYLE', 'OPTION'].includes(pn.nodeName) || pn.closest('[hidden]')) continue;
      if (pn.closest('.hc-res p:not(.muted)') || pn.closest('.card > p:not(.muted)') && pn.closest('.card').querySelector('h3') &&
          /Your result/.test(pn.closest('.card').querySelector('h3').textContent)) continue;  // the AI's own words
      if (pn.closest('.card') && pn.closest('.card').querySelector('h3') && pn.closest('.card').querySelector('h3').textContent === 'आपका नतीजा'
          && pn.closest('p:not(.muted)')) continue;
      if (/[A-Za-z]{3,}/.test(t.replace(allow, ''))) out.push(t);
    }
    return out;
  });
}
(async () => {
  const b = await chromium.launch();
  // English: Share sends the whole check; print hides the buttons; the delete step
  let [c, p, errs] = await ctx(b, 'en');
  await c.addInitScript(() => { window.__shared = null; navigator.share = d => { window.__shared = d; return Promise.resolve(); }; });
  await p.goto(BASE + '/check/history/' + process.env.HID); await p.waitForTimeout(300);
  await p.click('#hcshare'); await p.waitForTimeout(150);
  const sh = await p.evaluate(() => window.__shared);
  ok('Share opens the share sheet with the whole check', sh && sh.title === 'Health check' && sh.text.includes('Problem: headache since morning')
     && sh.text.includes('not a diagnosis'), sh);
  await p.emulateMedia({ media: 'print' });
  const pr = await p.evaluate(() => ({ head: getComputedStyle(document.querySelector('header.bar')).display, share: document.querySelector('#hcshare').checkVisibility() ? 'shown' : 'none',
    del: getComputedStyle(document.querySelector('#hcdel')).display, res: getComputedStyle(document.querySelector('.hc-res')).display,
    tabs: document.querySelector('nav.tabs') ? getComputedStyle(document.querySelector('nav.tabs')).display : 'none' }));
  ok('on paper: no header, tabs, buttons or delete step; the result stays', pr.head === 'none' && pr.share === 'none' && pr.del === 'none' && pr.tabs === 'none' && pr.res !== 'none', pr);
  await p.emulateMedia({ media: 'screen' });
  ok('English: no script errors', errs.length === 0, errs);
  await p.goto(BASE + '/check/history/' + process.env.BABY); await p.waitForTimeout(300);
  await p.click('#hcdel summary');
  ok('delete: the step opens with Yes and No', await p.isVisible('text=Yes, delete this check') && await p.isVisible('text=No, keep it'));
  await p.click('text=No, keep it');
  ok('delete: No closes the step', !(await p.evaluate(() => document.querySelector('#hcdel').open)));
  await p.click('#hcdel summary'); await p.click('text=Yes, delete this check'); await p.waitForURL(/\/check\/history$/); await p.waitForTimeout(200);
  ok('delete: Yes deletes and says so', (await p.textContent('main')).includes('Health check deleted.') && !(await p.content()).includes('/check/history/' + process.env.BABY + '"'));
  await c.close();

  // Hindi
  [c, p, errs] = await ctx(b, 'hi');
  await p.goto(BASE + '/check/history'); await p.waitForTimeout(1200);
  ok('Hindi: the list title', (await p.textContent('main h1')) === 'मेरी हेल्थ जाँच', await p.textContent('main h1'));
  let left = await english(p);
  ok('Hindi: no English on the list', left.length === 0, left);
  await p.goto(BASE + '/check/history/' + process.env.HID); await p.waitForTimeout(1200);
  await p.click('#hcdel summary');
  left = await english(p);
  ok('Hindi: no English on a saved check (besides the AI answer)', left.length === 0, left);
  await p.goto(BASE + '/check'); await p.waitForTimeout(1000);
  ok('Hindi: the Save box', (await p.textContent('label:has([name=save])')).includes('यह जाँच मेरी हेल्थ जाँच में सेव करें'), await p.textContent('label:has([name=save])'));
  left = await english(p);
  ok('Hindi: no English on the check with the Save box and the link', left.length === 0, left);
  await p.fill('input[name=symptom]', 'headache since morning'); await p.click('[data-go]'); await p.waitForTimeout(1500);
  ok('Hindi: saved line in Hindi', (await p.textContent('#hcsaved')).includes('सेव हो') && (await p.textContent('#hcsaved')).includes('मेरी हेल्थ जाँच में खोलें'),
     await p.textContent('#hcsaved'));
  ok('Hindi: no script errors', errs.length === 0, errs);
  await c.close();
  await b.close();
})();
