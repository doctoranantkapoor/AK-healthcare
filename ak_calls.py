"""In-app video calls for AK Healthcare.

How it works:
- At the booked time the patient taps "Start video call" in the app. The doctor is taken from the booking;
  the patient never chooses a doctor and never sees a phone number or a reusable link.
- The two owner accounts' phones "ring": a web push notification (sound + vibration) and, when the app is
  open, a full-screen ringing screen with a ringtone. Whoever taps Answer takes the call.
- The call is a direct WebRTC video call between the two phones. Our server only passes the connection
  details (SDP) through the database `calls` table, so calls work on Vercel without a socket server.
- The answering owner's browser records every call automatically (both videos side by side plus both
  voices) and uploads it in 10-second parts to the private `call-recordings` bucket. Only the owners can
  watch or delete recordings; they are kept until an owner deletes them.
- Calls can start only from 10 minutes before to 60 minutes after the booked time, and never again once
  the doctor has ended the consultation. These rules are enforced in the database (see
  supabase/migrations/20261201090000_in_app_video_calls.sql).
- A Supabase pg_cron job calls /api/cron/reminders every minute to push reminders 10 minutes before and
  at the booked time.
"""
import base64
import functools
import hmac
import json
import os
import re
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from flask import g, request

import ak_app as A

app = A.app
esc = A.esc
VAPID_PUBLIC = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
CRON_SECRET = os.environ.get("CRON_SECRET", "").strip()
SITE = "https://akhealthcare.site"
CALL_EARLY = timedelta(minutes=10)
CALL_LATE = timedelta(minutes=60)
DOCTOR_NAMES = {"anil": "Dr. Anil Kapoor", "sid": "Dr. Siddharth Kapoor"}
REC_TYPES = ("video/webm", "video/mp4", "audio/webm", "audio/mp4")
FREE_STORAGE = 1024 ** 3  # Supabase free plan storage


def server_secret():
    return A.PAY_SECRET  # the same server secret that confirms payments (its hash is in public.app_secret)


