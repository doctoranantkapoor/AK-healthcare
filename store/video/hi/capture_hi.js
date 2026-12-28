// Hindi screens for the Hindi guide video (same layout as ../capture.js)
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056', OUT = '/tmp/claude-0/video/hi/shots/';
const PAGES = [
  ['signup', '/login?mode=up', null], ['home', '/', 'tok-p1'], ['doctor', '/doctor', 'tok-p1'], ['slot', '/doctors/anil', 'tok-p1'], ['callbook', '/doctor', 'tok-p1'], ['pay', '/doctor', 'tok-p1'],
  ['video', '/booking/1', 'tok-p1'], ['notes', '/notes/5', 'tok-p1'], ['meds', '/meds/alarm?m=2&s=20:00', 'tok-p1'], ['vitals', '/vitals', 'tok-p1'],
  ['helper', '/helper', 'tok-p1'], ['chat', '/chat/d/anil', 'tok-p1'], ['card', '/emergency-card', 'tok-p1'], ['shops', '/shops', 'tok-p1'],
  ['family', '/family', 'tok-p1'], ['health', '/health', 'tok-p1'], ['tele', '/telehealth', 'tok-p1'], ['visits', '/visits?service=anil#book', 'tok-p1'],
];
const TG = { signup: 'form button.btn >> nth=-1', home: 'a.bigb[href="/doctor"]', doctor: 'text=बीपी, शुगर या थायरॉइड', pay: 'button:has-text("बुकिंग पक्की करें")',
  video: 'a.btn[href="/call/1"] >> nth=-1', notes: 'button:has-text("रिमाइंडर में डालें")', meds: '.akal-ok',
  vitals: 'text=डालने के लिए दबाएँ >> nth=0', helper: 'form[action*="check"] button >> nth=0', chat: '#rec, button[aria-label*="बोलकर"], .compose button >> nth=-1',
  card: 'text=108 पर कॉल करें >> nth=0', callbook: '#cbcall', slot: '.sp-t:not(:disabled) >> nth=2', shops: 'text=गूगल मैप्स में खोलें >> nth=-1', family: 'form button.btn >> nth=0' };
const BOX = {};
const ONLY = process.argv[2] ? process.argv[2].split(',') : null;
require('fs').mkdirSync(OUT, { recursive: true });
(async () => {
  const b = await chromium.launch({ args: ['--lang=hi-IN', '--autoplay-policy=no-user-gesture-required'] });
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
    if (name === 'slot') { await p.click('.sp-day:nth-child(2)').catch(e => console.log('day', e.message)); await p.waitForTimeout(400); }  // tomorrow: all 10 times, 2 booked
    if (name === 'callbook') {  // owner 2026-12-13: "book in the app, or call 9415232231" (the app itself never shows this number)
      await p.waitForTimeout(1500);
      await p.addStyleTag({ content: `.cbw{display:flex;flex-direction:column;gap:14px}.cbd{display:flex;align-items:center;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
.cbd:first-of-type{border-top:0}.cbd img{width:56px;height:56px;border-radius:50%;object-fit:cover;box-shadow:0 3px 10px rgba(211,47,47,.25)}.cbd b{display:block;font-size:17px}
.cbd small{display:block;color:var(--muted);font-size:14px;margin-top:2px}.cbd small i{font-style:normal;color:var(--ink);font-weight:700}
.cbor{text-align:center;font-weight:800;color:var(--muted);font-size:16px;display:flex;align-items:center;gap:10px}.cbor:before,.cbor:after{content:"";flex:1;height:1px;background:var(--line)}
.cbn{font-size:40px;font-weight:900;color:var(--accent);letter-spacing:.5px;text-align:center;margin:6px 0 10px}.cbc{text-align:center}
#cbcall{width:100%;justify-content:center;font-size:18px;padding:14px}` });
      await p.evaluate(() => {
        const m = document.querySelector('main'), ph = m.querySelector('.phead');
        if (ph) { const h = ph.querySelector('h1,h2'); if (h) h.textContent = 'अपॉइंटमेंट लें'; const sub = ph.querySelector('p,.sub,small,.muted'); if (sub) sub.textContent = 'ऐप से या फ़ोन से'; }
        const doc = (k, n, r, v, c) => `<div class="cbd"><img src="/photos/${k}.jpg?v=1" alt=""><div><b>${n}</b><small>${r}</small><small>वीडियो कॉल <i>₹${v}</i> · क्लिनिक में <i>₹${c}</i></small></div></div>`;
        const box = document.createElement('div'); box.className = 'cbw';
        box.innerHTML = `<div class="card"><h3>📱 ऐप से बुकिंग</h3><p class="muted sm">डॉक्टर चुनें, समय चुनें, बुकिंग पक्की करें।</p>`
          + doc('anil', 'डॉ. अनिल कपूर', 'एमडी (मेडिसिन)', '1,500', '1,000') + doc('sid', 'डॉ. सिद्धार्थ कपूर', 'दाँतों के डॉक्टर', '500', '250') + `</div>`
          + `<div class="cbor">या</div>`
          + `<div class="card cbc"><h3>📞 फ़ोन करके अपॉइंटमेंट</h3><div class="cbn">94152 32231</div><a class="btn" id="cbcall">📞 कॉल करें</a>`
          + `<p class="muted sm" style="margin-top:10px">कॉल करके अपना समय लें।</p></div>`;
        [...m.children].forEach(e => { if (e !== ph) e.remove(); }); m.appendChild(box);
      });
      await p.waitForTimeout(800);
    }
    if (name === 'pay') {  // 2026-12-28: no online payment for a clinic visit any more; show "Check your booking" (tomorrow 12:00 with Dr. Anil, the time tapped in step 4)
      const tom = new Date(Date.now() + 5.5 * 3600e3 + 86400e3).toISOString().slice(0, 10);
      await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), p.evaluate(sl => {
        const f = document.createElement('form'); f.method = 'post'; f.action = '/book';
        for (const [k, v] of Object.entries({ service: 'anil', phone: '9876543210', slot: sl })) { const i = document.createElement('input'); i.type = 'hidden'; i.name = k; i.value = v; f.appendChild(i); }
        document.body.appendChild(f); f.submit(); }, tom + 'T12:00')]);
      await p.waitForTimeout(1500);  // step 4 (captured on Sun 27 Dec) picks Mon 28 Dec at 12:00: show the same day here
      await p.evaluate(() => { const w = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT); let n;
        while ((n = w.nextNode())) if (/\d+ दिसंबर/.test(n.nodeValue)) n.nodeValue = 'सोम, 28 दिसंबर'; });
    }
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
    await p.addStyleTag({ content: '*{animation:none!important;transition:none!important}.toast,#dose-bn{display:none!important}' });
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
    if (name === 'slot') {  // 2026-12-14: the same page right after the tap (the time turns red and "आपने चुना" shows)
      await p.locator(TG.slot).first().click(); await p.waitForTimeout(600);
      await p.addStyleTag({ content: '*{animation:none!important;transition:none!important}' });
      await p.screenshot({ path: OUT + name + '-after.png', fullPage: true });
    }
    console.log('captured', name, path);
    await c.close();
  }
  await b.close();
  const f = '/tmp/claude-0/video/hi/boxes.json'; let old = {}; try { old = JSON.parse(require('fs').readFileSync(f)); } catch (e) {}
  require('fs').writeFileSync(f, JSON.stringify(Object.assign(old, BOX), null, 1)); console.log(JSON.stringify(BOX));
})();
