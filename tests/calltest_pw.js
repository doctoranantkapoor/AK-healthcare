// test_calltest.py: the camera, microphone, sound and internet test (/call-test) in Chromium with a fake camera and
// microphone. MODE=good (default): everything works. MODE=deny: the camera is refused. MODE=offline: no internet.
// MODE=rtc: this network blocks video connections. MODE=hi: the page in Hindi after the test. SHOT=<png> saves a picture.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const MODE = process.env.MODE || 'good';
const say = (n, c) => console.log(n + ' ' + (c ? 'ok' : 'FAIL'));
// a stand-in for the network's video connection check: "srflx" = a video connection can be made, none = blocked
const fakeRtc = (typ) => `window.RTCPeerConnection=function(){var s=this;this.createDataChannel=function(){};
this.createOffer=function(){return Promise.resolve({type:'offer',sdp:''})};this.close=function(){};
this.setLocalDescription=function(){setTimeout(function(){${typ ? `s.onicecandidate({candidate:{candidate:'candidate:1 1 udp 1 203.0.113.5 5000 typ ${typ}'}});` : ''}s.onicecandidate({candidate:null});},60);return Promise.resolve()}};`;
const chip = (pg, k) => pg.textContent('#ct-' + k).then(t => t.trim());
const cls = (pg, k) => pg.getAttribute('#ct-' + k, 'class');
const tap = async (pg, sel) => { const l = pg.locator(sel); await l.evaluate(e => e.scrollIntoView({ block: 'center' })); await l.click(); };
(async () => {
  const b = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'] });
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: process.env.SHOT ? 2 : 1, timezoneId: 'Asia/Kolkata' });
  const ck = [{ name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'aklq', value: '1', url: BASE }];
  if (MODE === 'hi') ck.push({ name: 'akl', value: 'hi', url: BASE });
  await c.addCookies(ck);
  await c.addInitScript(fakeRtc(MODE === 'rtc' ? '' : 'srflx'));
  if (MODE === 'deny') await c.addInitScript(`navigator.mediaDevices.getUserMedia=function(){var e=new Error('no');e.name='NotAllowedError';return Promise.reject(e)};`);
  const pg = await c.newPage();
  const errs = []; pg.on('pageerror', e => errs.push(String(e)));
  await pg.goto(BASE + '/call-test', { waitUntil: 'networkidle' });
  if (MODE === 'offline') await c.setOffline(true);
  if (MODE !== 'hi') {
    say('4 checks waiting at first', (await chip(pg, 'cam')) === 'Not tested yet' && (await chip(pg, 'net')) === 'Not tested yet');
    say('no summary before the test', !(await pg.isVisible('#ctok')) && !(await pg.isVisible('#ctbad')));
  }
  await tap(pg, '#tgo');
  if (MODE === 'good' || MODE === 'hi' || MODE === 'rtc') {
    await pg.waitForFunction(() => /good|warn|bad/.test(document.getElementById('ct-cam').className), null, { timeout: 8000 }).catch(() => {});
    await pg.waitForFunction(() => /good|warn|bad/.test(document.getElementById('ct-mic').className), null, { timeout: 14000 }).catch(() => {});
    await pg.waitForFunction(() => /good|warn|bad/.test(document.getElementById('ct-net').className), null, { timeout: 20000 }).catch(() => {});
  }
  if (MODE === 'good') {
    say('camera works (fake camera)', (await chip(pg, 'cam')) === 'Camera works' && /good/.test(await cls(pg, 'cam')));
    say('the camera picture shows', await pg.evaluate(() => document.getElementById('tv').videoWidth > 0));
    say('microphone works (fake microphone beeps)', (await chip(pg, 'mic')) === 'Microphone works');
    say('internet is good (download, upload and a video connection)', (await chip(pg, 'net')) === 'Internet is good', await chip(pg, 'net'));
    say('Stop the camera button shows', await pg.isVisible('#tstop'));
    say('still no summary: sound not checked yet', !(await pg.isVisible('#ctok')) && !(await pg.isVisible('#ctbad')));
    await tap(pg, '#ctplay');
    say('sound: asks "Did you hear the sound?"', await pg.isVisible('#ctask') && (await chip(pg, 'snd')) === 'Playing…');
    say('the button now says Play it again', (await pg.textContent('#ctplay')).trim() === '▶ Play it again');
    await tap(pg, '#ctno');
    say('"No, I heard nothing": No sound + steps to fix', (await chip(pg, 'snd')) === 'No sound' && await pg.isVisible('#fx-snd .ctf[data-f="nosound"]'));
    say('one problem → "Some things need fixing" + Feedback', await pg.isVisible('#ctbad') && await pg.isVisible('#ctmore a[href="/feedback?kind=problem"]') && !(await pg.isVisible('#ctok')));
    await tap(pg, '#ctplay');
    await tap(pg, '#ctyes');
    say('"Yes, I heard it": Sound works, the steps go away', (await chip(pg, 'snd')) === 'Sound works' && !(await pg.isVisible('#fx-snd')));
    say('all 4 good → "Everything works. You are ready"', await pg.isVisible('#ctok') && !(await pg.isVisible('#ctbad')) && !(await pg.isVisible('#ctmore')));
    say('the last result is kept on this phone only', await pg.evaluate(() => JSON.parse(localStorage.getItem('akct') || '{}').ok === true));
    if (process.env.SHOT) { await pg.evaluate(() => scrollTo(0, 0)); await pg.screenshot({ path: process.env.SHOT, fullPage: true }); }
    await tap(pg, '#tstop');
    say('Stop the camera: camera off, Start the test back', await pg.evaluate(() => !document.getElementById('tv').srcObject) && await pg.isVisible('#tgo'));
  }
  if (MODE === 'deny') {
    await pg.waitForTimeout(500);
    say('camera refused: "Camera blocked"', (await chip(pg, 'cam')) === 'Camera blocked' && /bad/.test(await cls(pg, 'cam')));
    say('microphone refused too', (await chip(pg, 'mic')) === 'Microphone blocked');
    say('the steps say tap the lock sign and Allow', /lock sign next to the web address/.test(await pg.textContent('#fx-cam')) && await pg.isVisible('#fx-cam'));
    say('Start the test can be tapped again', await pg.isEnabled('#tgo') && await pg.isVisible('#tgo'));
  }
  if (MODE === 'offline') {
    await pg.waitForFunction(() => /bad|warn/.test(document.getElementById('ct-net').className), null, { timeout: 20000 }).catch(() => {});
    say('no internet: "No internet" + turn on Wi-Fi or mobile data', (await chip(pg, 'net')) === 'No internet' && /Wi-Fi or mobile data/.test(await pg.textContent('#fx-net')));
  }
  if (MODE === 'rtc') {
    say('network blocks video: "Video may be blocked" + try mobile data', (await chip(pg, 'net')) === 'Video may be blocked' && /Try mobile data instead/.test(await pg.textContent('#fx-net')));
  }
  if (MODE === 'hi') {
    await tap(pg, '#ctplay'); await tap(pg, '#ctyes');
    await pg.waitForTimeout(600);
    const left = await pg.evaluate(() => {
      const out = []; const w = document.createTreeWalker(document.querySelector('main') || document.body, NodeFilter.SHOW_TEXT);
      while (w.nextNode()) { const n = w.currentNode, p = n.parentElement, t = n.nodeValue.replace(/\s+/g, ' ').trim();
        if (!t || !p || p.closest('script,style,[hidden]') || !p.offsetParent) continue;
        if (/[A-Za-z]{3,}/.test(t) && !/[\u0900-\u097F]/.test(t)) out.push(t); }
      return out; });
    console.log('HI ' + JSON.stringify(left));
    say('Hindi: the results are in Hindi', (await chip(pg, 'cam')) === 'कैमरा ठीक है' && (await chip(pg, 'snd')) === 'आवाज़ ठीक है');
    if (process.env.SHOT) { await pg.evaluate(() => scrollTo(0, 0)); await pg.screenshot({ path: process.env.SHOT, fullPage: true }); }
  }
  say('no script errors', errs.length === 0);
  if (errs.length) console.log('# ' + errs.join(' | '));
  await b.close();
})();
