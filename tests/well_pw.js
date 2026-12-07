const { chromium } = require('playwright');
const B = 'http://localhost:5056';
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  await ctx.addCookies([{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }]);
  const p = await ctx.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  for (const u of ['sleep', 'move']) { await p.goto(B + '/' + u); await p.screenshot({ path: `well_${u}.png`, fullPage: true }); }
  await p.goto(B + '/breathe');
  await p.click('#brgo');
  await p.waitForTimeout(1500);
  const a = await p.evaluate(() => [document.getElementById('br-in').hidden, document.getElementById('brb').className, document.getElementById('brt').textContent]);
  await p.screenshot({ path: 'well_breathe_in.png', fullPage: false });
  await p.waitForTimeout(4000);
  const c = await p.evaluate(() => [document.getElementById('br-out').hidden, document.getElementById('brb').className]);
  await p.click('#brstop');
  const d = await p.evaluate(() => [document.getElementById('br-ready').hidden, document.getElementById('brgo').hidden]);
  console.log('in:', a, 'out:', c, 'stopped:', d);
  await p.goto(B + '/lang/hi?next=/move'); await p.waitForTimeout(600); await p.screenshot({ path: 'well_move_hi.png', fullPage: true });
  await p.goto(B + '/lang/en?next=/health');
  await p.screenshot({ path: 'well_health.png', fullPage: true });
  console.log('errors', errs); await b.close();
})();
