"""In-app video calls for AK Healthcare.

How it works:
- At the booked time the patient taps "Start video call" in the app. The doctor is taken from the booking;
  the patient never chooses a doctor and never sees a phone number or a reusable link.
- Every owner account's phone "ring": a web push notification (sound + vibration) and, when the app is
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


KEEP = None  # ak_notif: keeps a copy of a patient's message in My notifications (even when no phone gets it)


def push_to(who, data, ttl=60):
    """Send a notification to 'owners' or to one user id. Returns how many devices accepted it."""
    if KEEP:
        KEEP(who, data)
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


def booking_answered(bid):
    """A doctor answered a call for this booking (the consultation happened, even if nobody pressed End)."""
    return bool(A.db_get("calls", booking_id=f"eq.{int(bid)}", answered_at="not.is.null", select="id", limit="1"))


CF_TURN_URL = "https://rtc.live.cloudflare.com/v1/turn/keys/{}/credentials/generate-ice-servers"
CF_TURN_TTL = 3 * 3600  # each set of relay passwords works for 3 hours …
_CF_ICE = {}            # … and one set is reused for 1 hour, so a call never starts with a nearly expired one


def cloudflare_ice():
    """Relay (TURN) servers from Cloudflare, so calls connect on mobile networks that block direct connections.
    Needs CF_TURN_KEY_ID and CF_TURN_API_TOKEN on Vercel; the API token never reaches the browser."""
    kid, tok = os.environ.get("CF_TURN_KEY_ID", "").strip(), os.environ.get("CF_TURN_API_TOKEN", "").strip()
    if not (kid and tok):
        return []
    hit = _CF_ICE.get("v")
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        r = requests.post(CF_TURN_URL.format(kid), headers={"Authorization": f"Bearer {tok}"}, json={"ttl": CF_TURN_TTL}, timeout=(4, 6))
        ice = r.json().get("iceServers") if r.ok else None
    except (requests.RequestException, ValueError):
        ice = None
    out = []
    for s in ([ice] if isinstance(ice, dict) else ice or []):
        urls = s.get("urls") if isinstance(s, dict) else None
        urls = [urls] if isinstance(urls, str) else [u for u in (urls or []) if isinstance(u, str)]
        urls = [u for u in urls if not re.search(r":53(\?|$)", u)]  # browsers block port 53, which only slows the call setup
        if urls:
            out.append({k: v for k, v in s.items() if k in ("username", "credential")} | {"urls": urls})
    if out:
        _CF_ICE["v"] = (time.time() + 3600, out)
    return out


def ice_servers():
    servers = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}]
    servers += cloudflare_ice()
    turn = [u.strip() for u in os.environ.get("TURN_URLS", "").split(",") if u.strip()]
    if turn:
        servers.append({"urls": turn, "username": os.environ.get("TURN_USERNAME", ""), "credential": os.environ.get("TURN_CREDENTIAL", "")})
    return json.dumps(servers)


@app.get("/api/call/relay-status")
@A.authed
def relay_status():
    """Owners only: is the relay for mobile networks working? (no passwords are shown)"""
    if (g.user.get("email") or "").lower() not in A.OWNER_EMAILS:
        return jresp({"error": "not allowed"}, 403)
    ice = json.loads(ice_servers())
    relays = [u for s in ice for u in s["urls"] if u.startswith(("turn:", "turns:"))]
    return jresp({"relay": bool(relays), "cloudflare_keys_set": bool(os.environ.get("CF_TURN_KEY_ID") and os.environ.get("CF_TURN_API_TOKEN")),
                  "relay_addresses": relays})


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
var o={body:d.body||'',tag:d.tag||'ak',icon:'/icon-192.png',badge:'/icon-192.png',data:{url:d.url||'/',decline:d.decline||'',dose:d.dose||null},renotify:true};
if(d.t==='call'){o.requireInteraction=true;o.vibrate=[900,400,900,400,900,400,900,400,900,400,900];o.actions=[{action:'answer',title:'Answer'},{action:'decline',title:'Decline'}];}
else if(d.t==='dose'){o.requireInteraction=true;o.vibrate=[700,250,700,250,700,250,700,250,700,250,700];if(d.dose)o.actions=[{action:'taken',title:'✓ Taken'},{action:'open',title:'🔊 Open'}];}
else if(d.t==='stop'){o.silent=true;o.renotify=false;}
else{o.vibrate=[300,150,300];}
e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){cs.forEach(function(c){c.postMessage(d);});return self.registration.showNotification(d.title||'AK Healthcare',o);}));});
self.addEventListener('notificationclick',function(e){var n=e.notification,d=n.data||{};n.close();
if(e.action==='decline'&&d.decline){e.waitUntil(fetch(d.decline,{method:'POST',credentials:'include'}).catch(function(){}));return;}
if(e.action==='taken'&&d.dose){e.waitUntil(fetch('/api/dose/taken',{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(d.dose)})
.then(function(r){return self.registration.showNotification(r.ok?'✓ Marked as taken':'Could not mark it. Open the app.',{body:r.ok?'Well done. · बहुत अच्छे।':'',tag:'dose-ok',icon:'/icon-192.png',silent:true});}).catch(function(){}));return;}
var u=d.url||'/meds';
e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(function(cs){for(var i=0;i<cs.length;i++){var c=cs[i];if('focus' in c){return c.focus().then(function(w){return w.navigate?w.navigate(u):self.clients.openWindow(u);});}}return self.clients.openWindow(u);}));});
"""

