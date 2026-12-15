// Browser part of test_photo.py: from a booking's pre-visit card, add a photo of the problem and come back.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const say = (n, c) => console.log(n + ' ' + (c ? 'ok' : 'FAIL'));
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, locale: 'en-IN', timezoneId: 'Asia/Kolkata' });
  await c.addCookies([{ name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'aklq', value: '1', url: BASE }]);
  const pg = await c.newPage();
  await pg.goto(BASE + '/booking/4', { waitUntil: 'networkidle' });
  const a = pg.locator('a[href^="/reports?photo=1"]');
  await a.evaluate(e => e.scrollIntoView({ block: 'center' }));
  await Promise.all([pg.waitForURL(/\/reports\?photo=1/), a.click()]);
  say('button_opens_photo_page', (await pg.locator('#rstart h3').textContent()).includes('Add a photo of the problem'));
  await pg.setInputFiles('#rpick', process.env.PHOTO);
  await pg.locator('#rform').waitFor({ state: 'visible' });
  say('form_shows_after_photo', await pg.locator('#rcv').isVisible());
  say('title_filled', (await pg.inputValue('input[name=title]')) === 'Photo of the problem');
  say('type_other_box_visible', await pg.locator('#kind_other').isVisible() && (await pg.inputValue('#kind_other')) === 'Photo of the problem');
  const save = pg.locator('#rsave');
  await save.evaluate(e => e.scrollIntoView({ block: 'center' }));
  await Promise.all([pg.waitForURL(u => u.pathname === '/booking/4'), save.click()]);
  say('back_on_booking', /\/booking\/4#intake$/.test(pg.url()) || console.log(pg.url()));
  await pg.waitForTimeout(300);
  say('saved_message', (await pg.content()).includes("Saved. The clinic’s doctors can see it") || (await pg.content()).includes("Saved. The clinic's doctors can see it") || (await pg.content()).includes('Saved. The clinic&#39;s doctors can see it'));
  await b.close();
})();
