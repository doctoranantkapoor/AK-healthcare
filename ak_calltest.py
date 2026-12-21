"""Test before your video call: camera, microphone, sound and internet (improvement run 2026-12-21 10:43 AM).

Detail audit of journey 3 (booking, paying for and joining a video call) compared our /call-test with the NHS's
Near Me video service (Scotland): its test call checks the camera, the microphone, the speakers and the connection,
and says what to do when a check fails. Ours only showed the camera picture and a microphone bar.

- One tap on "Start the test" checks the camera (picture starts, or why not: blocked, busy, none found), the
  microphone (hears the patient within 12 s, else a warning) and the internet (a small download and upload to our
  own server, then whether a video connection can be made on this network: the same relay servers as the real call).
- "Play a sound" plays a short chime; the patient answers "Did you hear it?" (no app can hear its own speaker).
- Each check ends as a green "works", an amber warning or a red problem, with plain steps to fix it under it.
  When all four are done: "Everything works. You are ready for your video call." or "Some things need fixing".
- Nothing is recorded, stored or sent: the test bytes are random, the camera and microphone stay on the phone.
  No database change.
"""
import json
import os

from flask import make_response, request

import ak_app as A
import ak_calls
import ak_home as H

app = A.app

NET_DOWN = 200_000   # bytes the phone downloads for the speed check
NET_UP = 100_000     # bytes the phone sends back
NET_MAX = 262_144    # never more than this either way


@app.route("/api/net-test", methods=["GET", "POST"])
def net_test():
    """Random bytes for the internet check. Only for signed-in phones (cookie present; no database trip, so the
    timing is the network, not our database). Nothing is kept."""
    if not A._signed_in():
        return ak_calls.jresp({"error": "sign in"}, 401)
    if request.method == "POST":
        if (request.content_length or 0) > NET_MAX:
            return ak_calls.jresp({"error": "too big"}, 413)
        n = len(request.get_data(cache=False) or b"")
        resp = ak_calls.jresp({"n": n})
    else:
        try:
            n = max(0, min(NET_MAX, int(request.args.get("n", "0"))))
        except ValueError:
            n = 0
        resp = make_response(os.urandom(n))  # random, so nothing on the way can squeeze it smaller
        resp.headers["Content-Type"] = "application/octet-stream"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/net-test/ice")
@A.authed
def net_test_ice():
    """The same connection servers a real call uses (with the relay), so the video check is honest."""
    resp = ak_calls.jresp({"ice": json.loads(ak_calls.ice_servers())})
    resp.headers["Cache-Control"] = "no-store"
    return resp


ROWS = [  # key, icon, name, first chip text
    ("cam", "📷", "Camera", "Not tested yet"),
    ("mic", "🎤", "Microphone", "Not tested yet"),
    ("snd", "🔊", "Sound", "Not tested yet"),
    ("net", "📶", "Internet", "Not tested yet"),
]

FIX = {  # what to do when a check fails (from the NHS Near Me troubleshooting guides, in plain words)
    "blocked": "The phone did not allow the camera or microphone. Tap the lock sign next to the web address, "
               "choose Allow for the camera and microphone, then tap Start the test again. On iPhone use Safari.",
    "busy": "Another app is using the camera or microphone. Close other apps, like WhatsApp or another video call, "
            "and try again. If it still does not work, restart the phone.",
    "none": "No camera or microphone was found. On a computer, plug in a webcam with a microphone, or use your phone.",
    "nopic": "The camera picture did not start. Close other apps and try again. Check nothing covers the camera.",
    "quiet": "We could not hear you yet. Speak a little louder, check nothing covers the microphone, and take out "
             "earphones that have no microphone.",
    "nosound": "Turn up the volume and take the phone off silent. If you use earphones or Bluetooth, check they are "
               "connected. Then play the sound again.",
    "slow": "Your internet is slow. Move closer to the Wi-Fi or try mobile data. Ask others at home to stop videos "
            "during your call.",
    "offline": "Your phone is not connected to the internet. Turn on Wi-Fi or mobile data and try again.",
    "rtc": "This network may block video calls (some office or hospital Wi-Fi does). Try mobile data instead.",
    "browser": "This browser cannot make video calls. Open the app in Chrome, or in Safari on iPhone.",
}


