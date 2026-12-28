// Full crawl: every role x phone/desktop; follows internal links; records problems.
const { chromium } = require('playwright');
const SP = process.argv[2], BASE = 'http://localhost:5056';
const ROLES = { anon: null, patient: 'tok-p1', anil: 'tok-o1', sid: 'tok-o2', staff: 'tok-s1', owner: 'tok-o4' };
const SEEDS = ['/', '/login', '/login?up=1', '/forgot', '/reset', '/about', '/pricing', '/contact', '/privacy', '/terms', '/refunds', '/delivery', '/help',
  '/account', '/doctor', '/health', '/health/daily', '/health/body', '/health/unwell', '/health/tests', '/health/records', '/vitals', '/sugar', '/meds', '/visits', '/care', '/telehealth', '/reports', '/reports/all', '/check', '/helper', '/insights', '/journey', '/plans',
  '/pulse', '/shops', '/feedback', '/bodymap', '/chat', '/chat/d/anil', '/chat/d/sid', '/checks', '/teeth', '/dose', '/manage', '/recordings', '/booking/1', '/booking/2',
  '/booking/3', '/booking/4', '/manifest.webmanifest', '/sw.js', '/icon-192.png', '/i18n/hi.json', '/refund-policy', '/contact-us', '/export', '/water', '/cycle', '/vaccines', '/risk', '/report', '/report?days=90', '/buddies', '/booking/6', '/abha', '/insurance', '/insurance/claim', '/articles', '/articles/new', '/mind', '/mind?t=gad7', '/food', '/rx-pairs', '/sleep', '/move', '/breathe', '/refs', '/security', '/membership/settings', '/doctors', '/payments', '/family', '/aftercare', '/aftercare/extraction', '/aftercare/wound', '/abroad', '/clinic', '/clinic/settings', '/scans', '/scans?kind=ultrasound', '/language', '/my-place', '/login?mode=up', '/risk?age=50&sex=male&waist=101&act=30&fam=20'];
const SKIP = /^\/(logout|lang\/|call\/|j\/|api\/|journey\/\d|plan\/|recordings\/\d)/;
const IGN = /navigator\.vibrate|favicon|Failed to load resource: net::ERR_|cashfree|leaflet|tile\.openstreetmap|ERR_NAME_NOT_RESOLVED|ERR_TUNNEL|ERR_PROXY/i;
(async () => {
  const b = await chromium.launch();
  const out = []; let pages = 0;
  for (const [role, tok] of Object.entries(ROLES)) {
    for (const vp of [{ n: 'phone', w: 390, h: 844 }, { n: 'desktop', w: 1280, h: 900 }]) {
      const c = await b.newContext({ viewport: { width: vp.w, height: vp.h }, acceptDownloads: true });
      if (tok) await c.addCookies([{ name: 'who', value: tok, url: BASE }, { name: 'at', value: 'x', url: BASE }]);
      const p = await c.newPage(); let cur = '';
      const errs = [];
      p.on('pageerror', e => errs.push(['JS error', cur, e.message]));
      p.on('console', m => { if (m.type() === 'error' && !IGN.test(m.text())) errs.push(['console', cur, m.text().slice(0, 160)]); });
      p.on('response', r => { const u = r.url(); if (u.startsWith(BASE) && r.status() >= 400 && !/\/fake\//.test(u)) errs.push(['HTTP ' + r.status(), cur, u.replace(BASE, '')]); });
      const seen = new Set(), queue = [...SEEDS];
      while (queue.length) {
        const path = queue.shift(); if (seen.has(path)) continue; seen.add(path); cur = path;
        let resp;
        if (/\.json$/.test(path.split('?')[0])) {  // the 340 KB Hindi word list: phones fetch it, nobody looks at it, so it is fetched, not drawn
          try { const r = await p.request.get(BASE + path, { timeout: 15000 }); if (r.status() >= 400) errs.push(['HTTP ' + r.status(), path, path]); pages++; }
          catch (e) { errs.push(['load failed', path, e.message.slice(0, 120)]); }
          continue;
        }
        const go = () => p.goto(BASE + path, { waitUntil: 'load', timeout: 15000 });
        // the last page may reload itself just then (My reports after typing old papers onto the new pad): try again
        const again = async (n) => { try { return await go(); } catch (e) { if (n > 0 && /interrupted by another navigation/.test(e.message)) { await p.waitForTimeout(700); return again(n - 1); } throw e; } };
        try { resp = await again(3); }
        catch (e) { if (!/Download is starting/.test(e.message)) errs.push(['load failed', path, e.message.slice(0, 120)]); continue; }
        pages++;
        await p.waitForTimeout(150);
        const ct = (resp && resp.headers()['content-type']) || '';
        if (!ct.includes('text/html')) continue;
        const read = () => p.evaluate(() => {
          const t = document.body ? document.body.innerText : '';
          return {
            fail: /That did not work|Internal Server Error|Traceback|Method Not Allowed|Not Found/.test(t) ? t.slice(0, 160).replace(/\s+/g, ' ') : '',
            over: document.documentElement.scrollWidth - window.innerWidth,
            wide: [...document.querySelectorAll('main *')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 2 && getComputedStyle(e).position !== 'fixed'; }).slice(0, 3).map(e => e.tagName + '.' + (e.className || '').toString().slice(0, 30)),
            imgs: [...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.src).map(i => i.src.slice(-60)),
            links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
            title: document.title,
          };
        });
        // a page that is still changing can lose its context once: try again, then count it as a problem (no crash)
        let info;
        try { info = await read(); }
        catch (e) {
          await p.waitForTimeout(400);
          try { info = await read(); } catch (e2) { errs.push(['could not read page', path, e2.message.slice(0, 120)]); continue; }
        }
        if (info.fail) errs.push(['error page', path, info.fail]);
        if (info.over > 2) errs.push(['page wider than screen by ' + info.over + 'px', path, info.wide.join(' ')]);
        info.imgs.forEach(s => errs.push(['broken image', path, s]));
        if (!info.title) errs.push(['no <title>', path, '']);
        for (const h of info.links) {
          if (!h || !h.startsWith('/') || h.startsWith('//')) continue;
          const clean = h.split('#')[0]; if (!clean || SKIP.test(clean)) continue;
          if (!seen.has(clean) && queue.length < 400) queue.push(clean);
        }
      }
      for (const e of errs) out.push([role, vp.n, ...e]);
      await c.close();
    }
  }
  await b.close();
  const uniq = [...new Set(out.map(x => x.join(' | ')))];
  console.log('pages visited:', pages, '| problems:', uniq.length);
  uniq.forEach(x => console.log(' -', x));
})();
