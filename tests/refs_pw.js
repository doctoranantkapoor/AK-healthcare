const { chromium, devices } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ ...devices['Pixel 7'] });
  await c.addCookies([{ name: 'who', value: 'tok-o1', url: 'http://localhost:5056' }, { name: 'at', value: 'x', url: 'http://localhost:5056' }]);
  const p = await c.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:5056/refs'); await p.screenshot({ path: 'refs_doc.png', fullPage: true });
  await p.goto('http://localhost:5056/articles'); await p.screenshot({ path: 'refs_art.png', fullPage: true });
  console.log('errors', errs); await b.close();
})();
