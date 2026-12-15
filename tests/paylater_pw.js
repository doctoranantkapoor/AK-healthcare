// For test_paylater.py: the "I have called" button on an unconfirmed video-call booking stays hidden until 3 minutes
// after the patient taps the number (owner 2026-12-15). Env BID = booking id, WHO = the patient's test token.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056', BID = process.env.BID, WHO = process.env.WHO || 'tok-p2';
const out = {};
(async () => {
  const b = await chromium.launch();
  const ck = [{ name: 'who', value: WHO, url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'aklq', value: '1', url: BASE }];
  const state = async (pg) => pg.evaluate((id) => {
    const vis = (e) => !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.offsetParent !== null;
    return { after: vis(document.getElementById('plafter' + id)), hint: vis(document.getElementById('plhint' + id)),
             tel: vis(document.getElementById('pltel' + id)),
             taps: [...document.querySelectorAll('#callnow a, #callnow button')].filter(vis).length };
  }, BID);

  const c = await b.newContext({ viewport: { width: 390, height: 844 }, timezoneId: 'Asia/Kolkata' });
  await c.addCookies(ck);
  const pg = await c.newPage();
  await pg.clock.install();
  await pg.goto(BASE + '/booking/' + BID, { waitUntil: 'networkidle' });
  out.start = await state(pg);
  // a headless browser can't dial: stop the tel: navigation, the page's own click handler still runs
  await pg.evaluate((id) => document.getElementById('pltel' + id).addEventListener('click', (e) => e.preventDefault()), BID);
  await pg.click('#pltel' + BID);
  out.tapped = await state(pg);
  await pg.clock.runFor(120000);
  out.two_min = await state(pg);
  await pg.clock.runFor(61000);
  out.three_min = await state(pg);
  await pg.reload({ waitUntil: 'networkidle' });
  out.reload = await state(pg);
  await c.close();

  const c2 = await b.newContext({ viewport: { width: 390, height: 844 } });
  await c2.addCookies(ck);
  const p2 = await c2.newPage();
  await p2.goto(BASE + '/booking/' + BID, { waitUntil: 'networkidle' });
  out.other_phone = await state(p2);
  await c2.close();

  await b.close();
  console.log(JSON.stringify(out));
})();