# ------------------------------------------------------------------ ringing screen for owners (on every page while signed in)
RING_JS = r"""<style>.ring{position:fixed;inset:0;z-index:2000;background:rgba(20,10,10,.82);display:grid;place-items:center;padding:16px}
.ringbox{background:#fff;border-radius:26px;padding:26px 22px;max-width:360px;width:100%;text-align:center;display:flex;flex-direction:column;gap:8px;box-shadow:0 20px 60px rgba(0,0,0,.4)}
.ringav{font-size:46px;animation:akp 1s ease-in-out infinite}@keyframes akp{50%{transform:scale(1.15)}}
.ringbtns{display:flex;justify-content:center;gap:22px;margin-top:12px}.ringbtns .btn{min-width:120px}</style>
<script>(function(){var ov=null,ctx=null,tm=null,cur=null,to=null;
function tone(){try{ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();if(ctx.resume)ctx.resume();var t=ctx.currentTime;
[0,.45].forEach(function(o){[440,480].forEach(function(f){var s=ctx.createOscillator(),g=ctx.createGain();s.frequency.value=f;g.gain.setValueAtTime(.0001,t+o);g.gain.exponentialRampToValueAtTime(.18,t+o+.03);g.gain.setValueAtTime(.18,t+o+.36);g.gain.exponentialRampToValueAtTime(.0001,t+o+.4);s.connect(g);g.connect(ctx.destination);s.start(t+o);s.stop(t+o+.42);});});}catch(e){}
if(navigator.vibrate)navigator.vibrate([800,300,800]);}
function hide(){if(tm){clearInterval(tm);tm=null;}if(to){clearTimeout(to);to=null;}if(ov){ov.remove();ov=null;}cur=null;if(navigator.vibrate)navigator.vibrate(0);}
function show(d){if(location.pathname.indexOf('/call/')===0||cur===d.id)return;hide();cur=d.id;ov=document.createElement('div');ov.className='ring';
ov.innerHTML='<div class="ringbox"><div class="ringav">📹</div><div class="lbl"></div><h2></h2><div class="muted sm"></div><div class="ringbtns"><button class="btn emergency" type="button">Decline</button><a class="btn" style="background:#2E7D32">Answer</a></div></div>';
ov.querySelector('.lbl').textContent=d.invite?'Join a video call':'📞 Patient calling';ov.querySelector('h2').textContent=d.patient||'A patient';ov.querySelector('.sm').textContent=d.invite?'You are asked to join this consultation':'Video consultation · '+(d.doctor||'');
ov.querySelector('a').href=d.url||('/call/answer/'+d.id);var dec=d.decline||('/api/call/'+d.id+'/decline');
ov.querySelector('button').onclick=function(){fetch(dec,{method:'POST'});hide();};
document.body.appendChild(ov);tone();tm=setInterval(tone,2600);to=setTimeout(hide,90000);}
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){});navigator.serviceWorker.addEventListener('message',function(e){var d=e.data||{};if(d.t==='call')show(d);else if(d.t==='stop'&&cur===d.id)hide();});}
function poll(){if(document.hidden)return;fetch('/api/calls/ringing',{headers:{Accept:'application/json'}}).then(function(r){return r.ok?r.json():null;}).then(function(j){if(!j)return;var c=(j.calls||[])[0];if(c){show(c);}else if(cur){hide();}}).catch(function(){});}
poll();setInterval(poll,5000);document.addEventListener('visibilitychange',poll);})();</script>"""


@app.get("/api/calls/ringing")
@api
def api_calls_ringing():
    out = []
    if is_owner():
        since = (A.now() - timedelta(seconds=90)).isoformat()  # calls ring for about 1 min 30 s
        rows = A.db_get("calls", status="eq.ringing", created_at=f"gte.{since}", select="id,patient_name,doctor", order="id.desc", limit="3")
        out = [{"id": r["id"], "patient": r["patient_name"] or "A patient", "doctor": DOCTOR_NAMES.get(r["doctor"], "")} for r in rows]
    for i in rpc("call_invites"):
        out.append({"id": i["id"], "patient": i.get("patient") or "A patient", "doctor": DOCTOR_NAMES.get(i.get("doctor"), ""),
                    "invite": True, "url": f"/call/join/{i['id']}", "decline": f"/api/call/{i['id']}/guest-decline"})
    return {"calls": out}


def ring_payload(c):
    who = c.get("patient") or c.get("patient_name") or "A patient"
    doc = DOCTOR_NAMES.get(c.get("doctor"), "")
    return {"t": "call", "id": c["id"], "tag": f"call-{c['id']}", "title": f"📹 Patient calling: {who}",
            "body": f"Patient {who} is calling for a video consultation" + (f" with {doc}" if doc else "") + ". Tap to answer.",
            "url": f"/call/answer/{c['id']}",
            "decline": f"/api/call/{c['id']}/decline", "patient": who, "doctor": DOCTOR_NAMES.get(c.get("doctor"), "")}


def stop_owners(cid, body, ttl=60):
    push_to("owners", {"t": "stop", "id": cid, "tag": f"call-{cid}", "title": "AK Healthcare · video call", "body": body, "url": "/recordings"}, ttl)


# ------------------------------------------------------------------ patient side
def booking_call_card(b):
    """The card on a confirmed video booking: no links, no phone numbers, just a Start button at the right time."""
    doc = b["doctor"]
    again = "/telehealth?doc=sid" if "siddharth" in (doc or "").lower() else "/telehealth?doc=anil"
    when = A.fmt_dt(b["starts_at"])
    opens, closes = call_window(b)
    n = A.now()
    script = ""
    top = __import__("ak_vcfix").call_day(b)  # the summary card shows the Start button on the call day
    if booking_done(b["id"]):
        action = f'<p class="muted sm">Your consultation is complete. To talk to the doctor again, please book a new video call.</p><div class="row"><a class="btn ghost" href="{again}">Book another video call</a></div>'
    elif n < opens:
        action = f'<div class="row"><button class="btn" type="button" disabled>Start video call</button></div><p class="muted sm"><span>The button turns on at</span> {hhmm(opens)} <span>on the day, 10 minutes before your time. We will also remind you.</span></p>'
        if top:  # on the call day the button sits at the top of the page, under "Starts in" (owner 2026-12-21, ASK c)
            action = ""
        wait = (opens - n).total_seconds()
        if wait < 6 * 3600:
            script = f"<script>setTimeout(function(){{location.reload();}},{int(wait * 1000) + 1500});</script>"
    elif n <= closes:
        action = "" if top else f'<div class="row"><a class="btn" href="/call/{b["id"]}">📹 Start video call</a></div><p class="muted sm">{esc(doc)} will be called inside this app.</p>'
    else:
        action = f'<p class="muted sm">This call time has passed. To talk to the doctor, please book a new video call.</p><div class="row"><a class="btn ghost" href="{again}">Book another video call</a></div>'
    card = (f'<div class="card"><h3>Your video call is confirmed</h3><p class="muted sm">{esc(doc)} · {when}. At your time, tap Start video call. '
            'The doctor is called inside this app, so keep it open. Allow the camera and microphone when asked.</p>'
            f'{action}<div class="muted sm">This consultation is recorded for your medical record.</div></div>')
    if not booking_done(b["id"]) and n <= closes:
        card += push_card("Get a reminder", "We remind you 10 minutes before and at the time of your call.")
        script += push_script()
    return card, script


