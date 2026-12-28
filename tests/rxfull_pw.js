// Browser check for test_rxfull.py: the clinic prescription on a phone. Share PDF on a phone without a share sheet
// saves the PDF, the sheet fits 360 px (Dr. Anil's pad and Dr. Siddharth's dental pad), print = 1 or 2 A4 pages,
// and in Hindi nothing is left in English outside the printed pad, names and medicines. Prints one JSON line.
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
const ck = (hi) => [{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B },
  { name: 'akcc', value: 'IN-UP', url: B }].concat(hi ? [{ name: 'akl', value: 'hi', url: B }] : []);
(async () => {
  const b = await chromium.launch(); const R = { errors: [] };
  const c = await b.newContext({ viewport: { width: 360, height: 780 }, acceptDownloads: true, timezoneId: 'Asia/Kolkata' });
  await c.addCookies(ck(false));
  const p = await c.newPage();
  p.on('pageerror', e => R.errors.push(e.message));
  await p.addInitScript(() => { try { delete Navigator.prototype.share; delete Navigator.prototype.canShare; } catch (e) {} });
  await p.goto(B + '/notes/1', { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  R.wide = await p.evaluate(() => document.documentElement.scrollWidth);
  const btn = p.locator('#rxpdf'); await btn.scrollIntoViewIfNeeded(); await p.evaluate(() => scrollBy(0, 200));
  try {
    const [d] = await Promise.all([p.waitForEvent('download', { timeout: 30000 }), btn.click()]);
    const fs = require('fs'); const f = await d.path(); R.sharePdf = fs.readFileSync(f).slice(0, 8).toString('latin1');
  } catch (e) { R.sharePdf = 'no download: ' + e.message; }
  await p.emulateMedia({ media: 'print' });
  const pdf = await p.pdf({ format: 'A4', printBackground: true });
  R.printPages = (pdf.toString('latin1').match(/\/Type\s*\/Page[^s]/g) || []).length;
  await p.emulateMedia({ media: 'screen' });
  await p.goto(B + '/notes/5', { waitUntil: 'networkidle' }); await p.waitForTimeout(400);
  R.wide5 = await p.evaluate(() => document.documentElement.scrollWidth);
  const h = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'hi-IN', timezoneId: 'Asia/Kolkata' });
  await h.addCookies(ck(true));
  const q = await h.newPage(); q.on('pageerror', e => R.errors.push(e.message));
  await q.goto(B + '/notes/1', { waitUntil: 'networkidle' }); await q.waitForTimeout(1500);
  R.hiLeft = await q.evaluate(() => {
    const out = [], root = document.querySelector('main') || document.body, w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const keep = /AK Healthcare|Kapoor|Test Patient|Penicillin|Dr\.|RX-|Tab|Syp|Cap|mg|CBC|PDF|BP|SpO|kg|cm|Paracetamol|Fever|cough|Viral|Rest|tablet|^[A-Z0-9 .:\/-]+$/;
    while (w.nextNode()) {
      const n = w.currentNode, t = n.textContent.trim(), el = n.parentElement;
      if (t && /[A-Za-z]{3,}/.test(t) && !el.closest('script,style,[translate=no],.rx-meds,.rxmt,.rx-sec p,.rx-doc,.pad,.dpad') && !keep.test(t)) out.push(t);
    }
    return out.slice(0, 12);
  });
  console.log(JSON.stringify(R));
  await b.close();
})();
