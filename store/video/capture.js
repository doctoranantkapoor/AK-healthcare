// Captures the app pages for the promo video: content (header and tab bar hidden, full height) + header + tab bar.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056', OUT = '/tmp/claude-0/video/shots/';
const PAGES = [
  ['front', '/', null], ['home', '/', 'tok-p1'], ['doctor', '/doctor', 'tok-p1'], ['visits', '/visits?service=anil#book', 'tok-p1'],
  ['tele', '/telehealth', 'tok-p1'], ['booking', '/booking/4', 'tok-p1'], ['notes', '/notes/5', 'tok-p1'], ['chat', '/chat/d/anil', 'tok-p1'],
  ['meds', '/meds', 'tok-p1'], ['vitals', '/vitals', 'tok-p1'], ['sugar', '/sugar', 'tok-p1'], ['health', '/health', 'tok-p1'],
  ['body', '/health/body', 'tok-p1'], ['sleep', '/sleep', 'tok-p1'], ['records', '/health/records', 'tok-p1'], ['report', '/report', 'tok-p1'],
  ['card', '/emergency-card', 'tok-p1'], ['helper', '/helper', 'tok-p1'], ['bodymap', '/bodymap', 'tok-p1'], ['teeth', '/teeth', 'tok-p1'],
  ['shops', '/shops', 'tok-p1'], ['abroad', '/abroad', 'tok-p1'], ['family', '/family', 'tok-p1'], ['lang', '/language', 'tok-p1'],
  ['account', '/account', 'tok-p1'], ['install', '/install', 'tok-p1'], ['aftercare', '/aftercare/extraction', 'tok-p1'], ['unwell', '/health/unwell', 'tok-p1'],
];
const ONLY = process.argv[2] ? process.argv[2].split(',') : null;
(async () => {
  const b = await chromium.launch();
  for (const [name, path, tok] of PAGES) {
    if (ONLY && !ONLY.includes(name)) continue;
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, locale: 'en-IN', timezoneId: 'Asia/Kolkata',
      geolocation: { latitude: 28.4436, longitude: 80.5872 }, permissions: ['geolocation'] });
    const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akcc', value: 'IN-UP', url: BASE }];
    if (tok) ck.push({ name: 'who', value: tok, url: BASE }, { name: 'at', value: 'x', url: BASE });
    await c.addCookies(ck);
    await c.route('**/api/shops**', r => r.fulfill({ status: 503, body: '{}' }));  // the real Google map only (no test list)
    const p = await c.newPage();
    await p.goto(BASE + path, { waitUntil: 'networkidle' }).catch(() => {});
    if (name === 'shops') { await p.click('#useloc'); await p.waitForTimeout(7000); }
    if (name === 'helper') {
      await p.fill('textarea, input[name=q]', 'My BP this morning was 152/96. Is that okay?').catch(() => {});
      await p.click('button:has-text("Ask")').catch(() => {});
      await p.waitForTimeout(6000);
    }
    await p.waitForTimeout(700);
    await p.addStyleTag({ content: '*{animation:none!important;transition:none!important}.toast{display:none!important}' });
    await p.screenshot({ path: OUT + name + '-view.png' });
    const hdr = await p.$('header.bar'); if (hdr) await hdr.screenshot({ path: OUT + name + '-head.png' });
    const tabs = await p.$('nav.tabs'); if (tabs) await tabs.screenshot({ path: OUT + name + '-tabs.png' });
    await p.addStyleTag({ content: 'header.bar,nav.tabs{display:none!important}body{padding-bottom:24px!important}' });
    await p.waitForTimeout(200);
    await p.screenshot({ path: OUT + name + '-full.png', fullPage: true });
    console.log('captured', name, path);
    await c.close();
  }
  await b.close();
})();
