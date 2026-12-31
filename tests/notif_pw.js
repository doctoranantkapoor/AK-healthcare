// test_notif.py: the bell in the header, in Chromium, on a 360 px phone (English and Hindi): the unread count shows
// after the page loads, the header does not overflow, Home has the bell, and opening My notifications updates the count.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
(async () => {
  const b = await chromium.launch();
  const out = {};
  for (const lang of ['en', 'hi']) {
    const c = await b.newContext({ viewport: { width: 360, height: 760 }, locale: lang === 'hi' ? 'hi-IN' : 'en-IN', timezoneId: 'Asia/Kolkata' });
    const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }];
    if (lang === 'hi') ck.push({ name: 'akl', value: 'hi', url: BASE });
    await c.addCookies(ck);
    const pg = await c.newPage();
    const r = {};
    for (const path of ['/', '/meds']) {
      await pg.goto(BASE + path, { waitUntil: 'networkidle' });
      await pg.waitForTimeout(500);
      r[path] = await pg.evaluate(() => {
        const bell = document.querySelector('header .nbell'), dot = bell && bell.querySelector('.ndot');
        const bar = document.querySelector('header.bar .wrap');
        const rb = bell ? bell.getBoundingClientRect() : null;
        return { bell: !!bell, dot: dot && !dot.hidden ? dot.textContent : '', overflow: bar ? bar.scrollWidth > bar.clientWidth + 1 : null,
                 inView: rb ? rb.right <= window.innerWidth && rb.left >= 0 : false, find: !!document.querySelector('header .fbtn:not(.nbell)'),
                 label: bell ? bell.textContent.trim() : '',
                 nameCut: (() => { const n = document.querySelector('header .brand > span'); return n ? n.scrollWidth > n.clientWidth + 1 : null; })() };
      });
    }
    // open the list: the remembered count follows the page
    await pg.goto(BASE + '/notifications', { waitUntil: 'networkidle' });
    r.cache = await pg.evaluate(() => sessionStorage.getItem('aknn'));
    r.current = await pg.evaluate(() => { const b = document.querySelector('header .nbell'); return b ? b.getAttribute('aria-current') : null; });
    // tap the first message: it opens its page and the count goes down by one on the next page
    const first = await pg.$('.nrow');
    if (first) { await first.scrollIntoViewIfNeeded(); await Promise.all([pg.waitForNavigation({ waitUntil: 'networkidle' }), first.click()]); }
    await pg.waitForTimeout(500);
    r.after = { url: pg.url().replace(BASE, ''), dot: await pg.evaluate(() => { const d = document.querySelector('header .nbell .ndot'); return d && !d.hidden ? d.textContent : ''; }) };
    out[lang] = r;
    await c.close();
  }
  // AI-translated languages make the name and the language button longer: the bar must still fit a 360 px phone
  out.langs = {};
  for (const l of ['ml', 'ru', 'ta']) {
    const c = await b.newContext({ viewport: { width: 360, height: 760 } });
    await c.addCookies([{ name: 'aklq', value: '1', url: BASE }, { name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'akl', value: l, url: BASE }]);
    const pg = await c.newPage();
    await pg.goto(BASE + '/meds', { waitUntil: 'networkidle' }); await pg.waitForTimeout(300);
    out.langs[l] = await pg.evaluate(() => ({ over: document.documentElement.scrollWidth - window.innerWidth,
      bell: (() => { const r = document.querySelector('header .nbell').getBoundingClientRect(); return r.right <= window.innerWidth && r.left >= 0; })() }));
    await c.close();
  }
  // signed out: no bell
  const c = await b.newContext({ viewport: { width: 360, height: 760 } });
  const pg = await c.newPage();
  await pg.goto(BASE + '/login', { waitUntil: 'networkidle' });
  out.signedOut = await pg.evaluate(() => !!document.querySelector('.nbell'));
  console.log(JSON.stringify(out));
  await b.close();
})();
