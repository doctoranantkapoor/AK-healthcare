// Hindi scan for test_clinic.py (and test_scans.py, with HI_PAGES='[["/page", "tok-…" or null], …]'): open each page in Hindi and list text that is still English (prints "page [..]").
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const P = process.env.HI_PAGES ? JSON.parse(process.env.HI_PAGES) : [['/clinic', null], ['/clinic', 'tok-p1'], ['/about', null], ['/contact', null], ['/doctors/anil', null], ['/doctor', 'tok-p1'], ['/booking/3', 'tok-p1']];
const SKIP = /^(AK Healthcare|SIDDHARTH KAPOOR|RMEE|IN09|ABDM|HFR|UPI|PM|AM|ID|HbA1c|ABHA)/;
(async () => {
  const b = await chromium.launch();
  for (const [p, t] of P) {
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'hi-IN', timezoneId: 'Asia/Kolkata' });
    const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: 'hi', url: BASE }, { name: 'akcc', value: 'IN-UP', url: BASE }];
    if (t) ck.push({ name: 'who', value: t, url: BASE }, { name: 'at', value: 'x', url: BASE });
    await c.addCookies(ck);
    const pg = await c.newPage();
    await pg.goto(BASE + p, { waitUntil: 'networkidle' });
    await pg.waitForTimeout(700);
    const left = await pg.evaluate((skip) => {
      const re = new RegExp(skip), out = [];
      const w = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) {
        const n = w.currentNode, s = n.textContent.trim(), pe = n.parentElement;
        if (!s || !pe || pe.closest('script,style,.mono,noscript')) continue;
        if (/[A-Za-z]{3,}/.test(s.replace(/\(\.ics\)/, '').replace(/HbA1c|ABHA|AK Healthcare/g, '')) && !re.test(s)) out.push(s.slice(0, 80));
      }
      return out;
    }, SKIP.source);
    console.log((p + (t ? '@' + t : '')) + ' ' + JSON.stringify(left));
    await c.close();
  }
  await b.close();
})();