CALL_CSS = """<style>.cs{position:fixed;inset:0;z-index:1000;background:#0b0b0d;color:#fff;overflow:hidden}
.cs video{background:#000}.cs #mv{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.cs .top{position:absolute;left:0;right:0;top:0;z-index:3;padding:calc(14px + env(safe-area-inset-top,0px)) 16px 34px;background:linear-gradient(rgba(0,0,0,.7),transparent);display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.cs .nm{font:800 21px/1.2 var(--display)}.cs .sub{font-size:13px;opacity:.88;margin-top:2px}
.cs .tr{display:flex;flex-direction:column;gap:6px;align-items:flex-end;flex:none}
.cs .chip{background:rgba(255,255,255,.22);color:#fff;font-size:14px}.cs .chip.warn{background:#E53935}
.cs .recdot{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700;color:#fff;background:rgba(229,57,53,.9);padding:3px 9px;border-radius:99px}
.cs .recdot::before{content:"";width:8px;height:8px;border-radius:50%;background:#fff;animation:akb 1.2s infinite}@keyframes akb{50%{opacity:.25}}
.cs .tiles{position:absolute;right:12px;top:calc(96px + env(safe-area-inset-top,0px));z-index:3;display:flex;flex-direction:column;gap:8px;width:27vw;max-width:150px}
.cs .tiles video{width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:14px;border:2px solid rgba(255,255,255,.85)}.cs .tiles video.mirror{transform:scaleX(-1)}
.cs .msg{position:absolute;inset:0;z-index:2;display:grid;place-items:center;text-align:center;padding:28px;font:700 21px/1.35 var(--display);background:rgba(0,0,0,.5)}
.cs .msg .btn{font-size:16px}.cs .msg .btn.ghost{background:transparent;color:#fff;border-color:rgba(255,255,255,.6)}
.cs .btn.go{background:#2E7D32;min-height:58px;font-size:18px;padding:12px 28px;box-shadow:0 6px 20px rgba(46,125,50,.45)}
.cs .bar{position:absolute;left:0;right:0;bottom:0;z-index:3;padding:22px 10px calc(20px + env(safe-area-inset-bottom,0px));background:linear-gradient(transparent,rgba(0,0,0,.8));display:flex;justify-content:center;gap:10px}
.cs .bar:not(.on){display:none}
.cs .rb{display:flex;flex-direction:column;align-items:center;gap:5px;background:none;border:0;color:#fff;font:600 11px var(--body);cursor:pointer;min-width:60px;padding:0}
.cs .rb span{width:56px;height:56px;border-radius:50%;background:rgba(255,255,255,.22);display:grid;place-items:center;font-size:23px}
.cs .rb.off span{background:#fff;color:#111}.cs .rb.end span{background:#E53935}.cs .rb.end span i{display:inline-block;transform:rotate(135deg);font-style:normal}
.cs .rb:disabled{opacity:.5}
.cs .tiles{max-height:calc(100% - 250px);overflow-y:auto}.cs .tiles.many{width:21vw;max-width:110px}
.cs .sheet{position:absolute;inset:0;z-index:5;background:rgba(0,0,0,.6);display:flex;align-items:flex-end}
.cs .sheetbox{background:#fff;color:#14202E;border-radius:22px 22px 0 0;padding:20px 16px calc(20px + env(safe-area-inset-bottom,0px));display:flex;flex-direction:column;gap:10px;max-height:70vh;overflow:auto;width:100%}
.cs .sheetbox .btn.ghost{color:#14202E;background:#fff;border:1px solid #D6DEE8;justify-content:flex-start}
.cs #mv.mirror{transform:scaleX(-1)}.cs.pre .tiles,.cs.pre #scr{display:none}
.cs.pre .msg{align-items:end;background:linear-gradient(rgba(0,0,0,0) 35%,rgba(0,0,0,.82));padding-bottom:calc(122px + env(safe-area-inset-bottom,0px));font-size:19px}
.cs .pre-sm{font:500 15px/1.45 var(--body);opacity:.92;margin-top:6px}
.cs .sheetbox.rxbox{max-height:none;height:88vh;padding:10px 10px calc(10px + env(safe-area-inset-bottom,0px));gap:6px}
.cs .rxbar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 4px}.cs .rxbar b{font-size:17px}
.cs .rxbar .btn{flex:none;justify-content:center}
.cs .rxbox iframe{flex:1;width:100%;border:0;border-radius:12px;background:#fff}
.cs .rxnote{position:absolute;left:50%;top:calc(78px + env(safe-area-inset-top,0px));transform:translateX(-50%);z-index:4;border:0;border-radius:999px;
padding:10px 16px;background:#1E9E4A;color:#fff;font:700 15px/1.2 var(--body);box-shadow:0 6px 18px rgba(0,0,0,.35);cursor:pointer;white-space:nowrap}
.cs .rxnote[hidden]{display:none}</style>"""