def _row(k, icon, name, first):
    extra = ""
    if k == "mic":
        extra = '<div class="ctbar"><div id="lvl"></div></div>'
    if k == "snd":
        extra = ('<div class="row ctsnd"><button class="btn ghost sm" type="button" id="ctplay">▶ Play a sound</button></div>'
                 '<div class="ctask" id="ctask" hidden><span>Did you hear the sound?</span>'
                 '<div class="row"><button class="btn sm" type="button" id="ctyes">Yes, I heard it</button>'
                 '<button class="btn ghost sm" type="button" id="ctno">No, I heard nothing</button></div></div>')
    return (f'<li class="ctr" data-k="{k}"><div class="cth"><span class="cti" aria-hidden="true">{icon}</span>'
            f'<b>{name}</b><span class="chip" id="ct-{k}" role="status">{first}</span></div>{extra}'
            f'<div class="ctfix" id="fx-{k}" hidden></div></li>')


def body():
    fixes = "".join(f'<p class="ctf" data-f="{k}" hidden>{t}</p>' for k, t in FIX.items())
    return (
        "<h2>Test camera and microphone</h2><p class=\"muted\">Check your camera, microphone, sound and internet "
        "before your video call. Nothing is recorded or sent.</p>"
        '<div class="card" id="ctest"><video id="tv" playsinline muted></video>'
        '<div class="row"><button class="btn" id="tgo" type="button">Start the test</button>'
        '<button class="btn ghost" id="tstop" type="button" hidden>Stop the camera</button></div>'
        f'<ul class="ctl">{"".join(_row(*r) for r in ROWS)}</ul>'
        f'<div id="ctfixes" hidden>{fixes}</div>'
        '<div class="ctsum good" id="ctok" hidden>✓ Everything works. You are ready for your video call.</div>'
        '<div class="ctsum warn" id="ctbad" hidden><b>Some things need fixing.</b> '
        '<span>Follow the steps above, then tap Start the test again.</span></div>'
        '<div id="ctmore" hidden><p class="muted sm">Still not working? Try another phone or a computer, or write to us '
        'before your call.</p><a class="btn ghost sm" href="/feedback?kind=problem">Tell us on Feedback</a></div></div>'
        '<div class="card"><h3>For a good call</h3><ul class="muted sm" style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:4px">'
        "<li>Sit facing a window or a light, not with the light behind you.</li>"
        "<li>Use Wi-Fi or a strong mobile signal. Close other apps.</li>"
        "<li>Earphones help the doctor hear you clearly.</li>"
        "<li>Keep your reports and medicine strips near you.</li>"
        "<li>Keep the app open at your booked time. The doctor answers inside the app.</li></ul></div>"
    )


