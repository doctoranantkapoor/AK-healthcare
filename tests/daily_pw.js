// Daily trackers (improvement run 2026-12-28) in Chromium: "Delete this …?" is asked in the page (no browser pop-up),
// No keeps the row, Escape keeps it, Yes deletes it; the question and buttons are Hindi in Hindi; the check-in's week
// card shows. Prints one JSON line. Usage: node daily_pw.js [shot-folder]
const { chromium } = require('playwright');
const B = 'http://localhost:5056', SHOT = process.argv[2] || '';
(async () => {
  const b = await chromium.launch(); const out = { native: [] };
  async function ctx(hi) {
    const c = await b.newContext({ viewport: { width: 390, height: 844 }, timezoneId: 'Asia/Kolkata' });
    const ck = [{ name: 'who', value: 'tok-p1', url: B }, { name: 'at', value: 'x', url: B }, { name: 'aklq', value: '1', url: B }];
    if (hi) ck.push({ name: 'akl', value: 'hi', url: B });
    await c.addCookies(ck); return c;
  }
  const dlg = (pg) => pg.evaluate(() => { const d = document.getElementById('askd'); return d ? { open: d.open, q: d.querySelector('#askt').textContent,
    note: d.querySelector('.asknote').hidden ? '' : d.querySelector('.asknote').textContent, yes: d.querySelector('.askyes').textContent,
    no: d.querySelector('.askno').textContent, focus: document.activeElement && document.activeElement.className } : null; });
  let c = await ctx(false), pg = await c.newPage();
  pg.on('dialog', d => { out.native.push(d.message()); d.dismiss(); });
  // food log: the ✕ used to delete at once
  await pg.goto(B + '/food', { waitUntil: 'networkidle' });
  await pg.fill('input[name=what]', '2 roti, dal'); await pg.click('form[action="/food/add"] button'); await pg.waitForLoadState('networkidle');
  const rows = () => pg.$$eval('form[action^="/food/"][action$="/delete"]', f => f.length);
  out.food0 = await rows();
  const x = 'form[action^="/food/"][action$="/delete"] button';
  await pg.locator(x).first().scrollIntoViewIfNeeded(); await pg.click(x);
  out.foodDlg = await dlg(pg);
  if (SHOT) await pg.screenshot({ path: SHOT + '/ask-en.png' });
  await pg.click('#askd .askno'); await pg.waitForTimeout(300);
  out.foodNo = { rows: await rows(), open: (await dlg(pg)).open, url: pg.url() };
  await pg.click(x); await pg.keyboard.press('Escape'); await pg.waitForTimeout(300);
  out.foodEsc = { rows: await rows(), open: (await dlg(pg)).open };
  await pg.click(x); await Promise.all([pg.waitForNavigation(), pg.click('#askd .askyes')]); await pg.waitForLoadState('networkidle');
  out.foodYes = { rows: await rows(), toast: await pg.evaluate(() => (document.querySelector('.toast') || {}).textContent || '') };
  // periods: the old browser pop-up is gone
  await pg.goto(B + '/cycle', { waitUntil: 'networkidle' });
  await pg.click('form[action="/cycle/start"] button'); await pg.waitForLoadState('networkidle');
  const cx = 'form[action^="/cycle/"][action$="/delete"] button';
  out.cycle0 = await pg.$$eval('form[action^="/cycle/"][action$="/delete"]', f => f.length);
  await pg.locator(cx).first().scrollIntoViewIfNeeded(); await pg.click(cx);
  out.cycleDlg = await dlg(pg);
  await Promise.all([pg.waitForNavigation(), pg.click('#askd .askyes')]); await pg.waitForLoadState('networkidle');
  out.cycle1 = await pg.$$eval('form[action^="/cycle/"][action$="/delete"]', f => f.length);
  // family: "Yes, remove" and no line
  await pg.goto(B + '/family', { waitUntil: 'networkidle' });
  const fx = 'form[action^="/family/"][action$="/delete"] button';
  if (await pg.$(fx)) { await pg.locator(fx).first().scrollIntoViewIfNeeded(); await pg.click(fx); out.famDlg = await dlg(pg); await pg.click('#askd .askno'); }
  // the check-in's last 7 days
  await pg.goto(B + '/pulse', { waitUntil: 'networkidle' });
  out.week = await pg.evaluate(() => { const w = document.getElementById('week'); return w ? { rows: w.querySelectorAll('.pw-row').length, low: !!w.querySelector('.pw-low'), text: w.innerText } : null; });
  if (SHOT) { await pg.locator('#week').scrollIntoViewIfNeeded(); await pg.screenshot({ path: SHOT + '/week-en.png', fullPage: true }); }
  await c.close();
  // Hindi
  c = await ctx(true); pg = await c.newPage();
  pg.on('dialog', d => { out.native.push(d.message()); d.dismiss(); });
  await pg.goto(B + '/vitals', { waitUntil: 'networkidle' }); await pg.waitForTimeout(500);
  const vx = 'form[action="/delete"] button';
  await pg.locator(vx).first().scrollIntoViewIfNeeded(); await pg.click(vx); await pg.waitForTimeout(200);
  out.hiDlg = await dlg(pg);
  if (SHOT) await pg.screenshot({ path: SHOT + '/ask-hi.png' });
  await pg.click('#askd .askno');
  await pg.goto(B + '/pulse', { waitUntil: 'networkidle' }); await pg.waitForTimeout(500);
  out.hiWeek = await pg.evaluate(() => (document.getElementById('week') || {}).innerText || '');
  if (SHOT) { await pg.locator('#week').scrollIntoViewIfNeeded(); await pg.screenshot({ path: SHOT + '/week-hi.png', fullPage: true }); }
  await c.close(); await b.close();
  console.log(JSON.stringify(out));
})();