CALL_JS = r"""<script>(function(){
var C=__CFG__,$=function(i){return document.getElementById(i);};
var mv=$('mv'),lv=$('lv'),tiles=$('tiles'),msg=$('msg'),st=$('st'),tm=$('tm'),recEl=$('rec'),bar=$('bar');
var local=null,camTrack=null,scrTrack=null,cid=C.cid||null,phase='idle',links={},left=null,tick=null,ctx=null,rb=null,offering={},pm=null,pre=false;
var rec=null,recStart=0,seq=0,sess=Date.now().toString(36),bytes=0,uploads=Promise.resolve(),cv=null,cx=null,drawT=null,actx=null,dest=null,srcs={},mime='',saving=false;
var MAIN=C.role==='guest'?'p':'main';
var ERR={early:'It is too early. The call opens 10 minutes before your time.',late:'This call time has passed.',done:'Your consultation is already complete.',notconfirmed:'This booking is not confirmed.',notfound:'Booking not found.',signin:'Please sign in again.',network:'No internet connection. Please try again.'};
function E(s){var d=document.createElement('div');d.textContent=s;return d.innerHTML;}
function say(t){st.textContent=t||'';}
function big(t,btns){if(!t){msg.hidden=true;msg.innerHTML='';return;}msg.hidden=false;msg.innerHTML='<div><div>'+E(t)+'</div>'+(btns||'')+'</div>';}
function row(h){return '<div class="row" style="justify-content:center;margin-top:18px;gap:10px">'+h+'</div>';}
function post(u,b){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(b||{})}).then(function(r){return r.json();});}
function gather(p){return new Promise(function(res){if(p.iceGatheringState==='complete')return res();var t=setTimeout(res,4000);p.addEventListener('icegatheringstatechange',function(){if(p.iceGatheringState==='complete'){clearTimeout(t);res();}});});}
function fmt(s){s=Math.max(0,s|0);return Math.floor(s/60)+':'+('0'+s%60).slice(-2);}
function showLeft(){if(left==null){tm.hidden=true;return;}tm.hidden=false;tm.textContent='⏱ '+fmt(left)+' left';tm.classList.toggle('warn',left<=60);}
function startTick(){if(tick)return;tick=setInterval(function(){if(left!=null&&left>0&&phase!=='over'){left--;showLeft();if(left===0&&C.role==='doctor'){post('/api/call/'+cid+'/end');finish('The 10-minute consultation is over.');}}},1000);}
function ringback(on){if(rb){clearInterval(rb);rb=null;}if(!on)return;function beep(){try{ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();var t=ctx.currentTime,o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=425;g.gain.value=.05;o.connect(g);g.connect(ctx.destination);o.start(t);o.stop(t+1.1);}catch(e){}}beep();rb=setInterval(beep,3000);}
function vidTrack(){return scrTrack||camTrack;}
function hook(key,s){if(!actx||!dest||!s||!s.getAudioTracks().length)return;try{if(srcs[key])srcs[key].disconnect();srcs[key]=actx.createMediaStreamSource(s);srcs[key].connect(dest);}catch(e){}}
function place(key,s){if(key===MAIN){unpre();mv.srcObject=s;if(mv.play)mv.play().catch(function(){});return;}
var v=$('t-'+key);if(!v){v=document.createElement('video');v.id='t-'+key;v.className='remote';v.autoplay=true;v.setAttribute('playsinline','');tiles.insertBefore(v,lv);tiles.classList.toggle('many',tiles.children.length>3);}v.srcObject=s;if(v.play)v.play().catch(function(){});}
function drop(key){var L=links[key];if(!L)return;if(L.pc){try{L.pc.close();}catch(e){}}var v=$('t-'+key);if(v){v.remove();tiles.classList.toggle('many',tiles.children.length>3);}if(srcs[key]){try{srcs[key].disconnect();}catch(e){}delete srcs[key];}delete links[key];}
function mkPc(key,onstate){var L=links[key]||(links[key]={});if(L.pc){try{L.pc.close();}catch(e){}}var pc=new RTCPeerConnection({iceServers:C.ice});L.pc=pc;L.applied=0;L.stream=null;
local.getAudioTracks().forEach(function(t){pc.addTrack(t,local);});var vt=vidTrack();if(vt)pc.addTrack(vt,local);
pc.ontrack=function(e){var s=e.streams[0];if(s&&L.stream!==s){L.stream=s;place(key,s);hook(key,s);}};
pc.onconnectionstatechange=function(){if(L.pc===pc&&onstate)onstate(pc.connectionState);};return pc;}
function answer(key,offer,ver,url,extra,onstate){var L=links[key]||(links[key]={});L.ver=ver;var pc=mkPc(key,onstate);
pc.setRemoteDescription({type:'offer',sdp:offer}).then(function(){return pc.createAnswer();}).then(function(a){return pc.setLocalDescription(a);}).then(function(){return gather(pc);}).then(function(){var b={sdp:pc.localDescription.sdp,ver:ver},k;for(k in (extra||{}))b[k]=extra[k];return post(url,b);}).catch(function(){L.ver=-1;});}
function offer(key,url,body,onstate){if(offering[key])return;offering[key]=true;var pc=mkPc(key,onstate),L=links[key];
pc.createOffer().then(function(o){return pc.setLocalDescription(o);}).then(function(){return gather(pc);}).then(function(){var b={sdp:pc.localDescription.sdp},k;for(k in (body||{}))b[k]=body[k];return post(url,b);}).then(function(j){L.my=typeof j.ver==='number'?j.ver:0;offering[key]=false;}).catch(function(){offering[key]=false;if(phase!=='over')setTimeout(function(){offer(key,url,body,onstate);},3000);});}
function applyAns(key,ans,ver){var L=links[key];if(L&&L.pc&&ans&&ver===L.my&&L.applied!==ver){L.applied=ver;L.pc.setRemoteDescription({type:'answer',sdp:ans}).catch(function(){});}}
function answerGuests(j,id){var keep={};(j.guests||[]).forEach(function(g){var k='g'+g.id,L=links[k];keep[k]=1;if(g.offer&&(!L||L.ver!==g.ver)){answer(k,g.offer,g.ver,'/api/call/'+id+'/guest-answer',{guest:g.id});}});
Object.keys(links).forEach(function(k){if(k.charAt(0)==='g'&&!keep[k])drop(k);});return Object.keys(keep).length;}
function getMedia(){return navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:640},height:{ideal:480}},audio:{echoCancellation:true,noiseSuppression:true}}).then(function(s){local=s;camTrack=s.getVideoTracks()[0]||null;lv.srcObject=s;lv.classList.add('mirror');bar.classList.add('on');});}
function stopAll(){unpre();Object.keys(links).forEach(drop);if(local){local.getTracks().forEach(function(t){t.stop();});local=null;}if(scrTrack){scrTrack.stop();scrTrack=null;}camTrack=null;lv.srcObject=null;mv.srcObject=null;bar.classList.remove('on');}
/* buttons */
var mic=$('mic'),cam=$('cam'),scr=$('scr'),add=$('add'),endb=$('end'),leave=$('leave');
mic.onclick=function(){if(!local)return;var on=!local.getAudioTracks()[0].enabled;local.getAudioTracks().forEach(function(t){t.enabled=on;});mic.classList.toggle('off',!on);mic.querySelector('small').textContent=on?'Mute':'Unmute';};
cam.onclick=function(){if(!camTrack)return;camTrack.enabled=!camTrack.enabled;cam.classList.toggle('off',!camTrack.enabled);cam.querySelector('small').textContent=camTrack.enabled?'Camera':'Camera off';};
function setVideo(t){Object.keys(links).forEach(function(k){var pc=links[k].pc;if(pc)pc.getSenders().forEach(function(s){if(s.track&&s.track.kind==='video')s.replaceTrack(t);});});lv.srcObject=new MediaStream([t]);lv.classList.toggle('mirror',t===camTrack);}
function stopShare(){if(!scrTrack)return;scrTrack.stop();scrTrack=null;if(camTrack)setVideo(camTrack);scr.classList.remove('off');scr.querySelector('small').textContent='Share screen';}
if(!(navigator.mediaDevices&&navigator.mediaDevices.getDisplayMedia))scr.hidden=true;
scr.onclick=function(){if(scrTrack){stopShare();return;}if(!local)return;navigator.mediaDevices.getDisplayMedia({video:true}).then(function(s){scrTrack=s.getVideoTracks()[0];scrTrack.onended=stopShare;setVideo(scrTrack);scr.classList.add('off');scr.querySelector('small').textContent='Stop sharing';}).catch(function(){});};
/* recording: only the answering doctor's phone records (both people side by side, plus an added doctor) */
function cover(v,x,y,w,h){if(!v||!v.videoWidth)return;var r=Math.max(w/v.videoWidth,h/v.videoHeight),sw=w/r,sh=h/r;cx.drawImage(v,(v.videoWidth-sw)/2,(v.videoHeight-sh)/2,sw,sh,x,y,w,h);}
function draw(){cx.fillStyle='#111';cx.fillRect(0,0,640,360);cover(mv,0,0,400,360);var o=[].slice.call(tiles.querySelectorAll('video.remote'));o.push(lv);var h=Math.floor((360-4*(o.length-1))/o.length);o.forEach(function(v,i){cover(v,404,i*(h+4),236,h);});
cx.fillStyle='rgba(0,0,0,.55)';cx.fillRect(0,336,640,24);cx.fillStyle='#fff';cx.font='12px sans-serif';cx.fillText('AK Healthcare · '+new Date().toLocaleString(),8,352);}
function upload(blob,n,tries){var t=(mime||'video/webm').split(';')[0];return fetch('/api/call/'+cid+'/rec?s='+sess+'&n='+n+'&secs='+Math.round((Date.now()-recStart)/1000)+'&b='+bytes,{method:'POST',headers:{'Content-Type':t},body:blob}).then(function(r){if(!r.ok)throw 0;}).catch(function(){tries=(tries||0)+1;if(tries<4){return new Promise(function(res){setTimeout(res,2000*tries);}).then(function(){return upload(blob,n,tries);});}});}
function startRec(){if(C.role!=='doctor'||rec||!window.MediaRecorder||!local)return;try{
actx=new (window.AudioContext||window.webkitAudioContext)();dest=actx.createMediaStreamDestination();actx.createMediaStreamSource(local).connect(dest);Object.keys(links).forEach(function(k){if(links[k].stream)hook(k,links[k].stream);});
cv=document.createElement('canvas');cv.width=640;cv.height=360;cx=cv.getContext('2d');draw();drawT=setInterval(draw,100);
var ms=new MediaStream(cv.captureStream(10).getVideoTracks().concat(dest.stream.getAudioTracks()));
var ts=['video/mp4;codecs=avc1.42E01E,mp4a.40.2','video/mp4;codecs=avc1,mp4a','video/webm;codecs=vp8,opus','video/webm','video/mp4'],i;mime='';for(i=0;i<ts.length;i++){if(MediaRecorder.isTypeSupported(ts[i])){mime=ts[i];break;}}
rec=new MediaRecorder(ms,mime?{mimeType:mime,videoBitsPerSecond:350000,audioBitsPerSecond:32000}:{});mime=rec.mimeType||mime||'video/webm';
rec.ondataavailable=function(e){if(e.data&&e.data.size){var n=seq++,blob=e.data;bytes+=blob.size;uploads=uploads.then(function(){return upload(blob,n);});}};
rec.start(10000);recStart=Date.now();recEl.hidden=false;}catch(e){recEl.hidden=false;recEl.textContent='Cannot record in this browser';}}
function stopRec(){return new Promise(function(res){if(!rec||rec.state==='inactive')return res();rec.onstop=function(){setTimeout(function(){uploads.then(res,res);},100);};try{rec.stop();}catch(e){res();}}).then(function(){if(drawT)clearInterval(drawT);});}
function finish(t,again){if(phase==='over')return;phase='over';ringback(false);if(tick){clearInterval(tick);tick=null;}tm.hidden=true;say('');
var btns=C.role==='patient'?row(again?'<button class="btn go" id="again" type="button">📞 Call again</button>':(rxReady?'<a class="btn" href="/notes/'+C.bid+'">📝 Open your prescription</a>':'')+'<a class="btn'+(rxReady?' ghost':'')+'" href="/booking/'+C.bid+'#rate">⭐ Rate your doctor</a><a class="btn ghost" href="/booking/'+C.bid+'">Done</a>')
:C.role==='doctor'?row('<a class="btn" href="/recordings">Recordings</a><a class="btn ghost" href="/manage">Bookings</a>'):row(C.token?'':'<a class="btn" href="/manage">Back</a>');
var recd=C.role==='doctor'&&rec;if(recd){saving=true;big(t+' Saving the recording…');}
(recd?stopRec():Promise.resolve()).then(function(){saving=false;stopAll();recEl.hidden=true;big(t+(recd?' The recording is saved.':''),btns);var a=$('again');if(a)a.onclick=function(){phase='idle';cid=null;start();};});}
window.addEventListener('beforeunload',function(e){if(C.role==='doctor'&&rec&&(phase!=='over'||saving)){e.preventDefault();e.returnValue='The recording is still saving.';}});
/* ---------------- patient ---------------- */
var GO=row('<button class="btn go" id="go" type="button">📞 Call '+E(C.title)+'</button>');
function bindGo(){var g=$('go');if(g)g.onclick=start;}
function unpre(){if(!pre)return;pre=false;$('cs').classList.remove('pre');mv.classList.remove('mirror');mv.srcObject=null;mv.muted=false;}
function preview(){if(!(navigator.mediaDevices&&navigator.mediaDevices.getUserMedia))return;var p=pm=getMedia();p.then(function(){if(pm===p)pm=null;if(phase!=='idle'||!local||!local.getVideoTracks().length)return;pre=true;$('cs').classList.add('pre');mv.muted=true;mv.srcObject=new MediaStream(local.getVideoTracks());mv.classList.add('mirror');if(mv.play)mv.play().catch(function(){});msg.hidden=false;msg.innerHTML='<div><div>'+E('This is you. The doctor will see you like this.')+'</div><div class="pre-sm">'+E('Sit in good light and keep your face in the picture.')+'</div>'+GO+'</div>';bindGo();},function(){if(pm===p)pm=null;});}
function start(){phase='starting';unpre();big('Starting your camera…');
(local?Promise.resolve():(pm||getMedia())).then(function(){return post('/api/call/start',{booking:C.bid});}).then(function(j){
if(j.error){stopAll();phase='idle';big(ERR[j.error]||'Could not start the call. Please try again.',j.error==='done'||j.error==='late'?row('<a class="btn" href="/booking/'+C.bid+'">Back</a>'):GO);bindGo();return;}
cid=j.id;if(j.status==='active'){phase='connecting';big('Reconnecting…');post('/api/call/'+cid+'/reset');}else{phase='ringing';ringback(true);big('Ringing '+C.title+'…');}pPoll();
}).catch(function(){stopAll();phase='idle';big('Please allow the camera and microphone, then try again.',GO);bindGo();});}
function pState(s){if(s==='connected'){phase='live';big('');say('Connected');}else if(s==='failed'&&phase!=='over'){phase='connecting';big('Reconnecting…');if(links.main)links.main.ver=-2;post('/api/call/'+cid+'/reset');}}
function pPoll(){if(!cid||phase==='over')return;var id=cid;fetch('/api/call/'+id+'/poll',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){if(id!==cid||phase==='over')return;
if(j.status==='active'){ringback(false);if(j.left!=null){left=j.left;showLeft();startTick();}var M=links.main;
if(j.offer&&(!M||M.ver!==j.ver)){if(phase!=='live'){phase='connecting';big('Connecting…');}answer('main',j.offer,j.ver,'/api/call/'+id+'/answer-sdp',null,pState);}
answerGuests(j,id);}
else if(j.status&&j.status!=='ringing'){var fin=j.status==='ended'&&j.final;if(j.status==='missed')post('/api/call/'+id+'/missed');
finish(fin?'The consultation has ended. Thank you.':({missed:C.title+' could not answer. Please try again in a minute.',declined:C.title+' is busy right now. Please try again in a few minutes.',cancelled:'The call was cancelled.',ended:'The call was disconnected. You can call again within your 10 minutes.'}[j.status]||'The call ended.'),!fin);return;}
setTimeout(pPoll,phase==='live'?3000:1200);}).catch(function(){setTimeout(pPoll,3000);});}
window.addEventListener('pagehide',function(){if(C.role==='patient'&&cid&&phase==='ringing'&&navigator.sendBeacon)navigator.sendBeacon('/api/call/'+cid+'/end');});
/* ---------------- answering doctor ---------------- */
function dState(s){if(s==='connected'){phase='live';big('');say('Connected');startRec();}else if(s==='failed'&&phase!=='over'){phase='connecting';big('Connection lost. Reconnecting…');offerMain();}}
function offerMain(){offer('main','/api/call/'+cid+'/offer',null,dState);}
function dPoll(){if(phase==='over')return;fetch('/api/call/'+cid+'/poll',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){if(phase==='over')return;
if(j.status&&j.status!=='active'){finish(j.final?'The consultation has ended.':'The patient got disconnected. If they call again within their 10 minutes, your phone will ring again.');return;}
if(j.left!=null){left=j.left;showLeft();startTick();}var M=links.main;
if(M&&!j.offer&&M.my&&j.ver!==M.my&&!offering.main){phase='connecting';big('The patient is reconnecting…');offerMain();}else{applyAns('main',j.answer,j.ver);}
answerGuests(j,cid);
setTimeout(dPoll,phase==='live'?3000:1000);}).catch(function(){setTimeout(dPoll,3000);});}
var sheet=$('sheet');
if(add)add.onclick=function(){add.disabled=true;fetch('/api/call/'+cid+'/doctors',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){add.disabled=false;var L=j.doctors||[];
var h=L.length?L.map(function(d){var busy=d.status==='joined'||d.status==='invited';return '<button class="btn ghost" type="button" data-u="'+E(d.user)+'"'+(busy?' disabled':'')+'>'+E(d.name==='Doctor'?d.email:d.name)+(d.status==='joined'?' · in the call':d.status==='invited'?' · ringing…':'')+'</button>';}).join('')
:'<div class="muted">No other doctors yet. Owners can add doctor emails under Clinic staff on the Bookings page.</div>';
sheet.innerHTML='<div class="sheetbox"><h3>Add a doctor to this call</h3><div class="muted sm">You can add more than one. The patient never sees who you add, or their number or email.</div>'
+'<div class="lbl">Clinic doctors (their phone rings)</div>'+h
+'<div class="lbl" style="margin-top:8px">Any other doctor (send a private link)</div><input id="invto" placeholder="Mobile number or email (optional)" autocomplete="off">'
+'<div class="row"><button class="btn" type="button" data-s="wa" style="background:#1E9E4A">WhatsApp</button><button class="btn ghost" type="button" data-s="sms">SMS</button><button class="btn ghost" type="button" data-s="mail">Email</button>'
+(navigator.share?'<button class="btn ghost" type="button" data-s="share">Share…</button>':'')+'<button class="btn ghost" type="button" data-s="copy">Copy link</button></div><div class="sm" id="invmsg"></div>'
+'<button class="btn" type="button" id="shx">Close</button></div>';sheet.hidden=false;$('shx').onclick=function(){sheet.hidden=true;};
[].forEach.call(sheet.querySelectorAll('[data-s]'),function(b){b.onclick=function(){var how=b.getAttribute('data-s'),to=($('invto').value||'').trim(),im=$('invmsg');b.disabled=true;
post('/api/call/'+cid+'/invite-link',{}).then(function(r){b.disabled=false;if(r.error||!r.url){im.textContent=r.error==='full'?'The call is full: up to 5 added doctors.':'Could not make a link.';return;}
var txt='Please join this video consultation on AK Healthcare. The link is private and works only during this call: '+r.url,dg=to.replace(/[^0-9]/g,'');if(dg.length===10)dg='91'+dg;var mail=to.indexOf('@')>0?to:'';
if(how==='wa')window.open('https://wa.me/'+(mail?'':dg)+'?text='+encodeURIComponent(txt),'_blank');
else if(how==='sms')window.open('sms:'+(dg&&!mail?'+'+dg:'')+'?body='+encodeURIComponent(txt),'_blank');
else if(how==='mail')window.open('mailto:'+encodeURIComponent(mail)+'?subject='+encodeURIComponent('Join a video consultation')+'&body='+encodeURIComponent(txt),'_blank');
else if(how==='share')navigator.share({title:'Join a video consultation',text:txt}).catch(function(){});
else if(navigator.clipboard)navigator.clipboard.writeText(r.url).then(function(){im.textContent='Link copied. Send it to the doctor.';});
if(how!=='copy')im.textContent='Link ready. Send it, then wait for the doctor to join.';}).catch(function(){b.disabled=false;});};});
[].forEach.call(sheet.querySelectorAll('[data-u]'),function(b){b.onclick=function(){b.disabled=true;post('/api/call/'+cid+'/invite',{user:b.getAttribute('data-u')}).then(function(r){sheet.hidden=true;say(r.error?(r.error==='full'?'The call is full: up to 5 added doctors.':'Could not add that doctor.'):'Calling '+r.name+'…');});};});}).catch(function(){add.disabled=false;});};
if(endb)endb.onclick=function(){if(!confirm(left>0?'The patient still has '+fmt(left)+' left. End the consultation now? The patient cannot call again for this booking.':'End the consultation?'))return;post('/api/call/'+cid+'/end');finish('You ended the consultation.');};
/* ---------------- added doctor ---------------- */
function gState(x){return function(s){if(s==='connected'&&x==='p'){phase='live';big('');say('Connected');}else if(s==='failed'&&phase!=='over'){offerTo(x);}};}
function xState(k){return function(s){if(s==='failed'&&phase!=='over')drop(k);};}
var GB=function(){return C.token?'/api/g/'+C.token:'/api/call/'+cid;};
function offerTo(x){offer(x,GB()+'/guest-offer',{to:x},gState(x));}
function gPoll(){if(phase==='over')return;fetch(GB()+'/poll',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){if(phase==='over')return;
if(j.status!=='active'){finish('The consultation has ended.');return;}var me=j.me||{};if(me.status&&me.status!=='joined'){finish('You left the call.');return;}
if(j.left!=null){left=j.left;showLeft();startTick();}applyAns('p',me.answer_p,me.ver_p);applyAns('d',me.answer_d,me.ver_d);
var keep={};(j.peers||[]).forEach(function(pr){var k='x'+pr.id;keep[k]=1;if(pr.id<me.id&&!links[k]&&!offering[k]){offer(k,GB()+'/link-offer',{to:pr.id},xState(k));}});
(j.links_out||[]).forEach(function(l){applyAns('x'+l.to,l.answer,l.ver);});
(j.links_in||[]).forEach(function(l){var k='x'+l.from,L=links[k];keep[k]=1;if(l.offer&&(!L||L.ver!==l.ver)){answer(k,l.offer,l.ver,GB()+'/link-answer',{link:l.id});}});
Object.keys(links).forEach(function(k){if(k.charAt(0)==='x'&&!keep[k])drop(k);});
setTimeout(gPoll,phase==='live'?3000:1000);}).catch(function(){setTimeout(gPoll,3000);});}
if(leave)leave.onclick=function(){post(GB()+'/leave');finish('You left the call.');};
/* ---------------- the prescription in the call (owner 2026-12-28: "प्रिस्क्रिप्शन टेली हेल्थ कॉल में भी दिखना चाहिए") ----------------
   the doctor writes it in a panel over the call (the call goes on behind it); the patient sees "Your prescription is
   ready" as soon as it is sent, and can open it in the same kind of panel without leaving the call */
var rxReady=false;
function rxOpen(u,t){var sh=$('sheet');sh.innerHTML='<div class="sheetbox rxbox"><div class="rxbar"><b>'+t+'</b><button class="btn ghost" type="button" id="rxx">Close</button></div><iframe src="'+u+'" title="'+t+'"></iframe></div>';
sh.hidden=false;$('rxx').onclick=function(){sh.hidden=true;sh.innerHTML='';rxPoll();};}
var rxb=$('rxb');if(rxb)rxb.onclick=function(){if(C.bid)rxOpen('/notes/'+C.bid+'/write?frame=1','Prescription');};
var rxn=$('rxnote');if(rxn)rxn.onclick=function(){rxOpen('/notes/'+C.bid+'?frame=1','Your prescription');};
function rxPoll(){if(C.role!=='patient'||!C.bid)return;fetch('/api/rx/'+C.bid+'/ready',{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){
if(j&&j.ready){rxReady=true;if(rxn&&phase!=='over')rxn.hidden=false;}}).catch(function(){});}
if(C.role==='patient'&&C.bid){rxPoll();setInterval(function(){if(phase!=='over')rxPoll();},15000);}
/* ---------------- go ---------------- */
if(C.role==='patient'){big('Video consultation with '+C.title+' (10 minutes). Tap the green button when you are ready.',GO);bindGo();preview();}
else{big('Starting your camera…');getMedia().then(function(){if(C.role==='doctor'){big('Connecting to '+C.title+'…');offerMain();dPoll();}else{big('Joining the call…');offerTo('p');offerTo('d');gPoll();}}).catch(function(){big('Please allow the camera and microphone, then reload this page.');});}
})();</script>"""


