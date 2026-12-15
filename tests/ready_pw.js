// test_ready.py: tick the "Get ready for your video call" list in Chromium; ticks survive a reload, all 8 → "You are ready".
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const say = (n, c) => console.log(n + ' ' + (c ? 'ok' : 'FAIL'));
// scroll each row to the middle first: the fixed bottom menu would otherwise catch the tap
const tick = async (pg, k) => { const l = pg.locator(`#ready input[data-k="${k}"]`); await l.evaluate(e => e.scrollIntoView({ block: 'center' })); await l.click(); };
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'aklq', value: '1', url: BASE }]);
  const pg = await c.newPage();
  await pg.goto(BASE + '/booking/1', { waitUntil: 'networkidle' });
  const n = async () => (await pg.textContent('#ready .rdn')).trim();
  say('starts at 0', await n() === '0');
  say('"You are ready" hidden at first', !(await pg.isVisible('#ready .rdok')));
  for (const k of ['light', 'charge', 'cam']) await tick(pg, k);
  say('3 ticks counted', await n() === '3');
  say('ticked rows turn green', (await pg.$$('#ready li.on')).length === 3);
  await pg.reload({ waitUntil: 'networkidle' });
  say('ticks kept after a reload', await n() === '3' && await pg.isChecked('#ready input[data-k="cam"]'));
  await pg.goto(BASE + '/booking/4', { waitUntil: 'networkidle' });
  say('another booking has its own ticks', await n() === '0');
  await pg.goto(BASE + '/booking/1', { waitUntil: 'networkidle' });
  for (const k of ['net', 'meds', 'ask', 'allow', 'early']) await tick(pg, k);
  say('all 8 ticked', await n() === '8');
  say('"You are ready for your call" shows', await pg.isVisible('#ready .rdok'));
  await tick(pg, 'light');
  say('untick: back to 7 and the message hides', await n() === '7' && !(await pg.isVisible('#ready .rdok')));
  await pg.locator('#ready a[href="#intake"]').evaluate(e => e.scrollIntoView({ block: 'center' }));
  await pg.click('#ready a[href="#intake"]');
  await pg.waitForTimeout(400);
  say('"Write it for the doctor" goes to the pre-visit form', await pg.evaluate(() => { const r = document.getElementById('intake').getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }));
  await pg.screenshot({ path: process.env.SHOT || '/dev/null', fullPage: false }).catch(() => {});
  await b.close();
})();
