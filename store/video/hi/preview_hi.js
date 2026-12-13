const { chromium } = require('playwright');
(async () => { const b = await chromium.launch({ args: ['--allow-file-access-from-files'] }); const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  p.on('pageerror', e => console.log('ERR', e.message)); p.on('console', m => console.log('LOG', m.text()));
  await p.goto('file:///tmp/claude-0/video/hi/stage_hi.html'); const total = await p.evaluate(() => window.ready); console.log('total', total);
  for (const t of process.argv.slice(2).map(Number)) { await p.evaluate(t => seek(t), t); await p.screenshot({ path: `/tmp/claude-0/video/hi/pv_${t}.png` }); }
  const ev = await p.evaluate(() => window.EVENTS); require('fs').writeFileSync('/tmp/claude-0/video/hi/events.json', JSON.stringify({ total, ev }));
  await b.close(); })();