def rbtn(i, icon, label, cls=""):
    return f'<button class="rb {cls}" id="{i}" type="button" aria-label="{esc(label)}"><span><i>{icon}</i></span><small>{esc(label)}</small></button>'


def call_page(cfg, title, sub, extra_buttons, signed_in=True):
    buttons = rbtn("mic", "🎤", "Mute") + rbtn("cam", "📷", "Camera") + rbtn("scr", "🖥️", "Share screen") + extra_buttons
    body = (CALL_CSS + '<div class="cs" id="cs"><video id="mv" playsinline autoplay></video><div class="msg" id="msg" hidden></div>'
            f'<div class="top"><div><div class="nm">{esc(title)}</div><div class="sub">{esc(sub)}</div><div class="sub" id="st"></div></div>'
            '<div class="tr"><span class="chip" id="tm" hidden></span><span class="recdot" id="rec" hidden>Recording</span></div></div>'
            '<div class="tiles" id="tiles"><video id="lv" playsinline autoplay muted></video></div>'
            f'<div class="bar" id="bar">{buttons}</div>'
            + ('<button class="rxnote" id="rxnote" type="button" hidden>📝 Your prescription is ready</button>' if cfg.get("role") == "patient" else "")
            + '<div class="sheet" id="sheet" hidden></div></div>')
    cfg = {**cfg, "ice": json.loads(ice_servers())}
    return A.page(body, None, signed_in, CALL_JS.replace("__CFG__", json.dumps(cfg).replace("</", "<\\/")))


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
    # the patient cannot end or add anyone: only the doctor can
    return call_page({"role": "patient", "bid": int(bid), "title": b["doctor"]}, b["doctor"],
                     "Video consultation · 10 minutes · This consultation is recorded for your medical record.", "")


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
        ring_owners(res["id"], rpc("call_poll", p_call=res["id"]).get("doctor"))
    return res


