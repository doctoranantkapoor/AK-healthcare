// Hindi on every screen (test_hindi17.py): open pages in Hindi and list what is still English: text with no Hindi
// letter at all, typing hints, screen-reader labels, the tab title and country names. Prints one JSON line per page.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const P = JSON.parse(process.env.HI_PAGES);
const KEEP = /^(AK Healthcare|SIDDHARTH KAPOOR|Test Patient|Full blood count|Private scan|WhatsApp|English|EN|AK|SK|UPI|WHO|mmHg|PM|AM)$/;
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
    const r = await pg.evaluate((keep) => {
      const re = new RegExp(keep), hi = /[\u0900-\u097F]/, en = /[A-Za-z]{3,}/, out = { text: [], attr: [] };
      const w = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) {
        const n = w.currentNode, s = n.textContent.trim(), pe = n.parentElement;
        if (!s || !pe || pe.closest('script,style,.mono,noscript,[translate=no],option,datalist')) continue;
        if (en.test(s) && !hi.test(s) && !re.test(s)) out.text.push(s.slice(0, 90));
      }
      document.querySelectorAll('main [placeholder],main [aria-label],main [title]').forEach(e => {
        ['placeholder', 'aria-label', 'title'].forEach(a => {
          const v = (e.getAttribute(a) || '').trim();
          if (v && en.test(v) && !hi.test(v) && !re.test(v) && !/@|https?:/.test(v)) out.attr.push(a + ': ' + v.slice(0, 80));
        });
      });
      out.title = document.title;
      const cs = document.querySelector('select[name=country]');
      out.countries = cs ? [...cs.options].map(o => o.value + '=' + o.textContent).filter(x => /^(IN|NP|AE|US|RU)=/.test(x)) : [];
      out.cc = [...document.querySelectorAll('[data-cc]')].slice(0, 400).filter(e => /^(NP|AE|GB)$/.test(e.dataset.cc)).map(e => e.dataset.cc + '=' + e.textContent);
      return out;
    }, KEEP.source);
    console.log(JSON.stringify([p + (t ? '@' + t : ''), r]));
    await c.close();
  }
  await b.close();
})();
