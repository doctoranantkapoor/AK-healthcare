// Closed on Sunday (owner 2026-12-27) in Chromium. The harness runs with CLOSED=1, so tomorrow stands in for Sunday.
// Prints OK/NO lines for test_sunday.py.
const { chromium } = require('playwright');
const BASE = 'http://localhost:' + (process.env.PORT || '5056');
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 200)));
async function ctx(b, who, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang || 'en', url: BASE }];
  if (who) ck.push({ name: 'who', value: who, url: BASE }, { name: 'at', value: 'x', url: BASE });
  await c.addCookies(ck); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); return [c, p, errs];
}
(async () => {
  const b = await chromium.launch();
  const tom = process.env.TOM;  // tomorrow's India date, the closed day here
  let [c, p, errs] = await ctx(b, 'tok-p1');
  await p.goto(BASE + '/visits?service=anil&slot=' + tom + 'T11:30#book'); await p.waitForTimeout(500);
  const days = await p.$$('.sp-day');
  ok('3 days in the row', days.length === 3, days.length);
  const t2 = (await days[1].textContent()).trim();
  ok('the closed day says Closed', /Closed$/.test(t2) && (await days[1].getAttribute('class')).includes('full'), t2);
  ok('a time on the closed day in the address is not picked', (await p.inputValue('form#book input[name=slot]')) === '');
  ok('the closed day is not the day shown first', (await days[1].getAttribute('aria-pressed')) === 'false');
  ok('the note says closed on Sunday', (await p.textContent('.sp-note')).includes('Closed on Sunday.'), await p.textContent('.sp-note'));
  await p.evaluate(() => document.querySelectorAll('.sp-day')[1].scrollIntoView({ block: 'center' }));
  await days[1].click(); await p.waitForTimeout(150);
  ok('tapping it: no times, and the clinic is closed', (await p.$$('.sp-t')).length === 0
     && (await p.textContent('.sp-body')).includes('The clinic is closed on Sunday. Please pick another day.'), await p.textContent('.sp-body'));
  await p.click('.sp-day:nth-child(3)'); await p.waitForTimeout(150);
  ok('the day after still has times', (await p.$$('.sp-t:not(:disabled)')).length > 0);
  ok('no script errors', errs.length === 0, errs);
  await c.close();
  // Hindi
  [c, p, errs] = await ctx(b, 'tok-p1', 'hi');
  await p.goto(BASE + '/visits?service=anil#book'); await p.waitForTimeout(900);
  const d2 = (await p.$$('.sp-day'))[1];
  const d2t = await d2.textContent();
  ok('Hindi: the closed day says बंद', d2t.includes('बंद'), d2t);
  ok('Hindi: the note says रविवार को क्लिनिक बंद रहता है।', (await p.textContent('.sp-note')).includes('रविवार को क्लिनिक बंद रहता है।'), await p.textContent('.sp-note'));
  await p.evaluate(() => document.querySelectorAll('.sp-day')[1].scrollIntoView({ block: 'center' }));
  await d2.click(); await p.waitForTimeout(400);
  ok('Hindi: tapping it says so in Hindi', (await p.textContent('.sp-body')).includes('रविवार को क्लिनिक बंद रहता है। कोई और दिन चुनें।'), await p.textContent('.sp-body'));
  ok('Hindi: no script errors', errs.length === 0, errs);
  await c.close();
  await b.close();
})();
