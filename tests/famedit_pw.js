// Change a family member in Chromium (test_famedit.py). Prints OK/NO lines. Needs FID (a family member of tok-p1).
const { chromium } = require('playwright');
const BASE = 'http://localhost:' + (process.env.PORT || '5056');
const FID = process.env.FID;
const ok = (n, c, x) => console.log((c ? 'OK ' : 'NO ') + n + (c ? '' : ' ' + JSON.stringify(x === undefined ? '' : x).slice(0, 300)));
async function ctx(b, lang) {
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'aklq', value: '1', url: BASE }, { name: 'akl', value: lang, url: BASE },
                      { name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }]);
  const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message)); return [c, p, errs];
}
// English words left on a Hindi page: people's names and typed words are allowed
async function english(p) {
  return p.evaluate(() => {
    const allow = /Riya S\. Kapoor|Riya|Arjun Kapoor|Nani|Grandchild|Grandmother|Kapoor|Test Patient|AI|108/g;
    const out = []; const w = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT);
    let n; while ((n = w.nextNode())) {
      const t = n.nodeValue.trim(); const pn = n.parentNode;
      if (!t || ['SCRIPT', 'STYLE', 'OPTION'].includes(pn.nodeName) || pn.closest('[hidden]')) continue;
      if (/[A-Za-z]{3,}/.test(t.replace(allow, ''))) out.push(t);
    }
    return out;
  });
}
(async () => {
  const b = await chromium.launch();
  let [c, p, errs] = await ctx(b, 'en');
  await p.goto(BASE + '/family', { waitUntil: 'networkidle' });
  const btn = p.locator(`a[href="/family/${FID}/edit"]`);
  await btn.scrollIntoViewIfNeeded(); await p.evaluate(() => scrollBy(0, 120));
  const box = await btn.boundingBox(); const vw = p.viewportSize().width;
  ok('English: Change button fits on a 390 px phone', box && box.x >= 0 && box.x + box.width <= vw, box);
  await btn.click(); await p.waitForLoadState('networkidle');
  ok('English: Change opens the change page', p.url().endsWith(`/family/${FID}/edit`), p.url());
  const oth = p.locator('label.oth').first();
  await p.selectOption('select[name="relation"]', 'other');
  ok('English: choosing Other shows the box to type', await oth.isVisible());
  await p.fill('#relation_other', 'Grandchild');
  await p.fill('input[name="name"]', 'Riya S. Kapoor');
  const save = p.locator('button:has-text("Save changes")'); await save.scrollIntoViewIfNeeded(); await p.evaluate(() => scrollBy(0, 160));
  await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), save.click()]);
  ok('English: Save changes goes back to My family', p.url().endsWith('/family'), p.url());
  ok('English: the list shows the new details', (await p.textContent('main')).includes('Riya S. Kapoor') && (await p.textContent('main')).includes('Grandchild'));
  ok('English: no script errors', errs.length === 0, errs);
  await c.close();

  [c, p, errs] = await ctx(b, 'hi');
  await p.goto(BASE + '/family', { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  let left = await english(p);
  ok('Hindi: no English on My family', left.length === 0, left);
  ok('Hindi: the Change button is in Hindi', (await p.locator(`a[href="/family/${FID}/edit"]`).textContent()).trim() === 'बदलें',
     await p.locator(`a[href="/family/${FID}/edit"]`).textContent());
  await p.goto(BASE + `/family/${FID}/edit`, { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
  left = await english(p);
  ok('Hindi: no English on the change page', left.length === 0, left);
  const sv = (await p.locator('form button.btn').last().textContent()).trim();
  ok('Hindi: the save button is in Hindi', sv && !/[A-Za-z]/.test(sv), sv);
  ok('Hindi: no script errors', errs.length === 0, errs);
  await b.close();
})();
