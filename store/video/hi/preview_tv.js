const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto('file:///tmp/claude-0/video/hi/stage_tv.html'); await p.evaluate(() => window.ready);
  for (const t of process.argv.slice(2).map(Number)) { await p.evaluate(x => seek(x), t); await p.screenshot({ path: `/tmp/claude-0/video/hi/tv_${t}.png` }); }
  console.log('errors:', errs.length, errs.slice(0, 3).join(' | '));
  await b.close();
})();
