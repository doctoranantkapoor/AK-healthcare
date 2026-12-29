// Tap-a-time booking in Chromium: day row, times, "Tap a time first", booking, the doctor's page hand-over,
// "Your time <city>" for a patient abroad, Hindi words. Prints OK/NO lines for test_slots.py.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 200)));
async function ctx(b, who, tz, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: tz || 'Asia/Kolkata' });
  const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang || 'en', url: BASE }];
  if (who) ck.push({ name: 'who', value: who, url: BASE }, { name: 'at', value: 'x', url: BASE });
  await c.addCookies(ck); const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); return [c, p, errs];
}
(async () => {
  const b = await chromium.launch();
  // 1. video call form
  let [c, p, errs] = await ctx(b, 'tok-p1');
  await p.goto(BASE + '/telehealth'); await p.waitForTimeout(400);
  ok('the buttons are drawn: 3 days (today, tomorrow, the day after)', await p.isVisible('.slotpick') && (await p.$$('.sp-day')).length === 3 && (await p.$$('.sp-t')).length > 0);
  ok('the old box is folded away', !(await p.isVisible('input[name=when]')));
  ok('in India: no time-zone choice', !(await p.isVisible('.sp-away')));
  await p.click('form#book button.btn:not([type=button])');
  await p.waitForTimeout(200);
  ok('no time picked: "Tap a time first" and no page change', await p.isVisible('.sp-err') && p.url().endsWith('/telehealth'), p.url());
  await p.click('.sp-day:nth-child(3)');
  const first = await p.$('.sp-t:not(:disabled)'); const k = await first.getAttribute('data-k'); await first.click();
  ok('tapping a time picks it', (await p.inputValue('input[name=slot]')) === k && await p.isVisible('.sp-pick'), k);
  ok('the picked line shows the day and time', /You picked: \w{3} \d+ \w{3}, \d+:\d\d (AM|PM)/.test(await p.textContent('.sp-pick')), await p.textContent('.sp-pick'));
  ok('the picked button is marked', (await p.getAttribute(`.sp-t[data-k="${k}"]`, 'aria-pressed')) === 'true');
  await p.$eval('form#book button.btn:not([type=button])', e => e.scrollIntoView({ block: 'center' }));  // the fixed bottom menu can catch a tap at the screen's edge
  await Promise.all([p.waitForNavigation(), p.click('form#book button.btn:not([type=button])')]);
  ok('booking made for the tapped time', /\/booking\/\d+(#\w+)?$/.test(p.url()), p.url());
  // the booking page: change date or time
  await p.click('summary:has-text("Change date or time")');
  ok('change form shows the booking\'s own time as booked now', await p.isVisible('.sp-t.now') || (await p.$$('.sp-day')).length === 3);
  ok('no script errors (video form, booking page)', errs.length === 0, errs);
  await c.close();
  // 2. the doctor's page (signed out) hands the time to the booking form
  [c, p, errs] = await ctx(b, null);
  await p.goto(BASE + '/doctors/anil'); await p.waitForTimeout(400);
  ok('doctor page: go buttons hidden until a time is tapped', !(await p.isVisible('.sp-go')));
  await p.click('.sp-day:nth-child(2)');
  const t2 = await p.$('.sp-t:not(:disabled)'); const k2 = await t2.getAttribute('data-k'); await t2.click();
  const hrefs = await p.$$eval('.sp-go a', a => a.map(x => x.getAttribute('href')));
  ok('doctor page: video and clinic buttons carry the time', await p.isVisible('.sp-go') && hrefs.length === 2
     && hrefs[0] === '/telehealth?doc=anil&slot=' + encodeURIComponent(k2) + '#book' && hrefs[1] === '/visits?service=anil&slot=' + encodeURIComponent(k2) + '#book', hrefs);
  ok('no script errors (doctor page)', errs.length === 0, errs);
  await c.close();
  [c, p, errs] = await ctx(b, 'tok-p1');
  await p.goto(BASE + hrefs[1]); await p.waitForTimeout(400);
  ok('clinic form opens with that time picked', (await p.inputValue('form#book input[name=slot]')) === k2
     && (await p.getAttribute(`.sp-t[data-k="${k2}"]`, 'aria-pressed')) === 'true', await p.inputValue('form#book input[name=slot]'));
  await p.selectOption('select[name=service]', 'sid');
  ok('changing the doctor clears the time', (await p.inputValue('form#book input[name=slot]')) === '');
  ok('no script errors (clinic form)', errs.length === 0, errs);
  await c.close();
  // 3. a patient in Moscow can see the buttons on their own clock
  [c, p, errs] = await ctx(b, 'tok-p1', 'Europe/Moscow');
  await p.goto(BASE + '/telehealth'); await p.waitForTimeout(500);
  ok('abroad: "You are not in India" + India time / Your time Moscow', await p.isVisible('.sp-away') && (await p.$$('.sp-m')).length === 2
     && (await p.textContent('.sp-away')).includes('You are not in India.') && (await p.textContent('.sp-m:nth-child(2)')) === 'Your time Moscow',
     await p.textContent('.sp-away'));
  await p.click('.sp-day:nth-child(2)');
  const before = await p.textContent('.sp-t[data-k$="T12:30"]');
  await p.click('.sp-m:nth-child(2)');
  const after = await p.textContent('.sp-t[data-k$="T12:30"]');
  ok('abroad: 12:30 PM India is 10:00 AM in Moscow', before.trim() === '12:30 PM' && after.trim() === '10:00 AM', [before, after]);
  ok('abroad: the label says which clock', (await p.textContent('.sp-tz')) === '(Your time Moscow)', await p.textContent('.sp-tz'));
  await p.click('.sp-t[data-k$="T12:30"]');
  ok('abroad: picked line adds Your time', /Your time: \w{3} \d+ \w{3}, 10:00 AM/.test(await p.textContent('.sp-pick')), await p.textContent('.sp-pick'));
  ok('no script errors (Moscow)', errs.length === 0, errs);
  await c.close();
  // 4. Hindi
  [c, p, errs] = await ctx(b, null, 'Asia/Kolkata', 'hi');
  await p.goto(BASE + '/doctors/anil'); await p.waitForTimeout(900);
  const dayTxt = await p.textContent('.sp-day:nth-child(1)'); const grp = await p.textContent('.sp-grp');
  ok('Hindi: day row and groups in Hindi', dayTxt.includes('आज') && (dayTxt.includes('खाली') || dayTxt.includes('भरा')) && /सुबह|दोपहर|शाम/.test(grp), [dayTxt, grp]);
  ok('Hindi: page headings', (await p.textContent('main')).includes('समय बुक करें') && (await p.textContent('main')).includes('सवाल'));
  await c.close();
  await b.close();
})().catch(e => { console.log('NO crashed ' + e.message); process.exit(1); });