def ring_owners(cid, doctor):
    """Send (or repeat) the ringing notification to the owners' phones. Works when the app is closed."""
    push_to("owners", ring_payload({"id": cid, "patient": g.user.get("name") or "A patient", "doctor": doctor}), ttl=30)


@app.get("/api/call/<int:cid>/poll")
@api
def api_call_poll(cid):
    res = rpc("call_poll", p_call=cid)
    if res.get("status") == "ringing" and res.get("role") == "patient" and rpc("call_ring_due", p_call=cid):
        ring_owners(cid, res.get("doctor"))  # ring again, so the doctor's phone keeps ringing like a phone call
    return res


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
def call_gone_page(msg):
    return A.page(f'<div class="card"><h2>Video call</h2><p class="muted">{esc(msg)}</p><div class="row"><a class="btn" href="/recordings">Video calls and recordings</a></div></div>', None, True)


@app.get("/call/answer/<int:cid>")
@A.authed
def doctor_call(cid):
    if not is_owner():
        return A.go("/", "Only the clinic owners can answer video calls.", True)
    res = rpc("call_answer", p_call=cid)
    if res.get("error"):
        return call_gone_page({"taken": "This call was already answered on another phone.", "gone": "This call has ended or was missed.",
                               "notfound": "Call not found."}.get(res["error"], "This call is not available."))
    info = rpc("call_poll", p_call=cid)
    stop_owners(cid, f"Call with {info.get('patient') or 'a patient'} was answered.")
    who = info.get("patient") or "Patient"
    row = (A.db_get("calls", id=f"eq.{int(cid)}", select="booking_id", limit="1") or [{}])[0]
    bid = row.get("booking_id")
    return call_page({"role": "doctor", "cid": int(cid), "title": who, "bid": bid}, who,
                     f"Video consultation · {DOCTOR_NAMES.get(info.get('doctor'), '')} · 10 minutes",
                     rbtn("add", "➕", "Add doctor") + (rbtn("rxb", "📝", "Prescription") if bid else "") + rbtn("end", "📞", "End call", "end"))


