// Browser check of /shops (run by test_shops.py): location → map + list with open/closed and minutes → the way there.
const { chromium } = require('playwright');
const BASE = 'http://localhost:5056';
const ok = (n, c, x) => console.log((c ? 'PASS ' : 'FAIL ') + n + (c ? '' : ' :: ' + JSON.stringify(x).slice(0, 200)));
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, geolocation: { latitude: 28.4436, longitude: 80.5872 }, permissions: ['geolocation'] });
  await c.route(/google\.com\/maps/, r => r.fulfill({ status: 200, contentType: 'text/html', body: '<p>map</p>' }));  // no real Google in tests
  await c.addCookies([{ name: 'who', value: 'tok-p1', url: BASE }, { name: 'at', value: 'x', url: BASE }, { name: 'akcc', value: 'IN-UP', url: BASE }]);
  const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(BASE + '/shops?med=Metformin');
  await p.click('#useloc');
  await p.waitForSelector('.shop', { timeout: 10000 }).catch(() => {});
  const src = await p.$eval('#shopmap', f => f.src);
  ok('near me: the map shows medical stores around the patient', src.includes('ll=28.44360,80.58720') && src.includes('medical%20store'), src);
  const cards = await p.$$eval('.shop', a => a.map(x => x.innerText));
  ok('the list shows the shops', cards.length === 3, cards.length);
  ok('first shop: Open now, phone, minutes by car, bike, walk and run', /City Medical/.test(cards[0]) && /Open now/.test(cards[0]) && /🚗 6 min/.test(cards[0])
     && /🏍️ 5 min/.test(cards[0]) && /🚶 17 min/.test(cards[0]) && /🏃 9 min/.test(cards[0]) && /Call/.test(cards[0]), cards[0]);
  ok('a closed shop says Closed now', cards.some(t => /Care Chemist/.test(t) && /Closed now/.test(t)), cards);
  ok('today\'s hours are shown', cards.some(t => /Today: (9:00 AM – 9:00 PM|Closed)/.test(t)), cards[0]);
  await p.click('.shop button');
  const w = await p.$eval('#shopmap', f => f.src);
  ok('Show the way draws the car route in the app', w.includes('saddr=28.44360,80.58720') && w.includes('dirflg=d'), w);
  await p.click('#waymodes button[data-f="w"]');
  ok('Walk or run switches to the walking route', (await p.$eval('#shopmap', f => f.src)).includes('dirflg=w'));
  const go = await p.$eval('#waygo', a => a.href);
  ok('Start in Google Maps opens navigation on foot', go.includes('travelmode=walking') && go.includes('destination_place_id=pA'), go);
  ok('the medicine tip is shown', (await p.$eval('#shopstat', e => e.textContent)).includes('Metformin'));
  await p.fill('#area', 'Lakhimpur'); await p.click('#areaform button');
  await p.waitForTimeout(800);
  ok('typed town: map and list for that town', (await p.$eval('#shopmap', f => f.src)).includes('medical%20store%20near%20Lakhimpur') && (await p.$$('.shop')).length > 0);
  ok('no page errors', errs.length === 0, errs);
  await b.close();
})();
