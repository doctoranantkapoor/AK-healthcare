// Browser check for test_voice.py: Listen on an Ask AI answer plays the loud AI voice through Web Audio (gain + limiter),
// and when the voice can't be made the phone's own voice reads it at full volume, a bit slower. Prints one JSON line.
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
const ck = (hi) => [{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B },
  { name: 'akcc', value: 'IN-UP', url: B }].concat(hi ? [{ name: 'akl', value: 'hi', url: B }] : []);
const spy = () => {  // record what the page does with sound, without needing speakers
  window.__ac = { made: 0, gain: null, comp: false, starts: 0 }; window.__say = [];
  const AC = window.AudioContext;
  window.AudioContext = function () {
    const c = new AC(); window.__ac.made++;
    const cg = c.createGain.bind(c); c.createGain = () => { const g = cg(); setTimeout(() => { window.__ac.gain = g.gain.value; }, 0); return g; };
    const cc = c.createDynamicsCompressor.bind(c); c.createDynamicsCompressor = () => { window.__ac.comp = true; return cc(); };
    const cb = c.createBufferSource.bind(c); c.createBufferSource = () => { const s = cb(); const st = s.start.bind(s); s.start = (...a) => { window.__ac.starts++; return st(...a); }; return s; };
    return c;
  };
  if (window.speechSynthesis) {
    window.speechSynthesis.speak = (u) => { window.__say.push({ text: u.text, volume: u.volume, rate: u.rate, lang: u.lang }); setTimeout(() => u.onend && u.onend(), 30); };
  }
};
(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] }); const R = { errors: [] };
  const ask = async (hi, broken) => {
    const c = await b.newContext({ viewport: { width: 390, height: 840 }, timezoneId: 'Asia/Kolkata' });
    await c.addCookies(ck(hi)); const p = await c.newPage();
    p.on('pageerror', e => R.errors.push(e.message)); await p.addInitScript(spy);
    const calls = []; p.on('response', r => { if (r.url().endsWith('/api/speak')) calls.push(r.status()); });
    if (broken) await p.route('**/api/speak', r => r.fulfill({ status: 503, body: '{"ok":false}', contentType: 'application/json' }));
    else await p.route('**/api/speak', async r => { await new Promise(x => setTimeout(x, 700)); await r.continue(); });  // a slow network: the status line shows
    await p.goto(B + '/helper', { waitUntil: 'networkidle' });
    await p.locator('#q').fill('What is a normal BP?');
    await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), p.locator('#askform [data-ask]').click()]);
    const lb = p.locator('#listen'); await lb.scrollIntoViewIfNeeded(); await p.evaluate(() => scrollBy(0, 150));
    await lb.click(); const during = (await lb.innerText()).trim(); const status = await p.locator('#loudsay').innerText().catch(() => '');
    await p.waitForTimeout(2500);
    const out = { calls, during, status, ac: await p.evaluate(() => window.__ac), say: await p.evaluate(() => window.__say),
      note: await p.locator('#loudnote').innerText(), after: (await lb.innerText()).trim() };
    await c.close(); return out;
  };
  { // old papers on My reports are typed onto the new pad by themselves, then the page reloads once and stops
    const c = await b.newContext({ viewport: { width: 390, height: 840 } }); await c.addCookies(ck(false)); const p = await c.newPage();
    p.on('pageerror', e => R.errors.push(e.message)); const reads = []; p.on('response', r => { if (/\/api\/reports\/\d+\/read$/.test(r.url())) reads.push(r.status()); });
    await p.goto(B + '/reports', { waitUntil: 'networkidle' }); R.oldBefore = await p.locator('#oldpp').count();
    await p.waitForTimeout(4000); await p.waitForLoadState('networkidle');
    R.oldAfter = await p.locator('#oldpp').count(); R.oldReads = reads.length;
    await p.goto(B + '/reports', { waitUntil: 'networkidle' }); await p.waitForTimeout(800); R.oldAgain = reads.length;
    await c.close();
  }
  R.loud = await ask(false, false);
  R.fallback = await ask(false, true);
  R.hindi = await ask(true, false);
  await b.close();
  console.log(JSON.stringify(R));
})().catch(e => { console.log(JSON.stringify({ crash: String(e) })); process.exit(1); });