TEST_JS = r"""<script>(function(){
var $=function(i){return document.getElementById(i)},v=$('tv'),bar=$('lvl'),go=$('tgo'),stop=$('tstop'),st=null,ctx=null,raf=0,
res={},heard=false,qt=0,pt=0,run=0;
var T={good:{cam:'Camera works',mic:'Microphone works',snd:'Sound works',net:'Internet is good'}};
function put(k,cls,txt,fix){var c=$('ct-'+k);c.textContent=txt;c.className='chip'+(cls?' '+cls:'');
var f=$('fx-'+k);f.innerHTML='';if(fix){var src=document.querySelector('#ctfixes [data-f="'+fix+'"]');if(src){var p=src.cloneNode(true);p.hidden=false;f.appendChild(p);}}
f.hidden=!fix;if(cls==='good'||cls==='warn'||cls==='bad')res[k]=cls;else delete res[k];sum();}
function sum(){var n=0,badn=0;['cam','mic','snd','net'].forEach(function(k){if(res[k]){n++;if(res[k]!=='good')badn++;}});
$('ctok').hidden=!(n===4&&badn===0);$('ctbad').hidden=!(n===4&&badn>0);$('ctmore').hidden=!(n===4&&badn>0);
if(n===4){try{localStorage.setItem('akct',JSON.stringify({t:Date.now(),ok:badn===0}));}catch(e){}}}
function stopCam(){if(st)st.getTracks().forEach(function(t){t.stop();});st=null;cancelAnimationFrame(raf);clearTimeout(qt);clearTimeout(pt);
v.srcObject=null;v.classList.remove('on');stop.hidden=true;go.hidden=false;go.disabled=false;bar.style.width='0';}
/* ---- internet: our own server, then can a video connection be made here (same servers as a real call) */
function timed(u,o){var t=performance.now(),ac=window.AbortController?new AbortController():null,k=setTimeout(function(){if(ac)ac.abort();},15000);
return fetch(u,Object.assign({cache:'no-store',credentials:'same-origin',signal:ac?ac.signal:undefined},o||{})).then(function(r){if(!r.ok)throw 0;return r.arrayBuffer();})
.then(function(b){clearTimeout(k);return{ms:performance.now()-t,n:b.byteLength};});}
function ice(list,done){if(!window.RTCPeerConnection)return done('browser');var pc,got=false,tm;
try{pc=new RTCPeerConnection({iceServers:list});}catch(e){return done('browser');}
function fin(){if(!pc)return;clearTimeout(tm);try{pc.close();}catch(e){}pc=null;done(got?'ok':'rtc');}
pc.onicecandidate=function(e){if(!e.candidate){fin();return;}if(/ typ (srflx|relay)/.test(e.candidate.candidate||'')){got=true;fin();}};
try{pc.createDataChannel('t');pc.createOffer().then(function(o){return pc.setLocalDescription(o);}).catch(fin);}catch(e){fin();}
tm=setTimeout(fin,8000);}
function net(my){put('net','','Checking…');
if(navigator.onLine===false){put('net','bad','No internet','offline');return;}
var best=1e9,dn=0,up=0;
timed('/api/net-test?n=0').then(function(a){best=a.ms;return timed('/api/net-test?n=0');}).then(function(a){best=Math.min(best,a.ms);
return timed('/api/net-test?n=__DOWN__');}).then(function(a){dn=a.n*8/a.ms;
return timed('/api/net-test',{method:'POST',headers:{'content-type':'application/octet-stream'},body:new Uint8Array(__UP__)});})
.then(function(a){up=__UP__*8/a.ms;if(my!==run)return;
var slow=dn<500||up<300||best>1500;
fetch('/api/net-test/ice',{cache:'no-store',credentials:'same-origin'}).then(function(r){return r.json();}).then(function(j){
ice(j.ice||[],function(r){if(my!==run)return;
if(r==='browser')put('net','bad','Video calls not possible here','browser');
else if(r==='rtc')put('net','warn','Video may be blocked','rtc');
else if(slow)put('net','warn','Internet is slow','slow');
else put('net','good',T.good.net);});}).catch(function(){if(my===run)put('net',slow?'warn':'good',slow?'Internet is slow':T.good.net,slow?'slow':'');});})
.catch(function(){if(my===run)put('net','bad','No internet','offline');});}
/* ---- camera and microphone */
go.onclick=function(){go.disabled=true;run++;var my=run;heard=false;['cam','mic','net'].forEach(function(k){put(k,'','Checking…');});
net(my);
if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){put('cam','bad','Camera not available','browser');put('mic','bad','Microphone not available','browser');go.disabled=false;return;}
navigator.mediaDevices.getUserMedia({video:{facingMode:'user'},audio:true}).then(function(s){st=s;v.srcObject=s;v.classList.add('on');var pp=v.play();if(pp&&pp.catch)pp.catch(function(){});
go.hidden=true;stop.hidden=false;
if(!s.getVideoTracks().length)put('cam','bad','No camera found','none');
else{put('cam','','Starting…');pt=setTimeout(function(){if(v.videoWidth>0)put('cam','good',T.good.cam);else put('cam','warn','No picture yet','nopic');},2500);
v.onloadeddata=function(){if(res.cam!=='good'){clearTimeout(pt);put('cam','good',T.good.cam);}};}
if(!s.getAudioTracks().length){put('mic','bad','No microphone found','none');return;}
put('mic','','Say something…');
qt=setTimeout(function(){if(!heard)put('mic','warn','We cannot hear you yet','quiet');},12000);
try{ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();if(ctx.resume)ctx.resume();
var src=ctx.createMediaStreamSource(s),an=ctx.createAnalyser();an.fftSize=512;src.connect(an);var buf=new Uint8Array(an.fftSize);
(function tick(){an.getByteTimeDomainData(buf);var m=0;for(var i=0;i<buf.length;i++){m=Math.max(m,Math.abs(buf[i]-128));}
var p=Math.min(100,m*1.6);bar.style.width=p+'%';if(p>18&&!heard){heard=true;clearTimeout(qt);put('mic','good',T.good.mic);}raf=requestAnimationFrame(tick);})();}catch(e){}})
.catch(function(e){go.disabled=false;var n=(e&&e.name)||'';
if(n==='NotFoundError'||n==='OverconstrainedError'){put('cam','bad','No camera found','none');put('mic','bad','No microphone found','none');}
else if(n==='NotReadableError'||n==='AbortError'||n==='TrackStartError'){put('cam','bad','Camera busy','busy');put('mic','bad','Microphone busy','busy');}
else{put('cam','bad','Camera blocked','blocked');put('mic','bad','Microphone blocked','blocked');}});};
stop.onclick=stopCam;
/* ---- sound: a short chime made on the phone; the patient says whether they heard it */
function chime(){var r=22050,len=Math.round(r*1.6),d=new DataView(new ArrayBuffer(44+len*2));
function s(o,t){for(var i=0;i<t.length;i++)d.setUint8(o+i,t.charCodeAt(i));}
s(0,'RIFF');d.setUint32(4,36+len*2,true);s(8,'WAVEfmt ');d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,1,true);
d.setUint32(24,r,true);d.setUint32(28,r*2,true);d.setUint16(32,2,true);d.setUint16(34,16,true);s(36,'data');d.setUint32(40,len*2,true);
var notes=[[0,880],[0.4,660],[0.8,880],[1.2,660]];for(var i=0;i<len;i++){var t=i/r,x=0;
notes.forEach(function(nn){var u=t-nn[0];if(u>=0&&u<0.4)x+=Math.sin(2*Math.PI*nn[1]*u)*Math.exp(-u*7)*Math.min(1,u*200);});
d.setInt16(44+i*2,Math.max(-1,Math.min(1,x*0.6))*32767,true);}
return URL.createObjectURL(new Blob([d],{type:'audio/wav'}));}
var url=null;
$('ctplay').onclick=function(){try{url=url||chime();var a=new Audio(url);a.volume=1;var p=a.play();if(p&&p.catch)p.catch(function(){});}catch(e){}
put('snd','','Playing…');$('ctask').hidden=false;this.textContent='▶ Play it again';};
$('ctyes').onclick=function(){put('snd','good',T.good.snd);$('ctask').hidden=true;};
$('ctno').onclick=function(){put('snd','bad','No sound','nosound');};
})();</script>""".replace("__DOWN__", str(NET_DOWN)).replace("__UP__", str(NET_UP))


