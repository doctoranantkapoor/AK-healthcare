// Find anything (/find) in Chromium: typing filters the rows (English, Hinglish, Hindi), empty groups hide,
// "Nothing found" shows, clearing brings everything back, ?q= is kept in the address. Prints one JSON line.
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
(async () => {
  const b = await chromium.launch();
  const out = {};
  async function ctx(hi) {
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: hi ? 'hi-IN' : 'en-IN', timezoneId: 'Asia/Kolkata' });
    const ck = [{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B }];
    if (hi) ck.push({ name: 'akl', value: 'hi', url: B });
    await c.addCookies(ck);
    return c;
  }
  const vis = (pg) => pg.evaluate(() => [...document.querySelectorAll('.fgrp .mrow')].filter(r => r.offsetParent).map(r => r.getAttribute('href')));
  const groups = (pg) => pg.evaluate(() => [...document.querySelectorAll('.fgrp')].filter(s => s.offsetParent).length);
  const none = (pg) => pg.evaluate(() => !!document.getElementById('fnone').offsetParent);
  let c = await ctx(false), pg = await c.newPage();
  // Home: the box under "Good evening" (owner 2026-12-20): type a word, press search
  await pg.goto(B + '/', { waitUntil: 'networkidle' });
  await pg.fill('#hq', 'bp'); await pg.press('#hq', 'Enter');
  await pg.waitForURL('**/find?q=bp'); await pg.waitForLoadState('networkidle');
  out.home = await vis(pg);
  // any other page: the 🔍 in the header
  await pg.goto(B + '/meds', { waitUntil: 'networkidle' });
  await pg.click('a.fbtn[href="/find"]');  // the 🔍 (the 🔔 bell sits before it since 30 Dec)
  await pg.waitForURL('**/find');
  out.btn = new URL(pg.url()).pathname;
  out.all = (await vis(pg)).length;
  out.allGroups = await groups(pg);
  await pg.fill('#fq', 'bp'); out.bp = await vis(pg); out.bpGroups = await groups(pg);
  out.url = new URL(pg.url()).search;
  await pg.fill('#fq', 'dawa'); out.dawa = await vis(pg);
  await pg.fill('#fq', 'X-RAY'); out.xray = await vis(pg);
  await pg.fill('#fq', 'sugar test'); out.two = await vis(pg);
  await pg.fill('#fq', 'zzzz'); out.zz = (await vis(pg)).length; out.none = await none(pg);
  await pg.fill('#fq', ''); out.back = (await vis(pg)).length; out.noneAfter = await none(pg); out.url2 = new URL(pg.url()).search;
  await pg.goto(B + '/find?q=receipt', { waitUntil: 'networkidle' }); out.q = await vis(pg);
  await pg.click('.fgrp .mrow:not([hidden])'); await pg.waitForLoadState('networkidle'); out.tap = new URL(pg.url()).pathname;
  await c.close();
  c = await ctx(true); pg = await c.newPage();
  await pg.goto(B + '/find', { waitUntil: 'networkidle' }); await pg.waitForTimeout(600);
  await pg.fill('#fq', 'दवा'); out.hi = await vis(pg);
  await pg.fill('#fq', 'बीपी'); out.hiBp = await vis(pg);
  out.hiPh = await pg.getAttribute('#fq', 'placeholder');
  await c.close();
  await b.close();
  console.log(JSON.stringify(out));
})();
