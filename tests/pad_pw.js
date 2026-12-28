// Browser check for test_pad.py: Dr. Anil's prescription (/notes/3) in Hindi keeps the pad's printed words, translates
// the rest, and prints on one A4 page. Prints one JSON line.
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
(async () => {
  const b = await chromium.launch(); const R = { errors: [] };
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'hi-IN', timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B },
    { name: 'akl', value: 'hi', url: B }, { name: 'akcc', value: 'IN-UP', url: B }]);
  const p = await c.newPage();
  p.on('pageerror', e => R.errors.push(e.message));
  await p.goto(B + '/notes/3', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
  R.name = (await p.textContent('.pad-name b')).trim();
  R.docs = (await p.textContent('.pad-docs')).trim();
  R.hiLeft = await p.evaluate(() => {
    const out = [], w = document.createTreeWalker(document.querySelector('.pad'), NodeFilter.SHOW_TEXT);
    const keep = /Paracetamol|PARACETAMOL|CBC|Test Patient|AK Healthcare|Rest at home|Fever and cough|Viral fever|1 tablet/;
    while (w.nextNode()) {
      const n = w.currentNode, t = n.textContent.trim(), el = n.parentElement;
      if (t && /[A-Za-z]{3,}/.test(t) && !el.closest('script,style,[translate=no]') && !keep.test(t)) out.push(t);
    }
    return out;
  });
  await p.emulateMedia({ media: 'print' });
  const pdf = await p.pdf({ format: 'A4', printBackground: true });
  R.pages = (pdf.toString('latin1').match(/\/Type\s*\/Page[^s]/g) || []).length;
  console.log(JSON.stringify(R));
  await b.close();
})();