# ------------------------------------------------------------------ web push (RFC 8291 + RFC 8292)
def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _vapid_auth(endpoint):
    u = urlsplit(endpoint)
    key = ec.derive_private_key(int.from_bytes(_b64d(VAPID_PRIVATE), "big"), ec.SECP256R1())
    seg = lambda d: _b64e(json.dumps(d, separators=(",", ":")).encode())
    signing = seg({"typ": "JWT", "alg": "ES256"}) + "." + seg({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SITE})
    r, s = decode_dss_signature(key.sign(signing.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={signing}.{_b64e(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={VAPID_PUBLIC}"


def push_encrypt(p256dh, auth, payload):
    """aes128gcm Web Push encryption, a single record."""
    ua_pub = _b64d(p256dh)
    eph = ec.generate_private_key(ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = HKDF(hashes.SHA256(), 32, _b64d(auth), b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    return salt + struct.pack("!IB", 4096, len(as_pub)) + as_pub + AESGCM(cek).encrypt(nonce, payload + b"\x02", None)


def push_send(sub, data, ttl=60):
    try:
        r = requests.post(sub["endpoint"], data=push_encrypt(sub["p256dh"], sub["auth"], json.dumps(data).encode()), timeout=6, headers={
            "Authorization": _vapid_auth(sub["endpoint"]), "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream", "TTL": str(ttl), "Urgency": "high"})
        if r.status_code in (404, 410):
            A.http("POST", "/rest/v1/rpc/push_gone", None, data=json.dumps({"p_secret": server_secret(), "p_endpoint": sub["endpoint"]}))
        return r.ok
    except Exception:
        return False


def push_to(who, data, ttl=60):
    """Send a notification to 'owners' or to one user id. Returns how many devices accepted it."""
    if not (server_secret() and VAPID_PUBLIC and VAPID_PRIVATE):
        return 0
    try:
        r = A.http("POST", "/rest/v1/rpc/push_targets", None, data=json.dumps({"p_secret": server_secret(), "p_who": str(who)}))
        subs = r.json() if r.ok else []
    except Exception:
        subs = []
    if not subs:
        return 0
    with ThreadPoolExecutor(min(8, len(subs))) as ex:
        return sum(1 for ok in ex.map(lambda s: push_send(s, data, ttl), subs) if ok)


# ------------------------------------------------------------------ helpers
def jresp(d, status=200):
    r = app.response_class(json.dumps(d), status=status, mimetype="application/json")
    r.headers["Cache-Control"] = "no-store"
    return r


def api(fn):
    """Signed-in JSON endpoint: errors come back as {"error": ...} instead of an HTML page."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        u = A.session()
        if not u:
            return jresp({"error": "signin"}, 401)
        g.user = u
        try:
            resp = jresp(fn(*a, **k))
        except A.Fail as e:
            resp = jresp({"error": e.msg}, e.status if e.status >= 400 else 400)
        except requests.RequestException:
            resp = jresp({"error": "network"}, 503)
        if u["new"]:
            A.set_session(resp, u["new"])
        return resp
    return wrapper


def rpc(fn, **args):
    r = A.http("POST", f"/rest/v1/rpc/{fn}", g.user["token"], data=json.dumps(args))
    if r.status_code == 401:
        raise A.Fail("Please sign in again.", 401)
    if not r.ok:
        raise A.Fail(A.err_msg(r), r.status_code)
    return r.json()


def is_owner():
    return (g.user.get("email") or "").lower() in A.OWNER_EMAILS


def call_window(b):
    st = A.parse_ts(b["starts_at"])
    return st - CALL_EARLY, st + CALL_LATE


def booking_done(bid):
    return bool(A.db_get("calls", booking_id=f"eq.{int(bid)}", final="eq.true", select="id", limit="1"))


def ice_servers():
    servers = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}]
    turn = [u.strip() for u in os.environ.get("TURN_URLS", "").split(",") if u.strip()]
    if turn:
        servers.append({"urls": turn, "username": os.environ.get("TURN_USERNAME", ""), "credential": os.environ.get("TURN_CREDENTIAL", "")})
    return json.dumps(servers)


def hhmm(d):
    return d.strftime("%I:%M %p").lstrip("0")


# ------------------------------------------------------------------ push opt-in (patients and owners)
PUSH_JS = r"""<script>(function(){
var K='__VAPID__',b=document.getElementById('push-btn'),m=document.getElementById('push-msg');if(!b)return;
function u8(s){var p='='.repeat((4-s.length%4)%4),r=atob((s+p).replace(/-/g,'+').replace(/_/g,'/')),a=new Uint8Array(r.length);for(var i=0;i<r.length;i++)a[i]=r.charCodeAt(i);return a;}
function save(s){return fetch('/api/push/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(s.toJSON())});}
function on(){b.hidden=true;m.textContent='✓ Alerts are on for this phone.';}
if(!K||!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){b.hidden=true;m.textContent='This browser cannot show alerts. On iPhone, first add this app to your Home Screen (Share → Add to Home Screen) and open it from there.';return;}
navigator.serviceWorker.register('/sw.js').then(function(){return navigator.serviceWorker.ready;}).then(function(r){return r.pushManager.getSubscription();}).then(function(s){if(s&&Notification.permission==='granted'){save(s);on();}}).catch(function(){});
b.onclick=function(){b.disabled=true;Promise.resolve(Notification.requestPermission()).then(function(p){if(p!=='granted'){b.disabled=false;m.textContent='Alerts are blocked. Allow notifications for this site in your browser settings, then try again.';return;}
return navigator.serviceWorker.ready.then(function(r){return r.pushManager.getSubscription().then(function(s){return s||r.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:u8(K)});});}).then(save).then(on);}).catch(function(){b.disabled=false;m.textContent='Could not turn on alerts. Please try again.';});};
})();</script>"""


def push_card(title, text):
    return (f'<div class="card"><h3>{esc(title)}</h3><div class="muted sm">{esc(text)}</div>'
            '<div class="row"><button class="btn" id="push-btn" type="button">Turn on alerts on this phone</button></div>'
            '<div class="sm" id="push-msg"></div></div>')


def push_script():
    return PUSH_JS.replace("__VAPID__", VAPID_PUBLIC)


@app.post("/api/push/subscribe")
@api
def api_push_subscribe():
    d = request.get_json(silent=True) or {}
    keys = d.get("keys") or {}
    ep, p, a = str(d.get("endpoint", "")), str(keys.get("p256dh", "")), str(keys.get("auth", ""))
    if not (ep.startswith("https://") and p and a):
        raise A.Fail("Bad subscription")
    rpc("push_save", p_endpoint=ep[:1000], p_p256dh=p[:200], p_auth=a[:100])
    return {"ok": True}


# ------------------------------------------------------------------ service worker (notifications)
SW_JS = r"""self.addEventListener('install',function(){self.skipWaiting();});
self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim());});
self.addEventListener('push',function(e){var d={};try{d=e.data.json();}catch(x){}
var o={body:d.body||'',tag:d.tag||'ak',icon:'/icon-192.png',badge:'/icon-192.png',data:{url:d.url||'/',decline:d.decline||''},renotify:true};
if(d.t==='call'){o.requireInteraction=true;o.vibrate=[900,400,900,400,900,400,900,400,900,400,900];o.actions=[{action:'answer',title:'Answer'},{action:'decline',title:'Decline'}];}
else if(d.t==='stop'){o.silent=true;o.renotify=false;}
else{o.vibrate=[300,150,300];}
e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){cs.forEach(function(c){c.postMessage(d);});return self.registration.showNotification(d.title||'AK Healthcare',o);}));});
self.addEventListener('notificationclick',function(e){var n=e.notification,d=n.data||{};n.close();
if(e.action==='decline'&&d.decline){e.waitUntil(fetch(d.decline,{method:'POST',credentials:'include'}).catch(function(){}));return;}
var u=d.url||'/meds';
e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){for(var i=0;i<cs.length;i++){var c=cs[i];if('focus' in c){return c.focus().then(function(w){return w.navigate?w.navigate(u):self.clients.openWindow(u);});}}return self.clients.openWindow(u);}));});
"""

# ------------------------------------------------------------------ ringing screen for owners (on every page while signed in)
RING_JS = r"""<style>.ring{position:fixed;inset:0;z-index:30;background:rgba(20,10,10,.82);display:grid;place-items:center;padding:16px}
.ringbox{background:#fff;border-radius:26px;padding:26px 22px;max-width:360px;width:100%;text-align:center;display:flex;flex-direction:column;gap:8px;box-shadow:0 20px 60px rgba(0,0,0,.4)}
.ringav{font-size:46px;animation:akp 1s ease-in-out infinite}@keyframes akp{50%{transform:scale(1.15)}}
.ringbtns{display:flex;justify-content:center;gap:22px;margin-top:12px}.ringbtns .btn{min-width:120px}</style>
<script>(function(){var ov=null,ctx=null,tm=null,cur=null,to=null;
function tone(){try{ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();if(ctx.resume)ctx.resume();var t=ctx.currentTime;
[0,.45].forEach(function(o){[440,480].forEach(function(f){var s=ctx.createOscillator(),g=ctx.createGain();s.frequency.value=f;g.gain.setValueAtTime(.0001,t+o);g.gain.exponentialRampToValueAtTime(.18,t+o+.03);g.gain.setValueAtTime(.18,t+o+.36);g.gain.exponentialRampToValueAtTime(.0001,t+o+.4);s.connect(g);g.connect(ctx.destination);s.start(t+o);s.stop(t+o+.42);});});}catch(e){}
if(navigator.vibrate)navigator.vibrate([800,300,800]);}
function hide(){if(tm){clearInterval(tm);tm=null;}if(to){clearTimeout(to);to=null;}if(ov){ov.remove();ov=null;}cur=null;if(navigator.vibrate)navigator.vibrate(0);}
function show(d){if(location.pathname.indexOf('/call/')===0||cur===d.id)return;hide();cur=d.id;ov=document.createElement('div');ov.className='ring';
ov.innerHTML='<div class="ringbox"><div class="ringav">📹</div><div class="lbl">Incoming video call</div><h2></h2><div class="muted sm"></div><div class="ringbtns"><button class="btn emergency" type="button">Decline</button><a class="btn" style="background:#2E7D32">Answer</a></div></div>';
ov.querySelector('h2').textContent=d.patient||'A patient';ov.querySelector('.sm').textContent='Video consultation · '+(d.doctor||'');
ov.querySelector('a').href='/call/answer/'+d.id;var id=d.id;
ov.querySelector('button').onclick=function(){fetch('/api/call/'+id+'/decline',{method:'POST'});hide();};
document.body.appendChild(ov);tone();tm=setInterval(tone,2600);to=setTimeout(hide,60000);}
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){});navigator.serviceWorker.addEventListener('message',function(e){var d=e.data||{};if(d.t==='call')show(d);else if(d.t==='stop'&&cur===d.id)hide();});}
function poll(){if(document.hidden)return;fetch('/api/calls/ringing',{headers:{Accept:'application/json'}}).then(function(r){return r.ok?r.json():null;}).then(function(j){if(!j)return;var c=(j.calls||[])[0];if(c){show(c);}else if(cur){hide();}}).catch(function(){});}
poll();setInterval(poll,5000);document.addEventListener('visibilitychange',poll);})();</script>"""


@app.get("/api/calls/ringing")
@api
def api_calls_ringing():
    if not is_owner():
        return {"calls": []}
    since = (A.now() - timedelta(seconds=60)).isoformat()
    rows = A.db_get("calls", status="eq.ringing", created_at=f"gte.{since}", select="id,patient_name,doctor", order="id.desc", limit="3")
    return {"calls": [{"id": r["id"], "patient": r["patient_name"] or "A patient", "doctor": DOCTOR_NAMES.get(r["doctor"], "")} for r in rows]}


def ring_payload(c):
    who = c.get("patient") or c.get("patient_name") or "A patient"
    return {"t": "call", "id": c["id"], "tag": f"call-{c['id']}", "title": "📹 Incoming video call",
            "body": f"{who} is calling for a video consultation. Tap to answer.", "url": f"/call/answer/{c['id']}",
            "decline": f"/api/call/{c['id']}/decline", "patient": who, "doctor": DOCTOR_NAMES.get(c.get("doctor"), "")}


def stop_owners(cid, body, ttl=60):
    push_to("owners", {"t": "stop", "id": cid, "tag": f"call-{cid}", "title": "AK Healthcare · video call", "body": body, "url": "/recordings"}, ttl)


# ------------------------------------------------------------------ patient side
def booking_call_card(b):
    """The card on a confirmed video booking: no links, no phone numbers, just a Start button at the right time."""
    doc = b["doctor"]
    when = A.fmt_dt(b["starts_at"])
    opens, closes = call_window(b)
    n = A.now()
    script = ""
    if booking_done(b["id"]):
        action = '<p class="muted sm">Your consultation is complete. To talk to the doctor again, please book a new video call.</p><div class="row"><a class="btn ghost" href="/telehealth">Book another video call</a></div>'
    elif n < opens:
        action = f'<div class="row"><button class="btn" type="button" disabled>Start video call</button></div><p class="muted sm">The button turns on at {hhmm(opens)} on the day, 10 minutes before your time. We will also remind you.</p>'
        wait = (opens - n).total_seconds()
        if wait < 6 * 3600:
            script = f"<script>setTimeout(function(){{location.reload();}},{int(wait * 1000) + 1500});</script>"
    elif n <= closes:
        action = f'<div class="row"><a class="btn" href="/call/{b["id"]}">📹 Start video call</a></div><p class="muted sm">{esc(doc)} will be called inside this app.</p>'
    else:
        action = '<p class="muted sm">This call time has passed. To talk to the doctor, please book a new video call.</p><div class="row"><a class="btn ghost" href="/telehealth">Book another video call</a></div>'
    card = (f'<div class="card"><h3>Your video call is confirmed</h3><p class="muted sm">{esc(doc)} · {when}. At your time, tap Start video call. '
            'The doctor is called inside this app, so keep it open. Allow the camera and microphone when asked.</p>'
            f'{action}<div class="muted sm">This consultation is recorded for your medical record.</div></div>')
    if not booking_done(b["id"]) and n <= closes:
        card += push_card("Get a reminder", "We remind you 10 minutes before and at the time of your call.")
        script += push_script()
    return card, script


CALL_CSS = """<style>.callv{position:relative;background:#111;border-radius:20px;overflow:hidden;aspect-ratio:3/4;max-height:68vh;width:100%}
.callv #rv{width:100%;height:100%;object-fit:cover;display:block}.callv #lv{position:absolute;right:10px;bottom:10px;width:30%;max-width:160px;border-radius:12px;border:2px solid #fff;object-fit:cover;transform:scaleX(-1);background:#333}
.callv .wait{position:absolute;inset:0;display:grid;place-items:center;color:#fff;font:700 18px var(--display);text-align:center;padding:20px}
.recdot{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;color:#B3261E}.recdot::before{content:"";width:9px;height:9px;border-radius:50%;background:#E53935;animation:akp 1.2s infinite}
@keyframes akp{50%{opacity:.3}}@media (min-width:700px){.callv{aspect-ratio:16/10}}</style>"""

PATIENT_JS = r"""<script>(function(){
var BID=__BID__,ICE=__ICE__,DOC=__DOC__,st=document.getElementById('st'),go=document.getElementById('go'),endb=document.getElementById('end'),rv=document.getElementById('rv'),lv=document.getElementById('lv'),wt=document.getElementById('wait');
var local=null,pc=null,cid=null,ver=0,phase='idle',ctx=null,rb=null;
var ERR={early:'It is too early. The call opens 10 minutes before your time.',late:'This call time has passed.',done:'Your consultation is already complete.',notconfirmed:'This booking is not confirmed.',notfound:'Booking not found.',signin:'Please sign in again.',network:'No internet connection. Please try again.'};
function say(t){st.textContent=t;wt.textContent=phase==='live'?'':t;wt.hidden=phase==='live';}
function post(u,b){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(b||{})}).then(function(r){return r.json();});}
function ringback(on){if(rb){clearInterval(rb);rb=null;}if(!on)return;function beep(){try{ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();var t=ctx.currentTime,o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=425;g.gain.value=.05;o.connect(g);g.connect(ctx.destination);o.start(t);o.stop(t+1.1);}catch(e){}}beep();rb=setInterval(beep,3000);}
function gather(p){return new Promise(function(res){if(p.iceGatheringState==='complete')return res();var t=setTimeout(res,4000);p.addEventListener('icegatheringstatechange',function(){if(p.iceGatheringState==='complete'){clearTimeout(t);res();}});});}
function stopMedia(){if(pc){try{pc.close();}catch(e){}pc=null;}if(local){local.getTracks().forEach(function(t){t.stop();});local=null;}lv.srcObject=null;rv.srcObject=null;}
function newPc(){if(pc){try{pc.close();}catch(e){}}pc=new RTCPeerConnection({iceServers:ICE});local.getTracks().forEach(function(t){pc.addTrack(t,local);});
pc.ontrack=function(e){if(rv.srcObject!==e.streams[0]){rv.srcObject=e.streams[0];rv.play&&rv.play().catch(function(){});}};
var me=pc;pc.onconnectionstatechange=function(){if(me!==pc)return;var s=pc.connectionState;if(s==='connected'){phase='live';say('Connected with '+DOC);}else if(s==='failed'&&phase!=='over'){phase='connecting';say('Reconnecting…');post('/api/call/'+cid+'/reset');}};return pc;}
function answerOffer(j){phase='connecting';say('Connecting…');var p=newPc(),v=j.ver;ver=v;
p.setRemoteDescription({type:'offer',sdp:j.offer}).then(function(){return p.createAnswer();}).then(function(a){return p.setLocalDescription(a);}).then(function(){return gather(p);}).then(function(){return post('/api/call/'+cid+'/answer-sdp',{sdp:p.localDescription.sdp,ver:v});}).catch(function(){say('Could not connect. Trying again…');ver=0;});}
function poll(){if(!cid||phase==='over')return;var id=cid;fetch('/api/call/'+id+'/poll',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){if(id!==cid)return;
if(j.status==='ringing'){say('Ringing '+DOC+'…');}
else if(j.status==='active'){ringback(false);if(j.offer&&j.ver!==ver){answerOffer(j);}else if(phase==='ringing'){phase='connecting';say('Connecting…');}}
else if(j.status){finish(j.status,j.final);return;}
setTimeout(poll,phase==='live'?3000:1200);}).catch(function(){setTimeout(poll,3000);});}
function finish(s,fin){var id=cid;phase='over';ringback(false);stopMedia();endb.hidden=true;cid=null;
if(s==='missed'&&id){post('/api/call/'+id+'/missed');}
if(s==='ended'&&fin){say('The consultation has ended. Thank you.');go.hidden=true;setTimeout(function(){location.href='/booking/'+BID;},4000);return;}
var m={missed:DOC+' could not answer. Please try again in a minute.',declined:DOC+' is busy right now. Please try again in a few minutes.',cancelled:'Call cancelled.',ended:'The call ended.',me:'You ended the call.'}[s]||'The call ended.';
say(m);go.hidden=false;go.disabled=false;go.textContent='📹 Call again';}
go.onclick=function(){go.disabled=true;phase='starting';say('Starting your camera…');
navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:640},height:{ideal:480}},audio:{echoCancellation:true,noiseSuppression:true}}).then(function(s){local=s;lv.srcObject=s;return post('/api/call/start',{booking:BID});}).then(function(j){
if(j.error){stopMedia();phase='idle';go.disabled=false;say(ERR[j.error]||'Could not start the call. Please try again.');return;}
cid=j.id;ver=0;go.hidden=true;endb.hidden=false;
if(j.status==='active'){phase='connecting';say('Reconnecting…');post('/api/call/'+cid+'/reset');}else{phase='ringing';ringback(true);say('Ringing '+DOC+'…');}poll();
}).catch(function(){stopMedia();phase='idle';go.disabled=false;say('Please allow the camera and microphone, then tap Start again.');});};
endb.onclick=function(){if(cid){post('/api/call/'+cid+'/end');}finish('me');};
window.addEventListener('pagehide',function(){if(cid&&phase==='ringing'&&navigator.sendBeacon){navigator.sendBeacon('/api/call/'+cid+'/end');}});
})();</script>"""


@app.get("/call/<int:bid>")
@A.authed
def patient_call(bid):
    b = A.own_booking(bid)
    if not b or b["kind"] != "video" or b["status"] != "confirmed":
        return A.go("/visits", "This video call is not available.", True)
    opens, closes = call_window(b)
    n = A.now()
    if n < opens or n > closes or booking_done(bid):
        return A.go(f"/booking/{bid}")
    doc = b["doctor"]
    body = (CALL_CSS
            + f'<div class="callv"><video id="rv" playsinline autoplay></video><video id="lv" playsinline autoplay muted></video><div class="wait" id="wait">Video call with {esc(doc)}</div></div>'
            + f'<div class="card"><div class="lbl">Video consultation · {A.fmt_dt(b["starts_at"])}</div><h2>{esc(doc)}</h2>'
            '<div id="st" class="muted">Tap Start to call the doctor.</div>'
            '<div class="row"><button class="btn" id="go" type="button">📹 Start video call</button><button class="btn emergency" id="end" type="button" hidden>End call</button></div>'
            '<div class="muted sm">This consultation is recorded for your medical record. For an emergency call 112.</div></div>')
    js = PATIENT_JS.replace("__BID__", str(int(bid))).replace("__ICE__", ice_servers()).replace("__DOC__", json.dumps(doc))
    return A.page(body, "/visits", True, js)


@app.post("/api/call/start")
@api
def api_call_start():
    d = request.get_json(silent=True) or {}
    try:
        bid = int(d.get("booking"))
    except (TypeError, ValueError):
        raise A.Fail("Bad booking")
    res = rpc("call_start", p_booking=bid, p_consent=True)  # the recording notice is shown on the call screen
    if res.get("status") == "ringing":
        info = rpc("call_poll", p_call=res["id"])
        push_to("owners", ring_payload(info), ttl=60)
    return res


@app.get("/api/call/<int:cid>/poll")
@api
def api_call_poll(cid):
    return rpc("call_poll", p_call=cid)


@app.post("/api/call/<int:cid>/answer-sdp")
@api
def api_call_answer_sdp(cid):
    d = request.get_json(silent=True) or {}
    return {"ok": rpc("call_answer_sdp", p_call=cid, p_sdp=str(d.get("sdp", ""))[:20000], p_ver=int(d.get("ver") or 0))}


@app.post("/api/call/<int:cid>/reset")
@api
def api_call_reset(cid):
    return {"ok": rpc("call_reset", p_call=cid)}


@app.post("/api/call/<int:cid>/end")
@api
def api_call_end(cid):
    info = rpc("call_poll", p_call=cid)
    res = rpc("call_end", p_call=cid)
    if info.get("status") == "ringing":
        stop_owners(cid, f"Call from {info.get('patient') or 'a patient'} was cancelled.")
    return res


@app.post("/api/call/<int:cid>/missed")
@api
def api_call_missed(cid):
    info = rpc("call_poll", p_call=cid)
    if info.get("status") == "missed":
        stop_owners(cid, f"Missed video call from {info.get('patient') or 'a patient'}. Ask them to call again within their booked time.", ttl=86400)
    return {"ok": True}


# ------------------------------------------------------------------ doctor (owner) side
DOCTOR_JS = r"""<script>(function(){
var CID=__CID__,ICE=__ICE__,st=document.getElementById('st'),endb=document.getElementById('end'),rv=document.getElementById('rv'),lv=document.getElementById('lv'),wt=document.getElementById('wait'),recEl=document.getElementById('rec');
var local=null,pc=null,myVer=0,applied=0,offering=false,phase='connecting',rec=null,recStart=0,seq=0,sess=Date.now().toString(36),bytes=0,uploads=Promise.resolve(),cv=null,cx=null,drawT=null,actx=null,dest=null,remSrc=null,mime='',saving=false;
function say(t){st.textContent=t;wt.textContent=phase==='live'?'':t;wt.hidden=phase==='live';}
function post(u,b){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(b||{})}).then(function(r){return r.json();});}
function gather(p){return new Promise(function(res){if(p.iceGatheringState==='complete')return res();var t=setTimeout(res,4000);p.addEventListener('icegatheringstatechange',function(){if(p.iceGatheringState==='complete'){clearTimeout(t);res();}});});}
function hookAudio(s){if(!actx||!dest||!s||!s.getAudioTracks().length)return;try{if(remSrc)remSrc.disconnect();remSrc=actx.createMediaStreamSource(s);remSrc.connect(dest);}catch(e){}}
function newPc(){if(pc){try{pc.close();}catch(e){}}pc=new RTCPeerConnection({iceServers:ICE});local.getTracks().forEach(function(t){pc.addTrack(t,local);});
pc.ontrack=function(e){if(rv.srcObject!==e.streams[0]){rv.srcObject=e.streams[0];rv.play&&rv.play().catch(function(){});hookAudio(e.streams[0]);}};
var me=pc;pc.onconnectionstatechange=function(){if(me!==pc)return;var s=pc.connectionState;if(s==='connected'){phase='live';say('Connected');startRec();}else if(s==='failed'&&phase!=='over'){phase='connecting';say('Connection lost. Reconnecting…');offer();}};}
function offer(){if(offering)return;offering=true;newPc();var p=pc;p.createOffer().then(function(o){return p.setLocalDescription(o);}).then(function(){return gather(p);}).then(function(){return post('/api/call/'+CID+'/offer',{sdp:p.localDescription.sdp});}).then(function(j){myVer=j.ver||0;offering=false;}).catch(function(){offering=false;say('Could not start the call. Retrying…');setTimeout(offer,3000);});}
function poll(){if(phase==='over')return;fetch('/api/call/'+CID+'/poll',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){
if(j.status&&j.status!=='active'){finish('The patient ended the call.');return;}
if(!j.offer&&myVer&&j.ver!==myVer&&!offering){phase='connecting';say('The patient is reconnecting…');offer();}
else if(j.answer&&j.ver===myVer&&applied!==myVer&&pc){applied=myVer;pc.setRemoteDescription({type:'answer',sdp:j.answer}).catch(function(){});}
setTimeout(poll,phase==='live'?3000:1000);}).catch(function(){setTimeout(poll,3000);});}
function cover(v,x,y,w,h){if(!v.videoWidth)return;var r=Math.max(w/v.videoWidth,h/v.videoHeight),sw=w/r,sh=h/r;cx.drawImage(v,(v.videoWidth-sw)/2,(v.videoHeight-sh)/2,sw,sh,x,y,w,h);}
function draw(){cx.fillStyle='#111';cx.fillRect(0,0,640,360);cover(rv,0,0,400,360);cover(lv,404,0,236,360);cx.fillStyle='rgba(0,0,0,.55)';cx.fillRect(0,336,640,24);cx.fillStyle='#fff';cx.font='12px sans-serif';cx.fillText('AK Healthcare · '+new Date().toLocaleString(),8,352);}
function upload(blob,n,tries){var t=(mime||'video/webm').split(';')[0];return fetch('/api/call/'+CID+'/rec?s='+sess+'&n='+n+'&secs='+Math.round((Date.now()-recStart)/1000)+'&b='+bytes,{method:'POST',headers:{'Content-Type':t},body:blob}).then(function(r){if(!r.ok)throw 0;}).catch(function(){tries=(tries||0)+1;if(tries<4){return new Promise(function(res){setTimeout(res,2000*tries);}).then(function(){return upload(blob,n,tries);});}});}
function startRec(){if(rec||!window.MediaRecorder)return;try{
actx=new (window.AudioContext||window.webkitAudioContext)();dest=actx.createMediaStreamDestination();actx.createMediaStreamSource(local).connect(dest);hookAudio(rv.srcObject);
cv=document.createElement('canvas');cv.width=640;cv.height=360;cx=cv.getContext('2d');draw();drawT=setInterval(draw,100);
var ms=new MediaStream(cv.captureStream(10).getVideoTracks().concat(dest.stream.getAudioTracks()));
var ts=['video/webm;codecs=vp8,opus','video/webm','video/mp4;codecs=avc1,mp4a','video/mp4'];mime='';for(var i=0;i<ts.length;i++){if(MediaRecorder.isTypeSupported(ts[i])){mime=ts[i];break;}}
rec=new MediaRecorder(ms,mime?{mimeType:mime,videoBitsPerSecond:350000,audioBitsPerSecond:32000}:{});mime=rec.mimeType||mime||'video/webm';
rec.ondataavailable=function(e){if(e.data&&e.data.size){var n=seq++,blob=e.data;bytes+=blob.size;uploads=uploads.then(function(){return upload(blob,n);});}};
rec.start(10000);recStart=Date.now();recEl.hidden=false;}catch(e){recEl.hidden=false;recEl.textContent='This browser cannot record. Use Chrome on Android or a computer.';}}
function stopRec(){return new Promise(function(res){if(!rec||rec.state==='inactive')return res();rec.onstop=function(){setTimeout(function(){uploads.then(res,res);},100);};try{rec.stop();}catch(e){res();}}).then(function(){if(drawT)clearInterval(drawT);});}
function finish(msg){if(phase==='over')return;phase='over';endb.hidden=true;saving=true;say(msg+(rec?' Saving the recording…':''));
stopRec().then(function(){saving=false;if(pc){try{pc.close();}catch(e){}}if(local){local.getTracks().forEach(function(t){t.stop();});}st.textContent=msg+(rec?' The recording is saved.':'');wt.hidden=true;document.getElementById('after').hidden=false;});}
endb.onclick=function(){if(!confirm('End this consultation? The patient will not be able to call again for this booking.'))return;post('/api/call/'+CID+'/end');finish('You ended the consultation.');};
window.addEventListener('beforeunload',function(e){if(rec&&(phase!=='over'||saving)){e.preventDefault();e.returnValue='The recording is still saving.';}});
say('Starting your camera…');
navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:640},height:{ideal:480}},audio:{echoCancellation:true,noiseSuppression:true}}).then(function(s){local=s;lv.srcObject=s;say('Connecting to the patient…');offer();poll();}).catch(function(){say('Please allow the camera and microphone, then reload this page.');});
})();</script>"""


@app.get("/call/answer/<int:cid>")
@A.authed
def doctor_call(cid):
    if not is_owner():
        return A.go("/", "Only the clinic owners can answer video calls.", True)
    res = rpc("call_answer", p_call=cid)
    if res.get("error"):
        msg = {"taken": "This call was already answered on another phone.", "gone": "This call has ended or was missed.",
               "notfound": "Call not found."}.get(res["error"], "This call is not available.")
        return A.page(f'<div class="card"><h2>Video call</h2><p class="muted">{esc(msg)}</p><div class="row"><a class="btn" href="/recordings">Video calls and recordings</a></div></div>', None, True)
    info = rpc("call_poll", p_call=cid)
    stop_owners(cid, f"Call with {info.get('patient') or 'a patient'} was answered.")
    who = info.get("patient") or "Patient"
    body = (CALL_CSS
            + f'<div class="callv"><video id="rv" playsinline autoplay></video><video id="lv" playsinline autoplay muted></video><div class="wait" id="wait">Connecting to {esc(who)}…</div></div>'
            + f'<div class="card"><div class="between"><div><div class="lbl">Video consultation · {esc(DOCTOR_NAMES.get(info.get("doctor"), ""))}</div><h2>{esc(who)}</h2></div>'
            '<span class="recdot" id="rec" hidden>Recording</span></div><div id="st" class="muted"></div>'
            '<div class="row"><button class="btn emergency" id="end" type="button">End consultation</button></div>'
            '<div class="row" id="after" hidden><a class="btn" href="/recordings">See recordings</a><a class="btn ghost" href="/manage">Bookings</a></div></div>')
    js = DOCTOR_JS.replace("__CID__", str(int(cid))).replace("__ICE__", ice_servers())
    return A.page(body, None, True, js)


@app.post("/api/call/<int:cid>/offer")
@api
def api_call_offer(cid):
    if not is_owner():
        raise A.Fail("Not allowed", 403)
    d = request.get_json(silent=True) or {}
    return {"ver": rpc("call_offer", p_call=cid, p_sdp=str(d.get("sdp", ""))[:20000])}


@app.post("/api/call/<int:cid>/decline")
@api
def api_call_decline(cid):
    if not is_owner():
        raise A.Fail("Not allowed", 403)
    info = rpc("call_poll", p_call=cid)
    if info.get("status") == "ringing":
        rpc("call_end", p_call=cid)
        stop_owners(cid, f"Call from {info.get('patient') or 'a patient'} was declined.")
    return {"ok": True}


@app.post("/api/call/<int:cid>/rec")
@api
def api_call_rec(cid):
    if not is_owner():
        raise A.Fail("Not allowed", 403)
    sess = re.sub(r"[^a-z0-9]", "", request.args.get("s", ""))[:16] or "x"
    try:
        n, secs, total = int(request.args.get("n", "0")), int(request.args.get("secs", "0")), int(request.args.get("b", "0"))
    except ValueError:
        raise A.Fail("Bad recording part")
    ctype = (request.headers.get("Content-Type") or "video/webm").split(";")[0].strip()
    ctype = ctype if ctype in REC_TYPES else "video/webm"
    data = request.get_data(cache=False)
    if not data or len(data) > 4_000_000:
        raise A.Fail("Bad recording part", 413)
    path = f"{int(cid)}/{sess}-{n:05d}.{'mp4' if 'mp4' in ctype else 'webm'}"
    r = A.http("POST", f"/storage/v1/object/call-recordings/{path}", g.user["token"], data=data, headers={"Content-Type": ctype})
    if r.status_code not in (200, 201, 409):
        raise A.Fail(A.err_msg(r), 502)
    rpc("call_rec", p_call=cid, p_mime=ctype, p_chunks=n + 1, p_bytes=total, p_secs=secs)
    return {"ok": True}


# ------------------------------------------------------------------ recordings (owners only)
def size_text(n):
    n = int(n or 0)
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(n, 0) // 1024} KB"


def dur_text(s):
    s = int(s or 0)
    return f"{s // 60} min {s % 60:02d} s"


CALL_STATUS = {"ringing": ("Ringing", "warn"), "active": ("In call", "good"), "ended": ("Completed", "good"),
               "missed": ("Missed", "bad"), "declined": ("Declined", "bad"), "cancelled": ("Cancelled by patient", "")}


def owner_panel():
    """Shown on the staff Bookings page for owners."""
    return (push_card("Video call alerts", "Turn this on, on every phone you use, so the phone rings when a patient starts a video call.")
            + '<div class="card"><h3>Video calls</h3><div class="muted sm">At the booked time the patient calls you inside the app and your phone rings. '
            'Every call is recorded automatically. Only the two owner accounts can watch or delete recordings.</div>'
            '<div class="row"><a class="btn" href="/recordings">Calls and recordings</a></div></div>')


@app.get("/recordings")
@A.authed
def recordings_page():
    if not is_owner():
        return A.go("/", "That page is for the clinic owners only.", True)
    rows = A.db_get("calls", select="id,booking_id,patient_name,doctor,status,final,created_at,answered_at,ended_at,rec_chunks,rec_bytes,rec_secs",
                    order="id.desc", limit="200")
    used = sum(int(r.get("rec_bytes") or 0) for r in rows)
    items = ""
    for r in rows:
        label, cls = CALL_STATUS.get(r["status"], (r["status"], ""))
        rec = (f'<a class="btn sm" href="/recordings/{r["id"]}">▶ Watch ({dur_text(r["rec_secs"])}, {size_text(r["rec_bytes"])})</a>'
               if r.get("rec_chunks") else '<span class="muted sm">No recording</span>')
        items += (f'<div class="card"><div class="between"><div><b>{esc(r.get("patient_name") or "Patient")}</b>'
                  f'<div class="muted sm">{A.fmt_dt(r["created_at"])} · {esc(DOCTOR_NAMES.get(r["doctor"], ""))}</div></div>'
                  f'<span class="chip {cls}">{label}</span></div><div class="row">{rec}</div></div>')
    body = ('<h2>Video calls and recordings</h2>'
            f'<p class="muted sm">Only the two owner accounts can see this page. Recordings are kept until you delete them. '
            f'Storage used: <b>{size_text(used)}</b> of about {size_text(FREE_STORAGE)} on the free plan.</p>'
            + push_card("Video call alerts", "Turn this on, on every phone you use, so the phone rings when a patient starts a video call.")
            + (items or '<div class="card"><p class="muted">No video calls yet.</p></div>'))
    return A.page(body, None, True, push_script())


def recording_paths(cid):
    r = A.http("POST", "/storage/v1/object/list/call-recordings", g.user["token"],
               data=json.dumps({"prefix": str(int(cid)), "limit": 1000, "offset": 0, "sortBy": {"column": "name", "order": "asc"}}))
    if not r.ok:
        raise A.Fail(A.err_msg(r), r.status_code)
    names = sorted(o["name"] for o in r.json() if o.get("id") and not o["name"].startswith("."))
    return [f"{int(cid)}/{nm}" for nm in names]


PLAYER_JS = r"""<script>(function(){var P=__PARTS__,MIME=__MIME__,box=document.getElementById('parts');
P.forEach(function(urls,i){var d=document.createElement('div');d.className='card';d.innerHTML='<div class="lbl"></div><video controls playsinline style="width:100%;border-radius:12px;background:#111"></video><div class="row"><a class="btn ghost sm" download>Download</a></div><div class="muted sm"></div>';
d.querySelector('.lbl').textContent=P.length>1?'Part '+(i+1):'Recording';box.appendChild(d);var v=d.querySelector('video'),a=d.querySelector('a'),m=d.querySelector('.muted');a.hidden=true;
var bufs=[],k=0;function next(){if(k>=urls.length){var b=new Blob(bufs,{type:MIME}),u=URL.createObjectURL(b);v.src=u;a.href=u;a.download='consultation-__CID__'+(P.length>1?'-part'+(i+1):'')+(MIME.indexOf('mp4')>-1?'.mp4':'.webm');a.hidden=false;m.textContent='';return;}
m.textContent='Loading… '+Math.round(100*k/urls.length)+'%';fetch(urls[k]).then(function(r){if(!r.ok)throw 0;return r.arrayBuffer();}).then(function(x){bufs.push(x);k++;next();}).catch(function(){m.textContent='Could not load part of the recording. Reload the page to try again.';});}next();});})();</script>"""


@app.get("/recordings/<int:cid>")
@A.authed
def recording_page(cid):
    if not is_owner():
        return A.go("/", "That page is for the clinic owners only.", True)
    rows = A.db_get("calls", id=f"eq.{int(cid)}")
    if not rows:
        return A.go("/recordings", "Recording not found.", True)
    c = rows[0]
    paths = recording_paths(cid)
    parts = {}
    if paths:
        r = A.http("POST", "/storage/v1/object/sign/call-recordings", g.user["token"], data=json.dumps({"expiresIn": 3600, "paths": paths}))
        if not r.ok:
            raise A.Fail(A.err_msg(r), r.status_code)
        for p, s in zip(paths, r.json()):
            u = s.get("signedURL") or s.get("signedUrl") or ""
            if u:
                parts.setdefault(p.split("/")[1].split("-")[0], []).append(A.SB_URL + "/storage/v1" + u if u.startswith("/") else u)
    head = (f'<h2>{esc(c.get("patient_name") or "Patient")}</h2><p class="muted sm">{A.fmt_dt(c["created_at"])} · {esc(DOCTOR_NAMES.get(c["doctor"], ""))} · '
            f'{dur_text(c.get("rec_secs"))} · {size_text(c.get("rec_bytes"))}</p><div id="parts"></div>')
    delete = (f'<form method="post" action="/recordings/{int(cid)}/delete" class="card form" onsubmit="return confirm(\'Delete this recording for ever? This cannot be undone.\')">'
              '<h3>Delete recording</h3><div class="muted sm">Only an owner can delete it. It cannot be recovered afterwards.</div><button class="btn emergency">Delete recording</button></form>')
    if not parts:
        return A.page(head + '<div class="card"><p class="muted">There is no recording for this call.</p></div><a class="btn ghost" href="/recordings">Back</a>', None, True)
    js = (PLAYER_JS.replace("__PARTS__", json.dumps([parts[k] for k in sorted(parts)])).replace("__MIME__", json.dumps(c.get("rec_mime") or "video/webm"))
          .replace("__CID__", str(int(cid))))
    return A.page(head + delete + '<a class="btn ghost" href="/recordings">Back</a>', None, True, js)


@app.post("/recordings/<int:cid>/delete")
@A.authed
def recording_delete(cid):
    if not is_owner():
        return A.go("/", "That page is for the clinic owners only.", True)
    paths = recording_paths(cid)
    if paths:
        r = A.http("DELETE", "/storage/v1/object/call-recordings", g.user["token"], data=json.dumps({"prefixes": paths}))
        if not r.ok:
            raise A.Fail(A.err_msg(r), r.status_code)
    rpc("call_rec_deleted", p_call=cid)
    return A.go("/recordings", "Recording deleted.")


# ------------------------------------------------------------------ reminders (called every minute by Supabase pg_cron)
@app.get("/api/cron/reminders")
def cron_reminders():
    if not CRON_SECRET or not hmac.compare_digest(request.headers.get("x-cron-key", ""), CRON_SECRET):
        return jresp({"error": "forbidden"}, 403)
    r = A.http("POST", "/rest/v1/rpc/due_reminders", None, data=json.dumps({"p_secret": server_secret()}))
    if not r.ok:
        return jresp({"error": A.err_msg(r)}, 502)
    sent = 0
    for it in r.json():
        doc, who, at = it.get("doctor") or "the doctor", it.get("patient") or "A patient", hhmm(A.parse_ts(it["starts_at"]))
        if it["kind"] == "now":
            mine = {"t": "remind", "tag": f"remind-{it['booking']}", "title": "📹 Time for your video call",
                    "body": f"Tap to start your video call with {doc}.", "url": f"/call/{it['booking']}"}
            theirs = {"t": "remind", "tag": f"remind-{it['booking']}", "title": "📹 Video consultation now",
                      "body": f"{who} will call you in the app now ({at}). Keep AK Healthcare open.", "url": "/recordings"}
        else:
            mine = {"t": "remind", "tag": f"remind-{it['booking']}", "title": "Video call in 10 minutes",
                    "body": f"Your video call with {doc} is at {at}. Open AK Healthcare to start it.", "url": f"/booking/{it['booking']}"}
            theirs = {"t": "remind", "tag": f"remind-{it['booking']}", "title": "Video consultation at " + at,
                      "body": f"{who} has a video call with {doc} at {at}.", "url": "/manage"}
        sent += push_to(it["user"], mine, ttl=900) + push_to("owners", theirs, ttl=900)
    return jresp({"due": len(r.json()), "sent": sent})
