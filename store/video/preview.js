const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  p.on('pageerror', e => console.log('ERR', e.message)); p.on('console', m => { if (m.type() === 'error') console.log('console', m.text()); });
  await p.goto('file:///tmp/claude-0/video/stage.html');
  const total = await p.evaluate(() => window.ready); console.log('total', total);
  const ts = (process.argv[2] || '2.6,5.4,8.0,9.0,52,62,128').split(',').map(Number);
  for (const t of ts) { await p.evaluate(t => seek(t), t); await p.screenshot({ path: `prev-${t}.jpg`, type: 'jpeg', quality: 85 }); }
  await b.close();
})();
