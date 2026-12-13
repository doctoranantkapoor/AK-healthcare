// Renders stage3.html frame by frame with W parallel pages, each piping JPEG frames into its own ffmpeg segment.
const { chromium } = require('playwright'); const { spawn } = require('child_process');
const FPS = 60, W = 4;
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const probe = await b.newPage({ viewport: { width: 1920, height: 1080 } }); await probe.goto('file:///tmp/claude-0/video/hi/stage_tv.html');
  const total = await probe.evaluate(() => window.ready); await probe.close();
  const N = Math.round(total * FPS), per = Math.ceil(N / W); console.log('frames', N);
  const t0 = Date.now();
  await Promise.all([...Array(W).keys()].map(async w => {
    const a = w * per, z = Math.min(N, a + per);
    const p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
    await p.goto('file:///tmp/claude-0/video/hi/stage_tv.html'); await p.evaluate(() => window.ready);
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '15', '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-r', String(FPS), `/tmp/claude-0/video/hi/tvseg${w}.mp4`], { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise(r => ff.on('close', r));
    for (let f = a; f < z; f++) {
      await p.evaluate(t => seek(t), f / FPS);
      const buf = await p.screenshot({ type: 'jpeg', quality: 95 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      if (w === 0 && f % 100 === 0) console.log('frame', f, 'of', z, Math.round((Date.now() - t0) / 1000) + 's');
    }
    ff.stdin.end(); await done; console.log('segment', w, 'done');
  }));
  await b.close();
})();
