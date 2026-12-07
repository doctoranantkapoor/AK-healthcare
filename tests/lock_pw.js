const { chromium } = require('playwright');
const B = 'http://localhost:5056';
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  await ctx.addCookies([{ name: 'who', value: 'tok-o1', url: B }, { name: 'at', value: 'x', url: B }]);
  const p = await ctx.newPage();
  const errs = [], outside = [];
  p.on('pageerror', e => errs.push(String(e)));
  p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  p.on('request', r => { if (!r.url().startsWith(B) && !r.url().startsWith('data:')) outside.push(r.url()); });
  const cdp = await ctx.newCDPSession(p);
  await cdp.send('WebAuthn.enable');
  await cdp.send('WebAuthn.addVirtualAuthenticator', { options: { protocol: 'ctap2', transport: 'internal', hasResidentKey: true,
    hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true } });
  await p.goto(B + '/security');
  await p.screenshot({ path: 'lock_1_off.png', fullPage: true });
  await p.fill('#sklab', 'Dr Anil phone');
  await p.click('#skgo');
  await p.waitForFunction(() => document.body.innerText.includes('Phones that can unlock'), null, { timeout: 15000 });
  const t1 = await p.innerText('main');
  console.log('on:', t1.includes('Dr Anil phone'), t1.includes('Unlocked on this phone until'), t1.includes('Fingerprint lock is on for this phone'));
  await p.screenshot({ path: 'lock_2_on.png', fullPage: true });
  // a new sign-in of the same account (another session): locked until the phone unlocks it
  await ctx.addCookies([{ name: 'who', value: 'tok-o1b', url: B }]);
  await ctx.clearCookies({ name: 'lk' });
  await p.goto(B + '/manage');
  console.log('locked url:', p.url().replace(B, ''));
  await p.screenshot({ path: 'lock_3_locked.png', fullPage: true });
  await p.click('#lkgo');
  await p.waitForURL(B + '/manage', { timeout: 15000 });
  console.log('after unlock url:', p.url().replace(B, ''));
  await p.goto(B + '/');
  console.log('home ok:', (await p.innerText('main')).toLowerCase().includes('bookings list'));
  // Hindi
  await p.goto(B + '/lang/hi?next=/security');
  await p.waitForTimeout(800);
  await p.screenshot({ path: 'lock_4_hi.png', fullPage: true });
  await ctx.addCookies([{ name: 'who', value: 'tok-o1', url: B }]);
  await ctx.clearCookies({ name: 'lk' });
  await p.goto(B + '/lang/en?next=/');
  console.log('errors', errs, 'outside', outside);
  await b.close();
})();
