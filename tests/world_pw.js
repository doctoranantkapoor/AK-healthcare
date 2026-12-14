// In-browser checks for patients outside India (run by test_world.py): the local emergency number replaces 112 only
// for emergency words (never in a reading like 182/112), India time + "Your time" on the patient's clock, Hindi first.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const ok = (n, c, x) => console.log((c ? 'PASS ' : 'FAIL ') + n + (c ? '' : ' :: ' + JSON.stringify(x)));
(async () => {
  const b = await chromium.launch();
  const ctx = async (cc, tz, who, lang) => {
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, timezoneId: tz, extraHTTPHeaders: cc ? { 'x-vercel-ip-country': cc } : {} });
    const ck = [];
    if (who) ck.push({ name: 'who', value: who, url: BASE }, { name: 'at', value: 'x', url: BASE });
    if (ck.length) await c.addCookies(ck);
    const p = await c.newPage();
    if (lang) { await p.goto(BASE + '/lang/' + lang); }
    return [c, p];
  };
  // 1. USA, phone on New York time: 911 everywhere an emergency is meant
  let [c, p] = await ctx('US', 'America/New_York');
  await p.goto(BASE + '/'); await p.waitForTimeout(400);
  const tels = await p.$$eval('a[href^="tel:"]', a => a.map(x => x.getAttribute('href')));
  ok('USA: emergency button calls 911', tels.length && tels.every(t => t === 'tel:911'), tels);
  ok('USA: button says Call 911', (await p.textContent('.fr-sos')).includes('Call 911'), await p.textContent('.fr-sos'));
  await p.evaluate(() => { const d = document.createElement('p'); d.id = 't1'; d.textContent = 'Your BP was 182/112. If you also have chest pain, call 112 now.';
    const e = document.createElement('p'); e.id = 't2'; e.innerHTML = 'Glucose <b>112</b> mg/dL'; document.querySelector('main').append(d, e); });
  await p.waitForTimeout(200);
  ok('a reading 182/112 is untouched, the call line changes', (await p.textContent('#t1')) === 'Your BP was 182/112. If you also have chest pain, call 911 now.', await p.textContent('#t1'));
  ok('a sugar reading of 112 is untouched', (await p.textContent('#t2')) === 'Glucose 112 mg/dL', await p.textContent('#t2'));
  await c.close();
  // 2. USA in Hindi: the Hindi sentence arrives first, then 911 goes into it
  [c, p] = await ctx('US', 'America/New_York', null, 'hi');
  await p.goto(BASE + '/'); await p.waitForTimeout(1200);
  const sos = await p.textContent('.fr-sos');
  ok('USA in Hindi: Hindi text with 911', /[ऀ-ॿ]/.test(sos) && sos.includes('911') && !sos.includes('112'), sos);
  await c.close();
  // 3. someone in India on a foreign VPN: phone on India time, so 112 stays
  [c, p] = await ctx('US', 'Asia/Kolkata');
  await p.goto(BASE + '/'); await p.waitForTimeout(300);
  ok('VPN in India: 112 stays', (await p.$$eval('a[href^="tel:"]', a => a.map(x => x.getAttribute('href')))).every(t => t === 'tel:112'));
  await c.close();
  // 4. Nepal: 102
  [c, p] = await ctx('NP', 'Asia/Kathmandu');
  await p.goto(BASE + '/abroad'); await p.waitForTimeout(300);
  ok('Nepal: /abroad call button is 102', (await p.$$eval('a[href^="tel:"]', a => a.map(x => x.getAttribute('href')))).includes('tel:102'));
  await c.close();
  // 5. Moscow, signed in: India time box + "Your time (Moscow)", saved time zone
  [c, p] = await ctx('RU', 'Europe/Moscow', 'tok-p1');
  await p.goto(BASE + '/telehealth'); await p.waitForTimeout(600);
  // patients only get the 10 time buttons since 2026-12-14; the old date-and-time box is hidden but still has its helper lines
  await p.$eval('.sp-other', e => { e.hidden = false; e.open = true; });
  await p.fill('input[name=when]', '2027-01-05T10:00'); await p.dispatchEvent('input[name=when]', 'input');
  const yt = (await p.$$eval('.yt', a => a.map(x => x.textContent)));
  // since 2026-12-08 the patient picks the time on their own clock: 10:00 in Moscow is 12:30 PM in India
  ok('Moscow: the time box is in Moscow time and shows India time under it', yt.some(t => t.includes('India time: Tue 5 Jan, 12:30 PM')), yt);
  ok('Moscow: video-call hours shown on the patient\'s clock', yt.some(t => t.includes('your time: 6:30 AM – 5:30 PM')), yt);
  ok('Moscow: the form sends the phone\'s time zone', (await p.$eval('form input[name=tz]', x => x.value).catch(() => '')) === 'Europe/Moscow');
  await p.fill('input[name=when]', '2027-01-05T19:00'); await p.dispatchEvent('input[name=when]', 'input');
  ok('Moscow: a night time (9:30 PM India) is marked', await p.$$eval('.yt-bad', a => a.length > 0));
  ok('Moscow: booked calls show Your time', yt.filter(t => t.startsWith('Your time (Moscow)')).length >= 1, yt);
  const ck = (await c.cookies()).find(x => x.name === 'aktz');
  ok('Moscow: phone time zone remembered', ck && decodeURIComponent(ck.value) === 'Europe/Moscow', ck);
  const saved = await p.evaluate(() => { try { return localStorage.getItem('aktzs') } catch (e) { return 'err' } });
  ok('Moscow: time zone sent to the app', saved === 'Europe/Moscow', saved);
  await c.close();
  // 6. India, signed in: no extra lines, nothing sent
  [c, p] = await ctx('IN', 'Asia/Kolkata', 'tok-p1');
  let posted = false; p.on('request', r => { if (r.url().endsWith('/api/tz')) posted = true; });
  await p.evaluate(() => { try { localStorage.clear() } catch (e) {} }).catch(() => {});
  await p.goto(BASE + '/telehealth'); await p.waitForTimeout(500);
  ok('India: no Your time lines', (await p.$$('.yt')).length === 0);
  ok('India: nothing sent about the time zone', !posted);
  await c.close();
  await b.close();
})().catch(e => { console.log('FAIL crashed ' + e.message); process.exit(1); });