@app.get("/call/join/<int:cid>")
@A.authed
def guest_call(cid):
    """A doctor added to the call by the answering doctor (the other owner or a doctor on the staff list)."""
    res = rpc("call_join", p_call=cid)
    if res.get("error"):
        return call_gone_page("This call has ended, or the invitation has run out.")
    info = rpc("call_poll", p_call=cid)
    who = info.get("patient") or "Patient"
    return call_page({"role": "guest", "cid": int(cid), "title": who}, who, "You were added to this video consultation",
                     rbtn("leave", "📞", "Leave", "end"))


@app.get("/api/call/<int:cid>/doctors")
@api
def api_call_doctors(cid):
    return {"doctors": rpc("call_doctors", p_call=cid) if is_owner() else []}


@app.post("/api/call/<int:cid>/invite")
@api
def api_call_invite(cid):
    if not is_owner():
        raise A.Fail("Not allowed", 403)
    d = request.get_json(silent=True) or {}
    if not re.fullmatch(r"[0-9a-f-]{36}", str(d.get("user", ""))):
        raise A.Fail("Choose a doctor")
    res = rpc("call_invite", p_call=cid, p_user=d["user"])
    if res.get("ok"):
        info = rpc("call_poll", p_call=cid)
        who = info.get("patient") or "a patient"
        push_to(res["user"], {"t": "call", "id": cid, "tag": f"call-{cid}", "title": "📹 Join a video call",
                              "body": f"{g.user.get('name') or 'The doctor'} asks you to join the video consultation with {who}. Tap to join.",
                              "url": f"/call/join/{cid}", "decline": f"/api/call/{cid}/guest-decline", "patient": who, "invite": True}, ttl=60)
    return res


@app.post("/api/call/<int:cid>/invite-link")
@api
def api_call_invite_link(cid):
    """A private one-time link for any doctor. Nothing about who it is for is stored or shown to the patient."""
    if not is_owner():
        raise A.Fail("Not allowed", 403)
    res = rpc("call_invite_link", p_call=cid, p_label=None)
    if res.get("token"):
        res = {"ok": True, "url": request.url_root.rstrip("/") + "/j/" + res["token"]}
    return res


