// test_vcfix.py (f): the call screen /call/1 shows the patient's own camera before "Call Dr. …" (owner 2026-12-21, ASK f;
// like NHS Near Me's waiting area). Chromium with a fake camera and microphone. MODE=good (default), MODE=deny (camera
// refused: the old screen with the green button), MODE=hi (Hindi). SHOT=<png> saves a picture of the preview.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const MODE = process.env.MODE || 'good';
const say = (n, c, x) => console.log(n + ' ' + (c ? 'ok' : 'FAIL ' + (x === undefined ? '' : JSON.stringify(x))));
(async () => {
  const b = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'] });
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: process.env.SHOT ? 2 : 1, timezoneId: 'Asia/Kolkata' });
  const ck = [{ name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'aklq', value: '1', url: BASE }];
  if (MODE === 'hi') ck.push({ name: 'akl', value: 'hi', url: BASE });
  await c.addCookies(ck);
  // count how often the page asks for the camera (the preview and the call must share one camera)
  await c.addInitScript(MODE === 'deny'
    ? `window.__gum=0;navigator.mediaDevices.getUserMedia=function(){window.__gum++;var e=new Error('no');e.name='NotAllowedError';return Promise.reject(e)};`
    : `window.__gum=0;(function(){var o=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=function(x){window.__gum++;return o(x)};})();`);
  const pg = await c.newPage();
  const errs = []; pg.on('pageerror', e => errs.push(String(e)));
  await pg.goto(BASE + '/call/1', { waitUntil: 'networkidle' });
  const msg = () => pg.textContent('#msg').then(t => t.replace(/\s+/g, ' ').trim());
  if (MODE === 'deny') {
    await pg.waitForTimeout(1200);
    say('camera refused: no preview', !(await pg.evaluate(() => document.getElementById('cs').classList.contains('pre'))));
    say('camera refused: the green call button is still there', await pg.isVisible('#go'));
    say('camera refused: the screen still says what to do', /Tap the green button when you are ready/.test(await msg()), await msg());
    await pg.click('#go');
    await pg.waitForTimeout(800);
    say('tap the green button: asks to allow the camera', /Please allow the camera and microphone/.test(await msg()), await msg());
  } else {
    await pg.waitForFunction(() => document.getElementById('cs').classList.contains('pre'), null, { timeout: 8000 }).catch(() => {});
    const st = await pg.evaluate(() => {
      const mv = document.getElementById('mv'), s = mv.srcObject;
      return { pre: document.getElementById('cs').classList.contains('pre'), v: s ? s.getVideoTracks().length : -1, a: s ? s.getAudioTracks().length : -1,
               muted: mv.muted, mirror: mv.classList.contains('mirror'), tiles: getComputedStyle(document.getElementById('tiles')).display,
               bar: document.getElementById('bar').classList.contains('on'), gum: window.__gum, w: mv.videoWidth };
    });
    say('own camera shows full screen before calling', st.pre && st.v === 1, st);
    say('the picture plays (fake camera)', st.w > 0, st);
    say('no sound comes back: video only and muted', st.a === 0 && st.muted, st);
    say('mirrored like a mirror', st.mirror, st);
    say('the small self-view tile is hidden while the big one shows', st.tiles === 'none', st);
    say('mute and camera buttons are there before calling', st.bar, st);
    say('camera asked for once', st.gum === 1, st);
    const m = await msg();
    if (MODE === 'hi') {
      say('Hindi: "यह आप हैं। डॉक्टर आपको ऐसे देखेंगे।"', m.includes('यह आप हैं। डॉक्टर आपको ऐसे देखेंगे।'), m);
      say('Hindi: light tip', m.includes('रोशनी में बैठें'), m);
      say('Hindi: call button "📞 डॉ. अनिल कपूर को कॉल करें"', m.includes('📞 डॉ. अनिल कपूर को कॉल करें'), m);
      const eng = await pg.evaluate(() => {
        const out = [], w = document.createTreeWalker(document.getElementById('cs'), NodeFilter.SHOW_TEXT);
        while (w.nextNode()) { const s = w.currentNode.textContent.trim(), pe = w.currentNode.parentElement;
          if (s && pe && !pe.closest('script,style,[hidden]') && pe.offsetParent !== null && /[A-Za-z]{3,}/.test(s.replace(/AK Healthcare|Dr\. Anil Kapoor/g, ''))) out.push(s); }
        return out;
      });
      say('Hindi: no English left on the call screen', eng.length === 0, eng);
    } else {
      say('says "This is you. The doctor will see you like this."', m.includes('This is you. The doctor will see you like this.'), m);
      say('light tip', m.includes('Sit in good light and keep your face in the picture.'), m);
      say('green button "📞 Call Dr. Anil Kapoor"', (await pg.textContent('#go')).trim() === '📞 Call Dr. Anil Kapoor');
    }
    if (process.env.SHOT) await pg.screenshot({ path: process.env.SHOT });
    // mute before calling: works on the same microphone the call will use
    await pg.click('#mic');
    say('mute works before calling', await pg.evaluate(() => document.getElementById('mic').classList.contains('off')));
    await pg.click('#mic');
    await pg.click('#go');
    await pg.waitForFunction(() => /Ringing|को कॉल जा रही है/.test(document.getElementById('msg').textContent), null, { timeout: 8000 }).catch(() => {});
    const r = await pg.evaluate(() => {
      const mv = document.getElementById('mv'), lv = document.getElementById('lv');
      return { pre: document.getElementById('cs').classList.contains('pre'), mv: !!mv.srcObject, muted: mv.muted, mirror: mv.classList.contains('mirror'),
               lv: lv.srcObject ? lv.srcObject.getTracks().length : 0, gum: window.__gum, msg: document.getElementById('msg').textContent };
    });
    say('tap Call: the call rings', /Ringing Dr\. Anil Kapoor|डॉ. अनिल कपूर को कॉल जा रही है/.test(r.msg), r);
    say('tap Call: the big picture is cleared for the doctor', !r.pre && !r.mv && !r.muted && !r.mirror, r);
    say('tap Call: own picture moves to the small tile (camera and microphone)', r.lv === 2, r);
    say('tap Call: the same camera, not asked again', r.gum === 1, r);
    await pg.goto(BASE + '/booking/1');  // leaving ends the ringing call (pagehide beacon)
  }
  say('no script errors', errs.length === 0, errs);
  await b.close();
})();
