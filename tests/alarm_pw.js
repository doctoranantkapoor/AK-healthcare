// Medicine alarm in Chromium (owner 2026-12-14: a siren "like the ambulance ... or the police car", with the
// patient's name). Tapping a reminder opens /meds/alarm: the red screen, the name, the medicine, the siren playing,
// "I took it" ticks the dose. A dose that becomes due while the app is open rings by itself. Prints OK/NO lines.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 200)));
const [MID, SLOT] = process.argv.slice(2);
async function ctx(b, who, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang || 'en', url: BASE }];
  if (who) ck.push({ name: 'who', value: who, url: BASE }, { name: 'at', value: 'x', url: BASE });
  await c.addCookies(ck); const p = await c.newPage(); const errs = [];
  // Chrome's own note when a link is tapped while the page-change animation still runs (the page opens normally)
  p.on('pageerror', e => { if (!/^Transition was aborted because of invalid state/.test(e.message)) errs.push(e.message); }); return [c, p, errs];
}
(async () => {
  // the phone has already allowed sound for the app (an installed app, or after the first tap)
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  // 1. tapping the reminder opens the alarm
  let [c, p, errs] = await ctx(b, 'tok-p1');
  await p.goto(`${BASE}/meds/alarm?m=${MID}&s=${SLOT}`); await p.waitForTimeout(900);
  ok('the red alarm screen opens', await p.isVisible('.akal'));
  ok('with the patient\'s name', (await p.textContent('.akal h2')) === 'Test, time for your medicine', await p.textContent('.akal h2'));
  ok('the medicine and dose', (await p.textContent('.akal-med')) === 'Metformin · 500 mg', await p.textContent('.akal-med'));
  ok('the time', (await p.textContent('.akal-sub')) === '2:00 PM', await p.textContent('.akal-sub'));
  ok('Hindi line too', (await p.textContent('.akal-hi')) === 'दवा का समय हो गया');
  ok('the siren is playing', await p.evaluate(() => !!(window.__akSiren && window.__akSiren.state === 'running')));
  ok('no "play" button needed when the sound plays', !(await p.isVisible('.akal-play')));
  await p.click('.akal-ok'); await p.waitForTimeout(900);
  ok('"I took it" closes the alarm and opens my medicines', !(await p.isVisible('.akal')) && p.url().endsWith('/meds'), p.url());
  const w = await (await p.request.get(BASE + '/fake/writes')).json();
  ok('the dose is ticked', w.some(x => x.table === 'medicine_logs' && x.method === 'POST' && x.body && String(x.body.medicine_id) === MID && x.body.slot === SLOT), w.slice(-3));
  await p.goto(`${BASE}/meds/alarm?m=${MID}&s=${SLOT}`); await p.waitForTimeout(500);
  ok('opening the same reminder again: already taken, no alarm', !(await p.isVisible('.akal')) && p.url().endsWith('/meds'), p.url());
  ok('no script errors (alarm)', errs.length === 0, errs);
  await c.close();

  // 2. "Try the alarm", then Stop
  [c, p, errs] = await ctx(b, 'tok-p1');
  await p.goto(BASE + '/meds'); await p.waitForTimeout(300);
  await p.click('details.alarmset summary'); await p.click('a[href="/meds/alarm?test=1"]'); await p.waitForTimeout(900);
  ok('"Try the alarm" rings with a test screen', await p.isVisible('.akal') && (await p.textContent('.akal h2')) === 'Test, this is your medicine alarm');
  await p.click('.akal-stop'); await p.waitForTimeout(300);
  ok('"Stop the alarm" closes it', !(await p.isVisible('.akal')));
  await p.click('#ring-again'); await p.waitForTimeout(400);
  ok('"Ring the alarm again" rings again', await p.isVisible('.akal'));
  ok('no script errors (test alarm)', errs.length === 0, errs);
  await c.close();

  // 2b. in Hindi: the big line with the name is Hindi too
  [c, p, errs] = await ctx(b, 'tok-p1', 'hi');
  await p.goto(BASE + '/meds/alarm?test=1'); await p.waitForTimeout(1500);
  ok('Hindi: "Test, यह आपकी दवा का अलार्म है"', (await p.textContent('.akal h2')) === 'Test, यह आपकी दवा का अलार्म है', await p.textContent('.akal h2'));
  ok('Hindi: the extra Hindi line is not shown twice', !(await p.isVisible('.akal-hi')));
  ok('no script errors (Hindi)', errs.length === 0, errs);
  await c.close();

  // 3. the app is open when a dose becomes due: it rings by itself, once
  [c, p, errs] = await ctx(b, 'tok-p1');
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit', hour12: true })
    .formatToParts(new Date()).map(x => [x.type, x.value]));
  const add = await p.request.post(BASE + '/meds/add', { form: { name: 'Insulin', dose: '10 units', th0: parts.hour, tm0: parts.minute, ta0: parts.dayPeriod.toUpperCase() }, maxRedirects: 0 });
  ok('a medicine due right now is added', [302, 303].includes(add.status()), add.status());
  await p.goto(BASE + '/health'); await p.waitForTimeout(1500);
  ok('a dose due now rings on any page', await p.isVisible('.akal') && (await p.textContent('.akal-med')).startsWith('Insulin'), await p.isVisible('.akal'));
  await p.click('.akal-stop'); await p.waitForTimeout(200);
  await p.goto(BASE + '/doctor'); await p.waitForTimeout(1500);
  ok('after Stop it does not ring again on the next page (the banner stays)', !(await p.isVisible('.akal')) && await p.isVisible('#dose-bn'));
  ok('no script errors (open app)', errs.length === 0, errs);
  await c.close();

  // 4. never during a video call; never for signed-out visitors
  [c, p, errs] = await ctx(b, null);
  await p.goto(BASE + '/'); await p.waitForTimeout(300);
  ok('signed out: no alarm script', await p.evaluate(() => typeof window.akAlarm === 'undefined'));
  await c.close();
  await b.close();
})();
