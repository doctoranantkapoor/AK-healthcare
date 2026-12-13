// node preview3.js t1 t2 ... -> v3/p-<t>.jpg (half size)
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto('file:///tmp/claude-0/video/stage3.html'); const total = await p.evaluate(() => window.ready);
  for (const t of process.argv.slice(2)) { await p.evaluate(t => seek(t), +t); await p.screenshot({ path: `/tmp/claude-0/video/v3/p-${t}.jpg`, type: 'jpeg', quality: 80 }); }
  console.log('total', total, 'errors', JSON.stringify(errs)); await b.close();
})();
