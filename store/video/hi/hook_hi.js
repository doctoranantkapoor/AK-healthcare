// Opening hook before the logo (owner 2026-12-14: "our video should attract people ... they think 'what kind of app is this, let's try it once'").
// Scene A: the problem everyone knows (a long queue, hours lost). Scene B: "अब घर बैठे" + three real app screens pop in:
// a video call with the doctor, the medicine alarm with the patient's name, asking the doctor by voice. Then a flash into the logo.
// Loaded after the main stage script: it shifts the main film by HK seconds and draws the hook on top. Works for both stages
// (phone 1080x1920 and TV 1920x1080). Timings come from hook_narr.js (made by build_hi.py from the voice clips).
(function () {
  const TV = innerWidth > innerHeight, W = innerWidth, H = innerHeight;
  const N = window.HKN, HK = N.HK, A_END = N.A_END, G = N.G, P = N.P;   // G = the owner's gold line   // P = [t1, t2, t3]: when each phone appears
  const $ = id => document.getElementById(id);
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const io = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  const eo = x => 1 - Math.pow(1 - x, 3);
  const back = x => { const c1 = 1.6, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
  const pr = (t, a, d) => clamp((t - a) / d);
  const css = `
#hk{position:absolute;inset:0;z-index:50;overflow:hidden;font-family:Dev,Txt,sans-serif}
#hkA{position:absolute;inset:0;background:#FFFBF6}
#hkA:before{content:"";position:absolute;inset:0;background-image:radial-gradient(rgba(142,28,66,.12) 2px,transparent 2.4px);background-size:40px 40px}
#hkClock{position:absolute;will-change:transform}
#hkClock svg{width:100%;height:100%;display:block;overflow:visible}
.hkl{position:absolute;left:0;right:0;text-align:center;color:#2B1B21;font-family:Dev;font-weight:700;white-space:nowrap}
.hkl .w{display:inline-block;will-change:transform}
.hkl em{font-style:normal;color:#8E1C42;position:relative}
.hkl em i{position:absolute;left:-4%;top:52%;height:.11em;border-radius:.06em;background:#5C1029;width:0}
#hkQ{position:absolute;display:flex;align-items:flex-end}
#hkQ svg{display:block;will-change:transform}
#hkPills{position:absolute;display:flex;gap:22px}
#hkPills span{display:inline-block;background:#fff;border:3px solid #EEDFE0;color:#6E1534;border-radius:999px;font-family:Dev;font-weight:700;will-change:transform;box-shadow:0 12px 26px rgba(92,16,41,.12)}
#hkTease{position:absolute;left:0;right:0;text-align:center;font-family:Dev;font-weight:700;white-space:nowrap;will-change:transform}
#hkTease em{font-style:normal;color:#FFD27A}
#hkGround{position:absolute;height:6px;border-radius:3px;background:#EEDFE0}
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
#hkMic{position:absolute;border-radius:50%;border:solid #FFD27A;pointer-events:none}
/* the video-call screen, drawn like the app's own call page (doctor full screen, name on top, mute and camera below) */
.cl{position:absolute;inset:0}
.cl .dv{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 30%}
.cl .tp{position:absolute;left:0;right:0;top:0;background:linear-gradient(rgba(0,0,0,.72),transparent);display:flex;justify-content:space-between;align-items:flex-start}
.cl .nm{font-family:Dev;font-weight:700;line-height:1.2}.cl .sb{font-weight:600;opacity:.9}
.cl .tr{display:flex;flex-direction:column;align-items:flex-end}
.cl .tm{background:rgba(255,255,255,.22);border-radius:99px;font-family:Txt;font-weight:700}
.cl .rc{display:inline-flex;align-items:center;background:rgba(229,57,53,.92);border-radius:99px;font-weight:700}
.cl .rc:before{content:"";border-radius:50%;background:#fff}
.cl .me{position:absolute;border:2px solid rgba(255,255,255,.85);background:linear-gradient(160deg,#5b4a52,#2b2226);overflow:hidden}
.cl .me svg{position:absolute;left:12%;bottom:0;width:76%}
.cl .bar{position:absolute;left:0;right:0;bottom:0;background:linear-gradient(transparent,rgba(0,0,0,.82));display:flex;justify-content:center}
.cl .rb{display:flex;flex-direction:column;align-items:center;font-weight:600}
.cl .rb span{border-radius:50%;background:rgba(255,255,255,.22);display:flex;align-items:center;justify-content:center}
.cl .rb svg{width:46%;height:46%}
#hkF{position:absolute;inset:0;z-index:60;background:#fff;opacity:0;pointer-events:none}`;
  document.head.insertAdjacentHTML('beforeend', `<style>${css}</style>`);

  // ---- sizes for the two shapes
  const L = TV ? {
    clock: [380, 330, 380], l1: [190, 64], l2: [280, 140], lx: 700, q: { x: 160, y: 760, n: 10, w: 118, h: 200 }, pills: 'left:700px;top:500px',
    title: [38, 50], hero: [600, 1.55, 170], phone: { w: 310, top: 185 }, xs: [440, 960, 1480], cap: [897, 38], capw: 520, tease: [975, 50]
  } : {
    clock: [540, 570, 400], l1: [830, 74], l2: [930, 150], lx: 0, q: { x: 60, y: 1250, n: 7, w: 140, h: 250 }, pills: 'left:0;right:0;top:1580px;justify-content:center',
    title: [100, 56], hero: [1060, 1.22, 240], phone: { w: 540, top: 290 }, xs: [190, 540, 890], cap: [1560, 66], capw: 1000, tease: [1720, 60]
  };
  const PW = L.phone.w, PH = Math.round(PW * 2.2), BZ = Math.round(PW * 0.028), SW = PW - 2 * BZ, SH = PH - 2 * BZ;

  // ---- person shape for the queue (head + body), colour per person
  const person = (c, k) => `<svg viewBox="0 0 100 170" width="${L.q.w}" height="${L.q.h}" id="hq${k}"><circle cx="50" cy="34" r="24" fill="${c}"/><path d="M12 170 V108 a38 38 0 0 1 76 0 V170z" fill="${c}"/></svg>`;
  const QC = ['#C98A9F', '#B5386A', '#D9A3B5', '#A42652', '#C98A9F', '#8E1C42', '#D9A3B5', '#B5386A', '#C98A9F', '#A42652'];
  const ticks = [...Array(12).keys()].map(i => { const a = i * Math.PI / 6, r1 = i % 3 ? 82 : 74; return `<line x1="${100 + r1 * Math.sin(a)}" y1="${100 - r1 * Math.cos(a)}" x2="${100 + 90 * Math.sin(a)}" y2="${100 - 90 * Math.cos(a)}" stroke="#8E1C42" stroke-width="${i % 3 ? 4 : 7}" stroke-linecap="round"/>`; }).join('');
  const clock = `<svg viewBox="0 0 200 200"><circle cx="100" cy="100" r="98" fill="#fff" stroke="#8E1C42" stroke-width="8"/>${ticks}
   <line id="hkHr" x1="100" y1="100" x2="100" y2="52" stroke="#2B1B21" stroke-width="10" stroke-linecap="round"/>
   <line id="hkMn" x1="100" y1="100" x2="100" y2="26" stroke="#8E1C42" stroke-width="6" stroke-linecap="round"/><circle cx="100" cy="100" r="9" fill="#2B1B21"/></svg>`;
  const words = (s) => s.split(' ').map(w => `<span class="w">${w}</span>`).join(' ');

  const ic = {
    cam: '<svg viewBox="0 0 24 24"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h8A2.5 2.5 0 0 1 16 7.5v9a2.5 2.5 0 0 1-2.5 2.5h-8A2.5 2.5 0 0 1 3 16.5z" fill="#8E1C42"/><path d="M17 10l4-2.5v9L17 14z" fill="#8E1C42"/></svg>',
    bell: '<svg viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0-6 6v4l-2 3h16l-2-3V9a6 6 0 0 0-6-6z" fill="#8E1C42"/><circle cx="12" cy="19.5" r="2.2" fill="#8E1C42"/></svg>',
    mic: '<svg viewBox="0 0 24 24"><rect x="8.5" y="2.5" width="7" height="12" rx="3.5" fill="#8E1C42"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" fill="none" stroke="#8E1C42" stroke-width="2.2" stroke-linecap="round"/></svg>',
    wmic: '<svg viewBox="0 0 24 24"><rect x="8.5" y="2.5" width="7" height="12" rx="3.5" fill="#fff"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></svg>',
    wcam: '<svg viewBox="0 0 24 24"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h8A2.5 2.5 0 0 1 16 7.5v9a2.5 2.5 0 0 1-2.5 2.5h-8A2.5 2.5 0 0 1 3 16.5z" fill="#fff"/><path d="M17 10l4-2.5v9L17 14z" fill="#fff"/></svg>'
  };
  const f = SW / 390;  // the call screen is drawn at the size of a 390-wide phone page
  const callScreen = `<div class="cl"><img class="dv" src="ph/anil_big.jpg">
   <div class="tp" style="padding:${14 * f}px ${16 * f}px ${34 * f}px"><div><div class="nm" style="font-size:${21 * f}px">डॉ. अनिल कपूर</div><div class="sb" style="font-size:${13 * f}px;margin-top:${3 * f}px">वीडियो कॉल · 10 मिनट</div></div>
   <div class="tr" style="gap:${6 * f}px"><span class="tm" id="hkTm" style="font-size:${14 * f}px;padding:${3 * f}px ${10 * f}px">2:14</span><span class="rc" style="font-size:${12 * f}px;padding:${3 * f}px ${9 * f}px;gap:${6 * f}px"><i style="display:none"></i>रिकॉर्डिंग</span></div></div>
   <div class="me" style="right:${12 * f}px;top:${96 * f}px;width:${100 * f}px;height:${133 * f}px;border-radius:${14 * f}px"><svg viewBox="0 0 100 110"><circle cx="50" cy="40" r="22" fill="#cdb6be"/><path d="M8 110 V96 a42 34 0 0 1 84 0 V110z" fill="#cdb6be"/></svg></div>
   <div class="bar" style="padding:${22 * f}px ${10 * f}px ${20 * f}px;gap:${26 * f}px">
    <div class="rb" style="font-size:${11 * f}px;gap:${5 * f}px"><span style="width:${56 * f}px;height:${56 * f}px">${ic.wmic}</span>म्यूट</div>
    <div class="rb" style="font-size:${11 * f}px;gap:${5 * f}px"><span style="width:${56 * f}px;height:${56 * f}px">${ic.wcam}</span>कैमरा</div></div></div>`;
  const phone = (k, inner) => `<div class="hph" id="hp${k}" style="width:${PW}px;height:${PH}px"><div class="hscr" style="left:${BZ}px;top:${BZ}px;width:${SW}px;height:${SH}px;border-radius:${Math.round(SW * 0.1)}px">${inner}</div></div>`;
  const CAPS = [[ic.cam, 'डॉक्टर से <em>वीडियो कॉल</em>'], [ic.bell, 'आपके नाम से <em>दवा का अलार्म</em>'], [ic.mic, 'बोलकर <em>सवाल पूछें</em>']];
  const caps = CAPS.map(([i, s], k) => `<div class="hcap" id="hc${k}" style="font-size:${L.cap[1]}px;top:${L.cap[0]}px;${TV ? `left:${L.xs[k] - L.capw / 2}px;width:${L.capw}px` : 'left:0;right:0'}"><b>${i}</b><span>${s}</span></div>`).join('');
  const ringBox = TV ? [[760, 760, 580, 160], [1200, 1200, 360, -60]] : [[900, 900, 90, 420], [1300, 1300, -110, 220]];

  $('stage').insertAdjacentHTML('beforeend', `<div id="hk">
   <div id="hkA">
    <div id="hkClock" style="width:${L.clock[2]}px;height:${L.clock[2]}px;left:${L.clock[0] - L.clock[2] / 2}px;top:${L.clock[1] - L.clock[2] / 2}px">${clock}</div>
    <div class="hkl" id="hkL1" style="top:${L.l1[0]}px;font-size:${L.l1[1]}px;${TV ? `left:${L.lx}px;text-align:left` : ''};color:#6C5960">${words('डॉक्टर को दिखाने के लिए')}</div>
    <div class="hkl" id="hkL2" style="top:${L.l2[0]}px;font-size:${L.l2[1]}px;${TV ? `left:${L.lx}px;text-align:left` : ''}"><span class="w">घंटों</span> <span class="w"><em>लाइन<i id="hkStrike"></i></em></span> <span class="w">में?</span></div>
    <div id="hkGround" style="left:${L.q.x - 20}px;top:${L.q.y + L.q.h}px;width:${W - 2 * L.q.x + 40}px"></div>
    <div id="hkQ" style="left:${L.q.x}px;top:${L.q.y}px;width:${W - 2 * L.q.x}px;justify-content:space-between">${[...Array(L.q.n).keys()].map(k => person(QC[k], k)).join('')}</div>
    <div id="hkPills" style="${L.pills}">${['लंबा सफ़र', 'किराया-भाड़ा', 'काम की छुट्टी'].map(x => `<span style="font-size:${TV ? 40 : 46}px;padding:${TV ? '10px 26px' : '12px 30px'}">${x}</span>`).join('')}</div>
   </div>
   <div id="hkB">
    ${ringBox.map(([w, h, l, t]) => `<div class="ring" style="width:${w}px;height:${h}px;left:${l}px;top:${t}px"></div>`).join('')}
    <div class="rays" id="hkRays" style="left:${W / 2 - 750}px"></div>
    <img id="hkIcon" src="../lib/icon.png" style="width:${L.hero[2]}px;height:${L.hero[2]}px;left:${W / 2 - L.hero[2] / 2}px">
    <div id="hkT" style="top:${L.title[0]}px;font-size:${L.title[1]}px">अब अपॉइंटमेंट लेना हुआ और आसान,<br>एके हेल्थकेयर में</div>
    ${phone(0, callScreen)}${phone(1, '<img src="shots/meds-view.png">')}${phone(2, '<img src="shots/chat-view.png"><div id="hkMic"></div>')}
    ${caps}
    <div id="hkTease" style="top:${L.tease[0]}px;font-size:${L.tease[1]}px">ये सब, <em>एक ही ऐप</em> में</div>
   </div>
  </div><div id="hkF"></div>`);

  const PH_ = [0, 1, 2].map(k => $('hp' + k)), CP = [0, 1, 2].map(k => $('hc' + k)), QS = [...$('hkQ').children];
  const L1W = [...$('hkL1').querySelectorAll('.w')], L2W = [...$('hkL2').querySelectorAll('.w')];
  const mic = $('hkMic'); const MW = SW * (137 / 1170) * 1.35;
  mic.style.width = mic.style.height = MW + 'px'; mic.style.borderWidth = Math.max(4, MW * 0.07) + 'px';
  const ks = Math.max(SW / 1170, SH / 2532);  // the chat screen fills the phone (cover, top), the mic button is at 1019,2190 of 1170x2532
  mic.style.left = (1019 * ks - (1170 * ks - SW) / 2 - MW / 2) + 'px'; mic.style.top = (2190 * ks - MW / 2) + 'px';

  function hook(t) {
    const hk = $('hk'), fl = $('hkF');
    // white flash into the logo
    const fIn = pr(t, HK - 0.18, 0.18), fOut = pr(t, HK, 0.42);
    fl.style.opacity = (t < HK ? fIn * fIn : 1 - eo(fOut)) * 0.95;
    if (t >= HK) { hk.style.display = 'none'; return; }
    hk.style.display = 'block';
    // ---- scene A: the queue
    const cl = $('hkClock');
    cl.style.transform = `scale(${1 + 0.03 * Math.sin(t * 2 * Math.PI)}) rotate(${4 * Math.sin(t * 2 * Math.PI)}deg)`;
    $('hkMn').setAttribute('transform', `rotate(${(t * 450) % 360} 100 100)`);
    $('hkHr').setAttribute('transform', `rotate(${(t * 38 + 40) % 360} 100 100)`);
    L1W.forEach((w, k) => { const p = Math.sin(Math.PI * pr(t, 0.25 + k * 0.1, 0.3)); w.style.opacity = 1; w.style.transform = `translateY(${-8 * p}px)`; });
    L2W.forEach((w, k) => { const p = Math.sin(Math.PI * pr(t, 1.05 + k * 0.22, 0.38)); w.style.opacity = 1; w.style.transform = `scale(${1 + 0.13 * p})`; });
    $('hkStrike').style.width = (108 * io(pr(t, A_END - 0.55, 0.35))) + '%';
    QS.forEach((q, k) => { const hop = Math.sin(Math.PI * pr(t, 0.45 + k * 0.12, 0.3)); const shuffle = 5 * Math.sin(t * 3.1 + k * 1.7);
      q.style.transform = `translateY(${-Math.abs(shuffle) - 34 * hop}px) rotate(${shuffle * 0.4}deg)`; q.style.opacity = 1; });
    [...$('hkPills').children].forEach((x, k) => { const p = back(pr(t, 1.75 + k * 0.28, 0.4)); x.style.opacity = clamp(p * 1.5); x.style.transform = `scale(${0.6 + 0.4 * p})`; });
    // ---- wipe into scene B: a wine circle grows from the middle
    const B = $('hkB'), wp = io(pr(t, A_END, 0.5));
    B.style.clipPath = `circle(${wp * Math.hypot(W, H) * 0.6}px at 50% ${TV ? 50 : 46}%)`;
    B.style.display = wp > 0 ? 'block' : 'none';
    $('hkA').style.display = wp >= 1 ? 'none' : 'block';
    if (wp <= 0) return;
    // the owner's gold line: big in the middle with the logo while it is spoken, then up to the top when the phones come
    const th = 2 * L.title[1] * 1.25, hs = L.hero[1], mv = io(pr(t, P[0] - 0.5, 0.55));
    const tp = back(pr(t, G - 0.1, 0.55)), dy = (L.hero[0] - (L.title[0] + th / 2)) * (1 - mv), sc = (hs + (1 - hs) * mv) * (0.8 + 0.2 * tp);
    $('hkT').style.transform = `translateY(${dy}px) scale(${sc})`; $('hkT').style.opacity = clamp(tp * 1.5);
    const ip = back(pr(t, G - 0.3, 0.55)), icy = L.hero[0] - th * hs / 2 - 50 - L.hero[2] / 2;
    const ic = $('hkIcon'); ic.style.top = (icy - L.hero[2] / 2) + 'px'; ic.style.opacity = clamp(ip * 1.5) * (1 - mv);
    const ry = $('hkRays'); ry.style.top = (icy + 60 - 750) + 'px'; ry.style.opacity = clamp(pr(t, G - 0.3, 0.7)) * (1 - mv);
    ry.style.transform = `rotate(${t * 9}deg) scale(${0.9 + 0.1 * clamp(pr(t, G - 0.3, 1.0))})`;
    ic.style.transform = `translateY(${-140 * mv}px) scale(${(0.5 + 0.5 * ip) * (1 - 0.4 * mv)}) rotate(${10 * (1 - eo(pr(t, G - 0.3, 0.6)))}deg)`;
    $('hkTm').textContent = '2:' + String(14 + Math.floor(Math.max(0, t - P[0]))).padStart(2, '0');
    PH_.forEach((ph, k) => {
      const a = P[k], p = back(pr(t, a - 0.05, 0.5));
      let x = L.xs[TV ? k : 1], y = L.phone.top, s = 0.55 + 0.45 * p, r = 0, z = 10 + k;
      if (!TV) {   // phone: the newest phone stands in the middle, older ones move to the sides like a hand of cards
        const side = k === 0 ? 0 : k === 1 ? 2 : -1;
        const mv = k < 2 ? io(pr(t, P[k + 1] - 0.1, 0.5)) : 0;
        if (side >= 0) { x = 540 + (L.xs[side] - 540) * mv; s = s * (1 - 0.3 * mv); r = (side === 0 ? -9 : 9) * mv; y = L.phone.top + 70 * mv; z = 10 - k; }
      }
      ph.style.left = (x - PW / 2) + 'px'; ph.style.top = y + 'px'; ph.style.zIndex = z;
      ph.style.transform = `translateY(${(1 - p) * 120}px) scale(${s}) rotate(${r}deg)`; ph.style.opacity = clamp(p * 2);
      ph.style.display = t >= a - 0.05 ? 'block' : 'none';
      const c = CP[k], cin = eo(pr(t, a + 0.1, 0.4)), cout = TV || k === 2 ? 0 : io(pr(t, P[k + 1] - 0.15, 0.3));
      c.style.opacity = cin * (1 - cout); c.style.transform = `translateY(${(1 - cin) * 40 - cout * 30}px)`;
    });
    const te = back(pr(t, P[2] + 0.75, 0.45)), tz = $('hkTease'); tz.style.opacity = clamp(te * 1.5); tz.style.transform = `translateY(${(1 - te) * 50}px) scale(${0.85 + 0.15 * te})`;
    const mp = pr(t, P[2] + 0.35, 1.2); mic.style.opacity = mp > 0 ? (1 - (mp * 1.6) % 1) : 0; mic.style.transform = `scale(${0.8 + 0.7 * ((mp * 1.6) % 1)})`;
  }

  const main = window.seek;
  window.seek = t => { main(Math.max(0, t - HK)); hook(t); };
  window.TOTAL = window.TOTAL + HK;
  const imgs = [...$('hk').querySelectorAll('img')];
  window.ready = window.ready.then(async x => { await Promise.all(imgs.map(im => im.complete ? 0 : new Promise(r => { im.onload = im.onerror = r; }))); window.seek(0); return Math.round((x + HK) * 100) / 100; });
  const ev = [[0.02, 'shimmer'], [A_END - 0.05, 'whoosh'], [G - 0.2, 'shimmer'], [P[0] - 0.55, 'whoosh']];
  QS.forEach((q, k) => ev.push([0.45 + k * 0.12, 'pop']));
  [0, 1, 2].forEach(k => ev.push([1.8 + k * 0.28, 'pop']));
  ev.push([P[2] + 0.8, 'stamp']);
  P.forEach((a, k) => { if (k) ev.push([a - 0.12, 'whoosh']); ev.push([a + 0.2, 'pop']); });
  ev.push([HK - 0.1, 'whooshbig']);
  window.EVENTS = ev.concat(window.EVENTS.map(([a, k]) => [a + HK, k]));
})();