TOKEN_RE = re.compile(r"[0-9a-f]{36}")


def anon_rpc(fn, **args):
    r = A.http("POST", f"/rest/v1/rpc/{fn}", None, data=json.dumps(args))
    if not r.ok:
        raise A.Fail(A.err_msg(r), r.status_code)
    return r.json()


@app.get("/j/<token>")
def link_guest_call(token):
    """An invited doctor opens the private link: no account needed, works only while the call is on."""
    if not TOKEN_RE.fullmatch(token):
        return A.go("/", "That link is not valid.", True)
    res = anon_rpc("call_tjoin", p_token=token)
    if res.get("error"):
        msg = "This call is full." if res["error"] == "full" else "This video call has ended, or the link is no longer valid."
        return A.page(f'<div class="card"><h2>Video call</h2><p class="muted">{esc(msg)}</p></div>')
    who = res.get("patient") or "Patient"
    return call_page({"role": "guest", "cid": int(res["call"]), "token": token, "title": who}, who,
                     "You were invited to this video consultation", rbtn("leave", "📞", "Leave", "end"), signed_in=False)


def link_api(fn):
    @functools.wraps(fn)
    def wrapper(token):
        if not TOKEN_RE.fullmatch(token):
            return jresp({"error": "notfound"}, 404)
        try:
            return jresp(fn(token))
        except A.Fail as e:
            return jresp({"error": e.msg}, e.status if e.status >= 400 else 400)
        except requests.RequestException:
            return jresp({"error": "network"}, 503)
    return wrapper


@app.get("/api/g/<token>/poll")
@link_api
def api_g_poll(token):
    return anon_rpc("call_tpoll", p_token=token)


@app.post("/api/g/<token>/guest-offer")
@link_api
def api_g_offer(token):
    d = request.get_json(silent=True) or {}
    return {"ver": anon_rpc("call_tguest_offer", p_token=token, p_to="p" if d.get("to") == "p" else "d", p_sdp=str(d.get("sdp", ""))[:20000])}


@app.post("/api/g/<token>/link-offer")
@link_api
def api_g_link_offer(token):
    d = request.get_json(silent=True) or {}
    return {"ver": anon_rpc("call_tlink_offer", p_token=token, p_to=int(d.get("to") or 0), p_sdp=str(d.get("sdp", ""))[:20000])}


@app.post("/api/g/<token>/link-answer")
@link_api
def api_g_link_answer(token):
    d = request.get_json(silent=True) or {}
    return {"ok": anon_rpc("call_tlink_answer", p_token=token, p_link=int(d.get("link") or 0), p_sdp=str(d.get("sdp", ""))[:20000], p_ver=int(d.get("ver") or 0))}


@app.post("/api/g/<token>/leave")
@link_api
def api_g_leave(token):
    return {"ok": anon_rpc("call_tleave", p_token=token)}


@app.post("/api/call/<int:cid>/guest-offer")
@api
def api_call_guest_offer(cid):
    d = request.get_json(silent=True) or {}
    return {"ver": rpc("call_guest_offer", p_call=cid, p_to="p" if d.get("to") == "p" else "d", p_sdp=str(d.get("sdp", ""))[:20000])}


@app.post("/api/call/<int:cid>/guest-answer")
@api
def api_call_guest_answer(cid):
    d = request.get_json(silent=True) or {}
    try:
        gid, ver = int(d.get("guest")), int(d.get("ver") or 0)
    except (TypeError, ValueError):
        raise A.Fail("Bad request")
    return {"ok": rpc("call_guest_answer", p_call=cid, p_guest=gid, p_sdp=str(d.get("sdp", ""))[:20000], p_ver=ver)}


@app.post("/api/call/<int:cid>/link-offer")
@api
def api_call_link_offer(cid):
    d = request.get_json(silent=True) or {}
    try:
        to = int(d.get("to"))
    except (TypeError, ValueError):
        raise A.Fail("Bad request")
    return {"ver": rpc("call_link_offer", p_call=cid, p_to=to, p_sdp=str(d.get("sdp", ""))[:20000])}


@app.post("/api/call/<int:cid>/link-answer")
@api
def api_call_link_answer(cid):
    d = request.get_json(silent=True) or {}
    try:
        link, ver = int(d.get("link")), int(d.get("ver") or 0)
    except (TypeError, ValueError):
        raise A.Fail("Bad request")
    return {"ok": rpc("call_link_answer", p_call=cid, p_link=link, p_sdp=str(d.get("sdp", ""))[:20000], p_ver=ver)}


@app.post("/api/call/<int:cid>/leave")
@api
def api_call_leave(cid):
    return {"ok": rpc("call_leave", p_call=cid)}


@app.post("/api/call/<int:cid>/guest-decline")
@api
def api_call_guest_decline(cid):
    return {"ok": rpc("call_guest_decline", p_call=cid)}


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
    return (push_card("Video call alerts", "Turn this on for every phone you use, so it rings when a patient starts a video call.")
            + '<div class="card"><h3>Video calls</h3><div class="muted sm">At the booked time the patient calls you inside the app and your phone rings. '
            'Every call is recorded automatically. Only owner accounts can watch or delete recordings.</div>'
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
            f'<p class="muted sm">Only owner accounts can see this page. Recordings are kept until you delete them. '
            f'Storage used: <b>{size_text(used)}</b> of about 1 GB on the free plan.</p>'
            + push_card("Video call alerts", "Turn this on for every phone you use, so it rings when a patient starts a video call.")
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
    # medicine doses and follow-ups first, so a problem with call reminders never stops them
    doses = A.send_dose_reminders()
    try:
        import ak_visit
        follow = ak_visit.send_followups() + ak_visit.send_visit_reminders()
    except Exception:
        follow = 0
    try:
        rate = ak_visit.send_rate_asks()
    except Exception:
        rate = 0
    try:
        import ak_more
        refills, missed = ak_more.send_refills(), ak_more.send_missed()
    except Exception:
        refills = missed = 0
    r = A.http("POST", "/rest/v1/rpc/due_reminders", None, data=json.dumps({"p_secret": server_secret()}))
    if not r.ok:
        return jresp({"error": A.err_msg(r), "doses": doses, "followups": follow, "refills": refills, "missed": missed, "rate": rate}, 502)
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
    return jresp({"due": len(r.json()), "sent": sent, "doses": doses, "followups": follow, "refills": refills, "missed": missed, "rate": rate})


@app.get("/api/rx/<int:bid>/ready")
@A.authed
def api_rx_ready(bid):
    """The patient's call screen asks every 15 s whether the doctor has sent the prescription for this booking."""
    b = A.own_booking(bid)
    if not b:
        return {"ready": False}
    n = A.db_get("visit_notes", booking_id=f"eq.{int(bid)}", select="booking_id,updated_at", limit="1")
    return {"ready": bool(n), "at": (n[0]["updated_at"] if n else None)}
