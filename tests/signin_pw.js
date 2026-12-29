// test_signin: what the email links' #hash does in a real browser (ak_signin.LINK_JS, EMAIL_JS). Prints "OK …" / "BAD …", then "DONE".
const { chromium } = require('playwright');
const B = 'http://localhost:5056';
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64').replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_');
const say = (ok, what) => console.log((ok ? 'OK ' : 'BAD ') + what);
(async () => {
  const br = await chromium.launch();
  const ctx = await br.newContext({ viewport: { width: 390, height: 844 } });
  await ctx.addCookies([{ name: 'aklq', value: '1', url: B }]);
  const p = await ctx.newPage();

  // 1. the confirm link: signed-up email filled in, tokens gone from the address bar
  const jwt = b64({ alg: 'HS256' }) + '.' + b64({ sub: 'u1', email: 'newbie@example.com' }) + '.sig';
  await p.goto(B + '/#access_token=' + jwt + '&expires_in=3600&refresh_token=r1&token_type=bearer&type=signup');
  await p.waitForURL(/\/login\?confirmed=1$/, { timeout: 8000 }).catch(() => {});
  say(/\/login\?confirmed=1$/.test(p.url()), 'confirm link opens the sign-in page with "confirmed" (' + p.url() + ')');
  say(!/access_token/.test(p.url()), 'the sign-in tokens are gone from the address bar');
  say((await p.inputValue('input[name=email]')) === 'newbie@example.com', 'the confirmed email is filled in');
  say(await p.isVisible('.si-ok'), 'the green "Your email is confirmed" line shows');

  // 2. an expired or used link on the front page
  await p.goto(B + '/#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired');
  await p.waitForURL(/link=expired/, { timeout: 8000 }).catch(() => {});
  say(/\/login\?link=expired$/.test(p.url()), 'expired link opens the sign-in page with what to do');
  say(await p.isVisible('.si-warn'), 'the expired-link box shows');

  // 3. an expired reset link stays on /reset (it has its own "Get a new link")
  await p.goto(B + '/reset#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired');
  await p.waitForTimeout(600);
  say(/\/reset/.test(p.url()) && await p.isVisible('#rs-bad'), 'expired reset link: /reset says "Get a new link"');

  // 4. a reset link still opens the new-password form
  await p.goto(B + '/#access_token=tok-reset&expires_in=3600&type=recovery');
  await p.waitForURL(/\/reset/, { timeout: 8000 }).catch(() => {});
  await p.waitForTimeout(400);
  say(/\/reset/.test(p.url()) && await p.isVisible('#rs-form'), 'reset link still opens "Choose a new password"');

  // 5. a normal #hash does nothing
  await p.goto(B + '/login#top');
  await p.waitForTimeout(500);
  say(/\/login#top$/.test(p.url()), 'an ordinary #link is left alone');

  // 6. the email typed on sign-in is filled in on Forgot password
  const p2 = await (await br.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await p2.goto(B + '/login');
  await p2.fill('input[name=email]', 'riya@example.com');
  await p2.fill('input[name=password]', 'wrong1');
  await p2.click('form button.btn');
  await p2.waitForLoadState();
  await p2.goto(B + '/forgot');
  say((await p2.inputValue('input[name=email]')) === 'riya@example.com', 'Forgot password: the email typed on sign-in is filled in');
  await p2.click('form button.btn');
  await p2.waitForLoadState();
  await p2.waitForTimeout(4000);
  say(await p2.isVisible('#reset-sent') && (await p2.textContent('#reset-sent')).includes('riya@example.com'), 'the "Check your email" page is still there after 4 seconds');
  await p2.screenshot({ path: process.env.SHOT_DIR ? process.env.SHOT_DIR + '/a-forgot-sent.png' : '/dev/null', fullPage: true }).catch(() => {});

  await br.close();
  console.log('DONE');
})();
