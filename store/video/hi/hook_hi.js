// Opening before the logo (owner 2026-12-14: "our video should attract people ..."; 14 Dec night: no queue line, his own lines instead).
// The film opens on the owner's gold line with the logo (a full first frame for WhatsApp previews), then his own lines:
// book in the app (the time picker, a tap), medicine reminder (the alarm with the patient's name), app or call this number
// (the call screen with 94152 32231, a tap, "saves your time"), then the clinic's facilities (X-ray, ultrasound, teeth, doctor).
// Then a flash into the logo of the guide. Loaded after the main stage script: it shifts the main film by HK seconds and
// draws the opening on top. Works for both stages (phone 1080x1920 and TV 1920x1080). Times come from hook_narr.js (build_hi.py).
(function () {
  const TV = innerWidth > innerHeight, W = innerWidth, H = innerHeight;
  const N = window.HKN, HK = N.HK, G = N.G, P = N.P, F = N.F;   // G = the gold line, P = when each phone comes, F = the facilities
  const $ = id => document.getElementById(id);
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const io = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  const eo = x => 1 - Math.pow(1 - x, 3);
  const back = x => { const c1 = 1.6, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
  const pr = (t, a, d) => clamp((t - a) / d);
  const pulse = (t, a, d) => Math.sin(Math.PI * pr(t, a, d));
  const css = `
#hk{position:absolute;inset:0;z-index:50;overflow:hidden;font-family:Dev,Txt,sans-serif}
#hkB{position:absolute;inset:0;background:radial-gradient(1300px 1000px at 50% 42%,#A42652 0%,#8E1C42 38%,#74173A 75%,#5C1029 100%);color:#fff}
#hkB .ring{position:absolute;border-radius:50%;border:2px solid rgba(255,255,255,.13)}
#hkT{position:absolute;left:0;right:0;text-align:center;font-family:Dev;font-weight:700;white-space:nowrap;line-height:1.25;color:#FFD27A;will-change:transform;text-shadow:0 6px 24px rgba(40,0,15,.35)}
#hkIcon{position:absolute;border-radius:26%;box-shadow:0 0 0 10px rgba(255,255,255,.18),0 40px 80px rgba(50,5,22,.45);will-change:transform}
.hph{position:absolute;border-radius:12%/5.6%;background:linear-gradient(145deg,#3a2224,#120a0b 55%,#2a1719);box-shadow:0 40px 90px rgba(30,2,12,.55),inset 0 0 0 2px rgba(255,255,255,.1);will-change:transform}
.hscr{position:absolute;overflow:hidden;background:#0b0b0d}
.hscr>img{position:absolute;left:0;top:0;width:100%;height:100%;object-fit:cover;object-position:top}
.hcap{position:absolute;display:flex;align-items:center;justify-content:center;gap:.45em;font-family:Dev;font-weight:700;white-space:nowrap;will-change:transform}
.hcap b{display:inline-flex;align-items:center;justify-content:center;width:1.5em;height:1.5em;border-radius:50%;background:#fff;flex:none}
.hcap b svg{width:.95em;height:.95em}
.hcap em{font-style:normal;color:#FFD27A}
.htap{position:absolute;border-radius:50%;border:solid #FFD27A;pointer-events:none;opacity:0}
.hsel{position:absolute;display:flex;align-items:center;justify-content:center;background:#8E1C42;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif;font-weight:600;opacity:0}
#hkTease{position:absolute;left:0;right:0;text-align:center;font-family:Dev;font-weight:700;white-space:nowrap;will-change:transform}
#hkTease em{font-style:normal;color:#FFD27A}
#hkFac{position:absolute;inset:0;pointer-events:none}
.fh{position:absolute;left:0;right:0;text-align:center;font-family:Dev;font-weight:700;white-space:nowrap;will-change:transform}
.fh em{font-style:normal;color:#FFD27A}
.ft{position:absolute;background:#fff;border-radius:40px;display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 30px 60px rgba(40,2,16,.35);will-change:transform}
.ft .fi{border-radius:50%;background:#FBEEF2;display:flex;align-items:center;justify-content:center}
.ft .fi svg{width:58%;height:58%}
.ft .fl{font-family:Dev;font-weight:700;color:#2B1B21;margin-top:.5em;white-space:nowrap}
.ft .fs{font-family:Dev;font-weight:600;color:#6C5960;white-space:nowrap}
#hkPin{position:absolute;left:0;right:0;display:flex;justify-content:center}
#hkPin span{display:inline-flex;align-items:center;gap:.4em;background:rgba(255,255,255,.16);border:2px solid rgba(255,255,255,.35);border-radius:999px;font-family:Dev;font-weight:700}
#hkF{position:absolute;inset:0;z-index:60;background:#fff;opacity:0;pointer-events:none}`;
  document.head.insertAdjacentHTML('beforeend', `<style>${css}</style>`);

  // ---- sizes for the two shapes
  const L = TV ? {
    title: [38, 50], hero: [680, 1.55, 170], phone: { w: 310, top: 185 }, xs: [440, 960, 1480], cap: [897, 36], capw: 520, tease: [975, 50],
    fh1: [212, 44], fh2: [262, 70], tile: { w: 380, h: 400, gap: 40, y: 395, cols: 4, icon: 150, lab: 50, sub: 30 }, pin: [850, 40]
  } : {
    title: [100, 56], hero: [1000, 1.22, 240], phone: { w: 540, top: 290 }, xs: [190, 540, 890], cap: [1560, 66], capw: 1000, tease: [1720, 60],
    fh1: [385, 60], fh2: [460, 104], tile: { w: 450, h: 430, gap: 44, y: 680, cols: 2, icon: 180, lab: 62, sub: 38 }, pin: [1660, 48]
  };
  const PW = L.phone.w, PH = Math.round(PW * 2.2), BZ = Math.round(PW * 0.028), SW = PW - 2 * BZ, SH = PH - 2 * BZ;
  const ks = Math.max(SW / 1170, SH / 2532), ox = (1170 * ks - SW) / 2;   // a 1170x2532 screen fills the phone (cover, top)
  const at = (x, y) => [x * ks - ox, y * ks];                              // screen pixel -> phone screen pixel

  const ic = {
    cal: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5" fill="none" stroke="#8E1C42" stroke-width="2.2"/><path d="M3.5 10h17M8 3v4M16 3v4" stroke="#8E1C42" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="15" r="2" fill="#8E1C42"/></svg>',
    bell: '<svg viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0-6 6v4l-2 3h16l-2-3V9a6 6 0 0 0-6-6z" fill="#8E1C42"/><circle cx="12" cy="19.5" r="2.2" fill="#8E1C42"/></svg>',
    call: '<svg viewBox="0 0 24 24"><path d="M6.6 3.5l2.6-.4 1.6 4.3-2 1.5a11 11 0 0 0 5.3 5.3l1.5-2 4.3 1.6-.4 2.6a2.5 2.5 0 0 1-2.6 2.1A15.5 15.5 0 0 1 4.5 6.1a2.5 2.5 0 0 1 2.1-2.6z" fill="#8E1C42"/></svg>',
    pin: '<svg width="1em" height="1em" viewBox="0 0 24 24"><path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z" fill="none" stroke="#fff" stroke-width="2.2"/><circle cx="12" cy="10" r="2.6" fill="#fff"/></svg>',
    xray: '<svg viewBox="0 0 48 48"><rect x="7" y="5" width="34" height="38" rx="5" fill="none" stroke="#8E1C42" stroke-width="3.5"/><path d="M24 11v26" stroke="#8E1C42" stroke-width="3.5" stroke-linecap="round"/><path d="M23 16c-4 0-8 1-10 4M25 16c4 0 8 1 10 4M23 23c-4 0-8 1-10 4M25 23c4 0 8 1 10 4M23 30c-3 0-6 1-8 3M25 30c3 0 6 1 8 3" fill="none" stroke="#8E1C42" stroke-width="3" stroke-linecap="round"/></svg>',
    us: '<svg viewBox="0 0 48 48"><path d="M19 4h10v11l4 7H15l4-7z" fill="#8E1C42"/><path d="M15 28q9 6 18 0M11 34q13 9 26 0M7 40q17 11 34 0" fill="none" stroke="#8E1C42" stroke-width="3.2" stroke-linecap="round"/></svg>',
    tooth: '<svg viewBox="0 0 48 48"><path d="M16 6c-6 0-9 5-9 11 0 7 3 10 4 16 1 6 3 10 6 10s3-6 4-10c1-3 2-4 3-4s2 1 3 4c1 4 1 10 4 10s5-4 6-10c1-6 4-9 4-16 0-6-3-11-9-11-3 0-5 2-8 2s-5-2-8-2z" fill="#8E1C42"/></svg>',
    steth: '<svg viewBox="0 0 48 48"><path d="M11 5v13a10 10 0 0 0 20 0V5" fill="none" stroke="#8E1C42" stroke-width="3.5" stroke-linecap="round"/><path d="M21 28v5a9 9 0 0 0 18 0v-5" fill="none" stroke="#8E1C42" stroke-width="3.5" stroke-linecap="round"/><circle cx="39" cy="24" r="5" fill="none" stroke="#8E1C42" stroke-width="3.5"/><path d="M8 5h6M28 5h6" stroke="#8E1C42" stroke-width="3.5" stroke-linecap="round"/></svg>'
  };

  // the tapped time on the doctor's page: "दोपहर 12:00" at 761,1887 (304x126) of the 1170x2532 screen, then it turns wine like in the app
  const [sx, sy] = at(761, 1887), sw = 304 * ks, sh = 126 * ks, TR = SW * 0.11;
  const sel = `<div class="hsel" id="hkSel" style="left:${sx}px;top:${sy}px;width:${sw}px;height:${sh}px;border-radius:${30 * ks}px;font-size:${42 * ks}px">दोपहर 12:00</div>`;
  const tap = (k, x, y) => { const [a, b] = at(x, y); return `<div class="htap" id="hkTap${k}" style="left:${a - TR}px;top:${b - TR}px;width:${2 * TR}px;height:${2 * TR}px;border-width:${Math.max(4, TR * 0.12)}px"></div>`; };
  const phone = (k, inner) => `<div class="hph" id="hp${k}" style="width:${PW}px;height:${PH}px"><div class="hscr" style="left:${BZ}px;top:${BZ}px;width:${SW}px;height:${SH}px;border-radius:${Math.round(SW * 0.1)}px">${inner}</div></div>`;
  const CAPS = [[ic.cal, 'ऐप से <em>अपॉइंटमेंट लें</em>'], [ic.bell, 'दवा का समय <em>याद दिलाएगा</em>'], [ic.call, 'या कॉल करें: <em>94152 32231</em>']];
  const caps = CAPS.map(([i, s], k) => `<div class="hcap" id="hc${k}" style="font-size:${L.cap[1]}px;top:${L.cap[0]}px;${TV ? `left:${L.xs[k] - L.capw / 2}px;width:${L.capw}px` : 'left:0;right:0'}"><b>${i}</b><span>${s}</span></div>`).join('');
  const ringBox = TV ? [[760, 760, 580, 160], [1200, 1200, 360, -60]] : [[900, 900, 90, 420], [1300, 1300, -110, 220]];
  // the clinic's facilities (Kapoor Clinic's registration board: general and dental OPD, X-ray, ultrasound)
  const FAC = [[ic.xray, 'एक्स-रे', 'क्लिनिक में'], [ic.us, 'अल्ट्रासाउंड', 'क्लिनिक में'], [ic.tooth, 'दाँतों का इलाज', 'डॉ. सिद्धार्थ कपूर'], [ic.steth, 'डॉक्टर से जाँच', 'डॉ. अनिल कपूर']];
  const T_ = L.tile, x0 = (W - (T_.cols * T_.w + (T_.cols - 1) * T_.gap)) / 2;
  const tiles = FAC.map(([i, a, b], k) => { const c = k % T_.cols, r = Math.floor(k / T_.cols);
    return `<div class="ft" id="ft${k}" style="left:${x0 + c * (T_.w + T_.gap)}px;top:${T_.y + r * (T_.h + T_.gap)}px;width:${T_.w}px;height:${T_.h}px">
      <div class="fi" style="width:${T_.icon}px;height:${T_.icon}px">${i}</div><div class="fl" style="font-size:${T_.lab}px">${a}</div><div class="fs" style="font-size:${T_.sub}px">${b}</div></div>`; }).join('');

  $('stage').insertAdjacentHTML('beforeend', `<div id="hk">
   <div id="hkB">
    ${ringBox.map(([w, h, l, t]) => `<div class="ring" style="width:${w}px;height:${h}px;left:${l}px;top:${t}px"></div>`).join('')}
    <div class="rays" id="hkRays" style="left:${W / 2 - 750}px"></div>
    <img id="hkIcon" src="../lib/icon.png" style="width:${L.hero[2]}px;height:${L.hero[2]}px;left:${W / 2 - L.hero[2] / 2}px">
    <div id="hkT" style="top:${L.title[0]}px;font-size:${L.title[1]}px">अब अपॉइंटमेंट लेना हुआ और आसान,<br>एके हेल्थकेयर में</div>
    ${phone(0, '<img src="shots/slot-view.png">' + sel + tap(0, 913, 1950))}${phone(1, '<img src="shots/meds-view.png">')}${phone(2, '<img src="shots/callbook-view.png">' + tap(2, 585, 2061))}
    ${caps}
    <div id="hkTease" style="top:${L.tease[0]}px;font-size:${L.tease[1]}px">आपके <em>समय की बचत</em></div>
    <div id="hkFac">
     <div class="fh" id="fh1" style="top:${L.fh1[0]}px;font-size:${L.fh1[1]}px;opacity:.9">एके हेल्थकेयर में</div>
     <div class="fh" id="fh2" style="top:${L.fh2[0]}px;font-size:${L.fh2[1]}px">बहुत सारी <em>सुविधाएँ</em></div>
     ${tiles}
     <div id="hkPin" style="top:${L.pin[0]}px"><span style="font-size:${L.pin[1]}px;padding:${TV ? '12px 32px' : '16px 38px'}">${ic.pin} कपूर क्लिनिक · पलिया कलाँ</span></div>
    </div>
   </div>
  </div><div id="hkF"></div>`);
  if (TV) { $('fh1').style.display = 'none'; $('fh2').innerHTML = 'एके हेल्थकेयर में <em>बहुत सारी सुविधाएँ</em>'; }

  const PH_ = [0, 1, 2].map(k => $('hp' + k)), CP = [0, 1, 2].map(k => $('hc' + k)), FT = [0, 1, 2, 3].map(k => $('ft' + k));
  const CIN = [P[0] + 0.1, P[1] + 0.1, P[2] + 3.05];   // the call caption comes with "या फिर इस नंबर पर"
  const TAPS = [[$('hkTap0'), P[0] + 2.0], [$('hkTap2'), P[2] + 4.35]];
  const TILE_IN = [F + 1.5, F + 1.68, F + 1.86, F + 2.04], HI = [F + 4.1, F + 4.95];   // X-ray and ultrasound light up when spoken

  function hook(t) {
    const hk = $('hk'), fl = $('hkF');
    const fIn = pr(t, HK - 0.18, 0.18), fOut = pr(t, HK, 0.42);
    fl.style.opacity = (t < HK ? fIn * fIn : 1 - eo(fOut)) * 0.95;
    if (t >= HK) { hk.style.display = 'none'; return; }
    hk.style.display = 'block';
    // the owner's gold line with the logo: already there in the first frame, then up to the top when the phones come
    const th = 2 * L.title[1] * 1.25, hs = L.hero[1], mv = io(pr(t, P[0] - 0.5, 0.55)), z0 = 0.96 + 0.04 * eo(pr(t, 0, 1.2));
    const dy = (L.hero[0] - (L.title[0] + th / 2)) * (1 - mv), sc = (hs + (1 - hs) * mv) * (mv > 0 ? 1 : z0);
    const say = pulse(t, G + 0.2, 3.6) * (1 - mv);   // a soft glow while it is spoken
    $('hkT').style.transform = `translateY(${dy}px) scale(${sc})`;
    $('hkT').style.textShadow = `0 6px 24px rgba(40,0,15,.35),0 0 ${40 * say}px rgba(255,210,122,${0.55 * say})`;
    const icy = L.hero[0] - th * hs / 2 - 50 - L.hero[2] / 2, ic = $('hkIcon');
    ic.style.top = (icy - L.hero[2] / 2) + 'px'; ic.style.opacity = 1 - mv;
    ic.style.transform = `translateY(${-140 * mv}px) scale(${z0 * (1 - 0.4 * mv)})`;
    const ry = $('hkRays'); ry.style.top = (icy + 60 - 750) + 'px'; ry.style.opacity = 1 - mv; ry.style.transform = `rotate(${t * 9}deg)`;
    // the phones, then out when the facilities come
    const fo = io(pr(t, F - 0.3, 0.45));
    PH_.forEach((ph, k) => {
      const a = P[k], p = back(pr(t, a - 0.05, 0.5));
      let x = L.xs[TV ? k : 1], y = L.phone.top, s = 0.55 + 0.45 * p, r = 0, z = 10 + k;
      if (!TV) {   // phone: the newest phone stands in the middle, older ones move to the sides like a hand of cards
        const side = k === 0 ? 0 : k === 1 ? 2 : -1;
        const m = k < 2 ? io(pr(t, P[k + 1] - 0.1, 0.5)) : 0;
        if (side >= 0) { x = 540 + (L.xs[side] - 540) * m; s = s * (1 - 0.3 * m); r = (side === 0 ? -9 : 9) * m; y = L.phone.top + 70 * m; z = 10 - k; }
      }
      ph.style.left = (x - PW / 2) + 'px'; ph.style.top = y + 'px'; ph.style.zIndex = z;
      ph.style.transform = `translateY(${(1 - p) * 120 + 60 * fo}px) scale(${s * (1 - 0.12 * fo)}) rotate(${r}deg)`;
      ph.style.opacity = clamp(p * 2) * (1 - fo);
      ph.style.display = t >= a - 0.05 && fo < 1 ? 'block' : 'none';
      const c = CP[k], cin = eo(pr(t, CIN[k], 0.4)), cout = TV || k === 2 ? 0 : io(pr(t, P[k + 1] - 0.15, 0.3));
      c.style.opacity = cin * (1 - cout) * (1 - fo); c.style.transform = `translateY(${(1 - cin) * 40 - cout * 30}px)`;
    });
    TAPS.forEach(([el, a]) => { const q = pr(t, a, 0.7); el.style.opacity = q > 0 && q < 1 ? 1 - q : 0; el.style.transform = `scale(${0.4 + 1.0 * eo(q)})`; });
    const sl = $('hkSel'); sl.style.opacity = clamp(pr(t, P[0] + 2.12, 0.12)); sl.style.transform = `scale(${1 + 0.08 * pulse(t, P[0] + 2.12, 0.3)})`;
    const te = back(pr(t, P[2] + 5.3, 0.45)), tz = $('hkTease'); tz.style.opacity = clamp(te * 1.5) * (1 - fo); tz.style.transform = `translateY(${(1 - te) * 50}px) scale(${0.85 + 0.15 * te})`;
    // the facilities
    const fa = $('hkFac'); fa.style.display = t >= F - 0.1 ? 'block' : 'none';
    if (t < F - 0.1) return;
    const h1 = back(pr(t, F + 0.05, 0.5)), h2 = TV ? h1 : back(pr(t, F + 1.25, 0.5));
    $('fh1').style.opacity = clamp(h1 * 1.5) * 0.9; $('fh1').style.transform = `translateY(${(1 - h1) * 40}px)`;
    $('fh2').style.opacity = clamp(h2 * 1.5); $('fh2').style.transform = `translateY(${(1 - h2) * 50}px) scale(${0.85 + 0.15 * h2})`;
    FT.forEach((el, k) => { const p = back(pr(t, TILE_IN[k], 0.5)), h = k < 2 ? pulse(t, HI[k], 0.7) : 0;
      el.style.opacity = clamp(p * 2); el.style.transform = `translateY(${(1 - p) * 80}px) scale(${(0.7 + 0.3 * p) * (1 + 0.07 * h)})`;
      el.style.boxShadow = `0 30px 60px rgba(40,2,16,.35),0 0 0 ${12 * h}px rgba(255,210,122,${0.95 * h})`; });
    const pn = back(pr(t, F + 2.6, 0.5)), pi = $('hkPin'); pi.style.opacity = clamp(pn * 1.5); pi.style.transform = `translateY(${(1 - pn) * 40}px)`;
  }

  const main = window.seek;
  window.seek = t => { main(Math.max(0, t - HK)); hook(t); };
  window.TOTAL = window.TOTAL + HK;
  const imgs = [...$('hk').querySelectorAll('img')];
  window.ready = window.ready.then(async x => { await Promise.all(imgs.map(im => im.complete ? 0 : new Promise(r => { im.onload = im.onerror = r; }))); window.seek(0); return Math.round((x + HK) * 100) / 100; });
  const ev = [[0.02, 'shimmer'], [P[0] - 0.55, 'whoosh']];
  P.forEach((a, k) => { if (k) ev.push([a - 0.12, 'whoosh']); ev.push([a + 0.2, 'pop']); });
  TAPS.forEach(([el, a]) => ev.push([a, 'tap']));
  ev.push([P[2] + 3.1, 'pop'], [P[2] + 5.35, 'stamp'], [F - 0.3, 'whoosh'], [F + 1.3, 'shimmer']);
  TILE_IN.forEach(a => ev.push([a + 0.15, 'pop'])); ev.push([HI[0], 'pop'], [HI[1], 'pop'], [F + 2.65, 'pop']);
  ev.push([HK - 0.1, 'whooshbig']);
  window.EVENTS = ev.concat(window.EVENTS.map(([a, k]) => [a + HK, k]));
})();
