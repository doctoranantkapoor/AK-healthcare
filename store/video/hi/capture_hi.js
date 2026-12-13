// Hindi screens for the Hindi guide video (same layout as ../capture.js)
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056', OUT = '/tmp/claude-0/video/hi/shots/';
const PAGES = [
  ['signup', '/login?mode=up', null], ['home', '/', 'tok-p1'], ['doctor', '/doctor', 'tok-p1'], ['pay', '/booking/2', 'tok-p1'],
  ['video', '/booking/1', 'tok-p1'], ['notes', '/notes/5', 'tok-p1'], ['meds', '/meds', 'tok-p1'], ['vitals', '/vitals', 'tok-p1'],
  ['helper', '/helper', 'tok-p1'], ['chat', '/chat/d/anil', 'tok-p1'], ['card', '/emergency-card', 'tok-p1'], ['shops', '/shops', 'tok-p1'],
  ['family', '/family', 'tok-p1'], ['health', '/health', 'tok-p1'], ['tele', '/telehealth', 'tok-p1'], ['visits', '/visits?service=anil#book', 'tok-p1'],
];
const TG = { signup: 'form button.btn >> nth=-1', home: 'a.bigb[href="/doctor"]', doctor: 'text=बीपी, शुगर या थायरॉइड', pay: 'button:has-text("पैसे दें")',
  video: 'a.btn[href="/call/1"] >> nth=-1', notes: 'button:has-text("रिमाइंडर में डालें")', meds: 'form[action="/meds/dose"] button >> nth=2',
  vitals: 'text=डालने के लिए दबाएँ >> nth=0', helper: 'form[action*="check"] button >> nth=0', chat: '#rec, button[aria-label*="बोलकर"], .compose button >> nth=-1',
  card: 'text=112 पर कॉल करें >> nth=0', shops: 'text=गूगल मैप्स में खोलें >> nth=-1', family: 'form button.btn >> nth=0' };
const BOX = {};
const ONLY = process.argv[2] ? process.argv[2].split(',') : null;
require('fs').mkdirSync(OUT, { recursive: true });
(async () => {
  const b = await chromium.launch({ args: ['--lang=hi-IN'] });
  for (const [name, path, tok] of PAGES) {
    if (ONLY && !ONLY.includes(name)) continue;
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, locale: 'hi-IN', timezoneId: 'Asia/Kolkata',
      geolocation: { latitude: 28.4436, longitude: 80.5872 }, permissions: ['geolocation'] });
    const ck = [{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: 'hi', url: BASE }, { name: 'akcc', value: 'IN-UP', url: BASE }];
    if (tok) ck.push({ name: 'who', value: tok, url: BASE }, { name: 'at', value: 'x', url: BASE });
    await c.addCookies(ck);
    await c.route('**/api/shops**', r => r.fulfill({ status: 503, body: '{}' }));
    const p = await c.newPage();
    await p.goto(BASE + path, { waitUntil: 'networkidle' }).catch(() => {});
    if (name === 'shops') { await p.click('#useloc').catch(() => {}); await p.waitForTimeout(7000); }
    if (name === 'helper') {
      await p.fill('textarea, input[name=q]', 'आज सुबह मेरा बीपी 152/96 था। क्या यह ठीक है?').catch(() => {});
      await p.click('button[data-ask]').catch(() => {});
      await p.waitForTimeout(6000);
    }
    if (name === 'family') {
      await p.waitForTimeout(1500);
      await p.fill('form input[name=name]', 'आरव').catch(e => console.log('fill name', e.message));
      await p.selectOption('form select[name=sex]', { index: 2 }).catch(e => console.log('sex', e.message));
      await p.fill('form input[type=date]', '2019-05-05').catch(e => console.log('date', e.message));
      await p.evaluate(() => document.activeElement && document.activeElement.blur());
    }
    await p.waitForTimeout(1800);
    await p.addStyleTag({ content: '*{animation:none!important;transition:none!important}.toast{display:none!important}' });
    await p.screenshot({ path: OUT + name + '-view.png' });
    const hdr = await p.$('header.bar'); if (hdr) await hdr.screenshot({ path: OUT + name + '-head.png' });
    const tabs = await p.$('nav.tabs'); if (tabs) await tabs.screenshot({ path: OUT + name + '-tabs.png' });
    if (name === 'chat') {  // the chat fills the screen between the header and the tabs: capture exactly that part, with the 🎤 button
      const top = await hdr.evaluate(e => e.getBoundingClientRect().bottom), bot = await tabs.evaluate(e => e.getBoundingClientRect().top);
      BOX[name] = await p.locator('#cmic').evaluate((e, y0) => { const r = e.getBoundingClientRect(); return [r.left, r.top - y0, r.right, r.bottom - y0, e.textContent.trim()]; }, top);
      await p.screenshot({ path: OUT + name + '-full.png', clip: { x: 0, y: top, width: 390, height: bot - top } });
      console.log('captured', name, path, 'screen part', top, bot); await c.close(); continue;
    }
    await p.addStyleTag({ content: 'header.bar,nav.tabs{display:none!important}body{padding-bottom:24px!important}' });
    await p.waitForTimeout(200);
    if (TG[name]) { try { const el = p.locator(TG[name]).first(); BOX[name] = await el.evaluate(e => { const r = e.getBoundingClientRect(); return [r.left, r.top + scrollY, r.right, r.bottom + scrollY, e.textContent.trim().slice(0, 40)]; }); } catch (e) { BOX[name] = 'ERR ' + e.message.slice(0, 80); } }
    await p.screenshot({ path: OUT + name + '-full.png', fullPage: true });
    console.log('captured', name, path);
    await c.close();
  }
  await b.close();
  const f = '/tmp/claude-0/video/hi/boxes.json'; let old = {}; try { old = JSON.parse(require('fs').readFileSync(f)); } catch (e) {}
  require('fs').writeFileSync(f, JSON.stringify(Object.assign(old, BOX), null, 1)); console.log(JSON.stringify(BOX));
})();