@app.get("/call-test")
@A.authed
def call_test():
    return A.page(body(), "/doctor", True, TEST_JS)


A.CSS_PARTS.append(
    "#tv{display:block;width:100%;max-height:320px;background:#2B1B21;border-radius:16px;transform:scaleX(-1);aspect-ratio:4/3}"
    ".ctl{list-style:none;margin:10px 0 4px;padding:0;display:flex;flex-direction:column;gap:8px}"
    ".ctr{border:1px solid var(--line);border-radius:14px;padding:10px 12px;background:#fff}"
    ".cth{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.cth b{flex:1;min-width:90px}"
    ".cti{font-size:20px;line-height:1}"
    ".ctbar{height:10px;border-radius:99px;background:var(--brand-50);overflow:hidden;margin-top:8px}"
    ".ctbar div{height:100%;width:0;background:var(--brand);transition:width .08s}"
    ".ctsnd{margin-top:8px}.ctask{margin-top:8px;font-weight:600}.ctask .row{margin-top:6px}"
    ".ctfix p{margin:8px 0 0;font-size:14px;line-height:1.45;color:var(--ink);background:#FFF8EC;border:1px solid #F2D9A6;"
    "border-radius:10px;padding:8px 10px}"
    ".ctsum{margin:10px 0 4px;padding:10px 12px;border-radius:12px;font-weight:600}"
    ".ctsum.good{background:#F1F8F3;border:1px solid #B7DCC2;color:#1E6B3A;font-weight:700}"
    ".ctsum.warn{background:#FFF8EC;border:1px solid #F2D9A6;color:#6B4A0E}"
)

