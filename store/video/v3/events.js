const { chromium } = require('playwright'); const fs = require('fs');
(async () => { const b = await chromium.launch({ args: ['--allow-file-access-from-files'] }); const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  await p.goto('file:///tmp/claude-0/video/stage3.html'); const total = await p.evaluate(() => window.ready);
  const ev = await p.evaluate(() => window.EVENTS); fs.writeFileSync('/tmp/claude-0/video/v3/events.json', JSON.stringify({ total, ev })); console.log(total, ev.length); await b.close(); })();
