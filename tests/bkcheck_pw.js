// Browser checks for test_bkcheck.py: the clinic-visit "Check your booking" page, Home search for "doctors",
// the prescription's Share button, and Hindi on the new screens. Prints one JSON line at the end.
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
(async () => {
  const br = await chromium.launch(); const R = { errors: [], hiLeft: [] };
  const mk = async (tok, hi) => {
    const c = await br.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
    await c.addCookies([{ name: 'who', value: tok, url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B },
      { name: 'akl', value: hi ? 'hi' : 'en', url: B }]);
    const p = await c.newPage();
    p.on('pageerror', e => { if (!/Transition was aborted/.test(e.message)) R.errors.push(e.message); });
    return p;
  };
  const tap = async (p, sel) => { const l = p.locator(sel).first(); await l.evaluate(e => e.scrollIntoView({ block: 'center' })); await l.click(); };
  // 1. clinic visit: tap a time, Book → Check your booking → Confirm booking
  let p = await mk('tok-p1');
  await p.goto(B + '/visits?service=sid#book'); await p.waitForTimeout(400);
  await tap(p, '.sp-day:nth-child(3)'); await tap(p, '.sp-t:not(:disabled)');
  await p.fill('form#book [name=phone]', '9876543210').catch(() => {});
  await Promise.all([p.waitForNavigation(), tap(p, 'form#book button.btn:not([type=button])')]);
  R.check = (await p.locator('h1,h2').first().innerText()).trim();
  await Promise.all([p.waitForNavigation(), tap(p, '#bkcheck ~ form button.btn, form button:has-text("Confirm booking")')]);
  R.booked = /\/booking\/\d+/.test(p.url());
  // 2. Home search: "doctors"
  p = await mk('tok-p1'); await p.goto(B + '/'); await p.waitForTimeout(300);
  await p.locator('#hq').click(); await p.locator('#hq').type('doctors', { delay: 30 }); await p.waitForTimeout(700);
  const rows = p.locator('#hres a.mrow:not(.hmore)');
  R.docRows = await rows.count();
  R.docTitles = await rows.evaluateAll(a => a.map(x => (x.querySelector('b,.mt b') || x).innerText.trim().split('\n')[0]));
  R.seeAll = await p.locator('#hres .hmore[href^="/find?q=doctors"]').count() === 1;
  await p.locator('#hq').fill(''); await p.locator('#hq').dispatchEvent('input'); await p.waitForTimeout(200);
  R.hiddenEmpty = await p.locator('#hres').isHidden();
  // 3. the prescription: Share (the doctor writes one first, on the server side, from test_bkcheck.py)
  p = await mk('tok-p1');
  await p.addInitScript(() => { navigator.share = o => { window.__shared = o; return Promise.resolve(); }; });
  await p.goto(B + '/notes/5'); await tap(p, '#rxshare');
  R.shared = await p.evaluate(() => window.__shared && window.__shared.text);
  // 4. Hindi: no English left (patient and clinic data, medicine names, the website and numbers are allowed)
  const allowed = /^(Test Patient|New Patient|Amoxicillin 500 mg|1 capsule|Tooth decay, lower molar|Warm salt water rinse after meals\.|akhealthcare\.site|RMEE2108430 · akhealthcare\.site|Full blood count|CBC.*|SMS.*|\(UTC\):?|UTC)$/;
  const scan = async (tok, path, prep) => {
    const q = await mk(tok, true); await q.goto(B + path); if (prep) await prep(q); await q.waitForTimeout(900);
    const left = await q.evaluate(() => { const out = []; const w = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) { const t = n.nodeValue.trim(), el = n.parentElement;
        if (t && /[A-Za-z]{3,}/.test(t) && !el.closest('script,style,code,option,[translate=no]')) out.push(t); }
      document.querySelectorAll('main input[placeholder],main textarea[placeholder]').forEach(e => { if (/[A-Za-z]{3,}/.test(e.placeholder)) out.push(e.placeholder); });
      return out; });
    left.filter(t => !allowed.test(t) && /[A-Za-z]{3,}/.test(t.replace(/\b(SMS|CBC|ABHA|UPI|OPD)\b/g, ''))).forEach(t => R.hiLeft.push(path + ': ' + t.slice(0, 80)));
  };
  await scan('tok-p1', '/notes/5'); await scan('tok-o2', '/notes/5/write'); await scan('tok-p1', '/notes');
  await scan('tok-p1', '/visits?service=anil#book');
  await scan('tok-p2', '/visits?service=anil#book', async q => {
    await q.waitForTimeout(400); await tap(q, '.sp-day:nth-child(3)'); await tap(q, '.sp-t:not(:disabled)');
    await q.fill('form#book [name=phone]', '9876500001').catch(() => {});
    await Promise.all([q.waitForNavigation(), tap(q, 'form#book button.btn:not([type=button])')]);
    R.hiCheck = (await q.locator('h1,h2').first().innerText()).trim(); });
  console.log(JSON.stringify(R));
  await br.close();
})();