HI_PAIRS = [
    ("Check your camera, microphone, sound and internet before your video call. Nothing is recorded or sent.",
     "वीडियो कॉल से पहले अपना कैमरा, माइक, आवाज़ और इंटरनेट जाँच लें। कुछ भी रिकॉर्ड नहीं होता, कहीं नहीं भेजा जाता।"),
    ("Start the test", "जाँच शुरू करें"),
    ("Stop the camera", "कैमरा बंद करें"),
    ("Camera", "कैमरा"), ("Microphone", "माइक"), ("Sound", "आवाज़"), ("Internet", "इंटरनेट"),
    ("Not tested yet", "अभी जाँचा नहीं"),
    ("Checking…", "जाँच हो रही है…"),
    ("Starting…", "शुरू हो रहा है…"),
    ("Camera works", "कैमरा ठीक है"),
    ("Microphone works", "माइक ठीक है"),
    ("Sound works", "आवाज़ ठीक है"),
    ("Internet is good", "इंटरनेट ठीक है"),
    ("Internet is slow", "इंटरनेट धीमा है"),
    ("No internet", "इंटरनेट नहीं है"),
    ("Video may be blocked", "वीडियो रुक सकता है"),
    ("Video calls not possible here", "यहाँ वीडियो कॉल नहीं हो सकती"),
    ("Say something…", "कुछ बोलिए…"),
    ("We cannot hear you yet", "अभी आपकी आवाज़ नहीं आ रही"),
    ("No picture yet", "अभी तस्वीर नहीं आई"),
    ("No camera found", "कैमरा नहीं मिला"),
    ("No microphone found", "माइक नहीं मिला"),
    ("Camera blocked", "कैमरे की इजाज़त नहीं मिली"),
    ("Microphone blocked", "माइक की इजाज़त नहीं मिली"),
    ("Camera busy", "कैमरा किसी और ऐप में चल रहा है"),
    ("Microphone busy", "माइक किसी और ऐप में चल रहा है"),
    ("Camera not available", "कैमरा नहीं चल सकता"),
    ("Microphone not available", "माइक नहीं चल सकता"),
    ("▶ Play a sound", "▶ आवाज़ चलाएँ"),
    ("▶ Play it again", "▶ फिर से चलाएँ"),
    ("Playing…", "चल रही है…"),
    ("Did you hear the sound?", "क्या आपको आवाज़ सुनाई दी?"),
    ("Yes, I heard it", "हाँ, सुनाई दी"),
    ("No, I heard nothing", "नहीं, कुछ नहीं सुनाई दिया"),
    ("No sound", "आवाज़ नहीं आई"),
    ("✓ Everything works. You are ready for your video call.", "✓ सब ठीक है। आप वीडियो कॉल के लिए तैयार हैं।"),
    ("Some things need fixing.", "कुछ चीज़ें ठीक करनी हैं।"),
    ("Follow the steps above, then tap Start the test again.", "ऊपर लिखे तरीके से ठीक करें, फिर ‘जाँच शुरू करें’ दोबारा दबाएँ।"),
    ("Still not working? Try another phone or a computer, or write to us before your call.",
     "फिर भी नहीं चल रहा? दूसरा फ़ोन या कंप्यूटर आज़माएँ, या कॉल से पहले हमें लिखें।"),
    ("Tell us on Feedback", "फ़ीडबैक में हमें बताएँ"),
    (FIX["blocked"], "फ़ोन ने कैमरा या माइक की इजाज़त नहीं दी। वेब पते के पास ताले का निशान दबाएँ, कैमरा और माइक के लिए "
                     "‘Allow’ चुनें, फिर ‘जाँच शुरू करें’ दोबारा दबाएँ। आईफ़ोन पर Safari चलाएँ।"),
    (FIX["busy"], "कैमरा या माइक किसी और ऐप में चल रहा है। दूसरे ऐप बंद करें, जैसे व्हाट्सऐप या कोई और वीडियो कॉल, फिर दोबारा "
                  "कोशिश करें। फिर भी न चले तो फ़ोन बंद करके दोबारा चालू करें।"),
    (FIX["none"], "कैमरा या माइक नहीं मिला। कंप्यूटर पर माइक वाला वेबकैम लगाएँ, या अपने फ़ोन से कॉल करें।"),
    (FIX["nopic"], "कैमरे की तस्वीर शुरू नहीं हुई। दूसरे ऐप बंद करके दोबारा कोशिश करें। देखें कि कैमरा किसी चीज़ से ढका तो नहीं है।"),
    (FIX["quiet"], "अभी आपकी आवाज़ नहीं आई। थोड़ा ज़ोर से बोलें, देखें कि माइक ढका न हो, और बिना माइक वाले ईयरफ़ोन निकाल दें।"),
    (FIX["nosound"], "आवाज़ बढ़ाएँ और फ़ोन को साइलेंट से हटाएँ। ईयरफ़ोन या ब्लूटूथ लगा है तो देखें कि वह जुड़ा हो। फिर आवाज़ दोबारा चलाएँ।"),
    (FIX["slow"], "आपका इंटरनेट धीमा है। वाई-फ़ाई के पास जाएँ या मोबाइल डेटा चलाएँ। कॉल के समय घर के दूसरे लोग वीडियो न चलाएँ।"),
    (FIX["offline"], "आपका फ़ोन इंटरनेट से नहीं जुड़ा है। वाई-फ़ाई या मोबाइल डेटा चालू करके दोबारा कोशिश करें।"),
    (FIX["rtc"], "यह नेटवर्क वीडियो कॉल रोक सकता है (कुछ दफ़्तर या अस्पताल का वाई-फ़ाई ऐसा करता है)। इसकी जगह मोबाइल डेटा चलाएँ।"),
    (FIX["browser"], "इस ब्राउज़र से वीडियो कॉल नहीं हो सकती। ऐप को Chrome में खोलें, या आईफ़ोन पर Safari में।"),
]

H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
