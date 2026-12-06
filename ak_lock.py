"""Fingerprint / face lock for the clinic's doctor (owner) accounts (owner's request; opt-in, 2026-12-06).

A doctor turns it on at /security with this phone's fingerprint, face or screen lock (WebAuthn "platform" key; the
phone never sends the fingerprint, only a signature). From then on a password alone is not enough: the DATABASE
(`lock_ok()` inside `is_owner()`, `is_staff()`, `staff_doctor()`; migration 20261206150000_owner_fingerprint_lock)
treats the account as a normal patient until this sign-in session is unlocked, for 12 hours at a time.
The server checks each signature here and then tells the database with `lock_verified()` / `lock_add()`, which need
APP_PAY_SECRET, so someone who only knows the password cannot unlock, add their own fingerprint or remove the lock.
The app side only redirects a locked doctor to /lock (`gate()`, called by `authed`); the cookie `lk` just remembers
the answer for a while to save a trip to the database, and can't unlock anything.
Lost phone: another doctor (unlocked) switches the lock off from /security (`lock_reset`).
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from urllib.parse import quote

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from flask import g, jsonify, make_response, redirect, request

import ak_app as A
import ak_home as H
from ak_app import app, esc

HOURS = 12
I_FINGER = ("M12 10a2 2 0 0 0-2 2c0 1.02-.1 2.51-.26 4M14 13.12c0 2.38 0 6.38-1 8.88M17.29 21.02c.12-.6.43-2.3.5-3.02"
            "M2 12a10 10 0 0 1 18-6M2 16h.01M21.8 16c.2-2 .131-5.354 0-6M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .34-2"
            "M8.65 22c.21-.66.45-1.32.57-2M9 6.8a6 6 0 0 1 9 5.2v2")
_KEY = hashlib.sha256(b"ak-lock-cookie|" + (A.PAY_SECRET or secrets.token_hex(32)).encode()).digest()
_CRED = re.compile(r"[A-Za-z0-9_-]{16,1400}")


# ------------------------------------------------------------------ small helpers
def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64u(s):
    s = str(s or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]*", s):
        raise ValueError("bad base64")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(s):
    return hmac.new(_KEY, s.encode(), hashlib.sha256).hexdigest()[:32]


def _pack(*parts):
    s = "|".join(str(p) for p in parts)
    return s + "|" + _sign(s)


def _unpack(v, n):
    parts = (v or "").split("|")
    if len(parts) != n + 1 or not hmac.compare_digest(parts[-1], _sign("|".join(parts[:-1]))):
        return None
    return parts[:-1]


def is_owner():
    u = getattr(g, "user", None) or {}
    return (u.get("email") or "").lower() in A.OWNER_EMAILS


def sid_of(u):
    """The Supabase sign-in session id: the lock is unlocked per session, like the database does."""
    return str((A.claims(u["token"]) or {}).get("session_id") or "")


def rp_id():
    h = request.host.split(":")[0].lower()
    return h[4:] if h.startswith("www.") else h


def origin_ok(o):
    if o == "https://" + request.host:
        return True
    return o == "http://" + request.host and request.host.split(":")[0] == "localhost"


def _secure():
    return request.host.split(":")[0] != "localhost"


def rpc(fn, args=None):
    r = A.http("POST", f"/rest/v1/rpc/{fn}", g.user["token"], data=json.dumps(args or {}))
    if r.status_code == 401:
        raise A.Fail("Please sign in again.", 401)
    return r.json() if r.ok else None


# ------------------------------------------------------------------ is this doctor locked right now?
def remember(sid, st, until):
    g.lk_set = _pack(sid, st, int(until))


def state(u):
    """'off' (no lock), 'ok' (unlocked), 'locked', or 'unknown' (database not reachable: the database still decides)."""
    sid = sid_of(u)
    c = _unpack(request.cookies.get("lk"), 3)
    if c and c[0] == sid and c[1] in ("off", "ok") and int(c[2]) > time.time():
        return c[1]
    try:
        d = rpc("lock_state")
    except A.Fail:
        raise
    except Exception:
        d = None
    if not isinstance(d, dict):
        return "unknown"
    if not d.get("on"):
        remember(sid, "off", time.time() + 300)
        return "off"
    until = A.parse_ts(d["until"]).timestamp() if d.get("until") else 0
    if until > time.time():
        remember(sid, "ok", until)
        return "ok"
    return "locked"


def gate():
    """Called by A.authed for every signed-in page. A doctor whose lock is on and not yet unlocked goes to /lock."""
    if not is_owner():
        return None
    p = request.path
    if p == "/lock" or p.startswith("/lock/"):
        return None
    if state(g.user) != "locked":
        return None
    if p.startswith("/api/") or request.is_json:
        return make_response(jsonify(error="locked"), 423)
    if request.method == "GET":
        return redirect("/lock?next=" + quote(request.full_path.rstrip("?"), safe=""), 303)
    return A.go("/lock", "Unlock with your fingerprint or face first.", True)


A.LOCK_GATE.append(gate)


@app.after_request
def _lk_cookie(resp):
    v = g.get("lk_set")
    if v is not None:
        if v:
            resp.set_cookie("lk", v, max_age=HOURS * 3600, httponly=True, secure=_secure(), samesite="Lax")
        else:
            resp.delete_cookie("lk")
    return resp


def safe_next(n):
    n = str(n or "/")
    return n if n.startswith("/") and not n.startswith("//") and not n.startswith("/\\") and not n.startswith("/lock") else "/"


# ------------------------------------------------------------------ WebAuthn checks (no extra libraries)
def cbor(b, i=0):
    """A small CBOR reader: enough for WebAuthn attestation objects and COSE keys."""
    if i >= len(b):
        raise ValueError("cbor")
    ib = b[i]
    mt, ai = ib >> 5, ib & 31
    i += 1
    if ai < 24:
        val = ai
    elif ai in (24, 25, 26, 27):
        n = 1 << (ai - 24)
        if i + n > len(b):
            raise ValueError("cbor")
        val = int.from_bytes(b[i:i + n], "big")
        i += n
    else:
        raise ValueError("cbor")
    if mt == 0:
        return val, i
    if mt == 1:
        return -1 - val, i
    if mt in (2, 3):
        if i + val > len(b):
            raise ValueError("cbor")
        raw = bytes(b[i:i + val])
        return (raw if mt == 2 else raw.decode()), i + val
    if mt == 4:
        out = []
        for _ in range(val):
            x, i = cbor(b, i)
            out.append(x)
        return out, i
    if mt == 5:
        out = {}
        for _ in range(val):
            k, i = cbor(b, i)
            v, i = cbor(b, i)
            out[k] = v
        return out, i
    if mt == 7 and ai < 24:
        return {20: False, 21: True, 22: None}.get(val), i
    raise ValueError("cbor")


def cose_key(m):
    """COSE public key -> (cryptography key, alg). Only phone/computer fingerprint keys: P-256, RSA, Ed25519."""
    kty, alg = m.get(1), m.get(3)
    if kty == 2 and alg == -7 and m.get(-1) == 1:
        x, y = m.get(-2), m.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
            raise ValueError("key")
        return ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key(), -7
    if kty == 3 and alg == -257:
        n, e = m.get(-1), m.get(-2)
        if not (isinstance(n, bytes) and isinstance(e, bytes) and len(n) >= 256):
            raise ValueError("key")
        return rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key(), -257
    if kty == 1 and alg == -8 and m.get(-1) == 6:
        x = m.get(-2)
        if not (isinstance(x, bytes) and len(x) == 32):
            raise ValueError("key")
        return ed25519.Ed25519PublicKey.from_public_bytes(x), -8
    raise ValueError("key type")


def check_client(cd_raw, kind, challenge):
    cd = json.loads(cd_raw.decode())
    if cd.get("type") != kind or not hmac.compare_digest(str(cd.get("challenge", "")), challenge) or not origin_ok(cd.get("origin", "")):
        raise ValueError("client data")


def check_auth_data(ad):
    if len(ad) < 37 or not hmac.compare_digest(ad[:32], hashlib.sha256(rp_id().encode()).digest()):
        raise ValueError("rp")
    flags = ad[32]
    if not (flags & 0x01 and flags & 0x04):  # user present and verified (fingerprint, face or screen lock)
        raise ValueError("not verified")
    return flags, int.from_bytes(ad[33:37], "big")


def verify_sig(public_key_b64, alg, data, sig):
    pub = serialization.load_der_public_key(base64.b64decode(public_key_b64))
    if alg == -7 and isinstance(pub, ec.EllipticCurvePublicKey):
        pub.verify(sig, data, ec.ECDSA(hashes.SHA256()))
    elif alg == -257 and isinstance(pub, rsa.RSAPublicKey):
        pub.verify(sig, data, padding.PKCS1v15(), hashes.SHA256())
    elif alg == -8 and isinstance(pub, ed25519.Ed25519PublicKey):
        pub.verify(sig, data)
    else:
        raise ValueError("alg")


def new_challenge(kind):
    ch = b64u(secrets.token_bytes(32))
    g.lkc_set = _pack(kind, ch, int(time.time()) + 300, sid_of(g.user), g.user["id"])
    return ch


def take_challenge(kind):
    c = _unpack(request.cookies.get("lkc"), 5)
    g.lkc_set = ""
    if not c or c[0] != kind or int(c[2]) < time.time() or c[3] != sid_of(g.user) or c[4] != g.user["id"]:
        return None
    return c[1]


@app.after_request
def _lkc_cookie(resp):
    v = g.get("lkc_set")
    if v is not None:
        if v:
            resp.set_cookie("lkc", v, max_age=300, httponly=True, secure=_secure(), samesite="Strict")
        else:
            resp.delete_cookie("lkc")
    return resp


def err(code, status=400):
    return make_response(jsonify(error=code), status)


# ------------------------------------------------------------------ unlock
@app.get("/lock")
@A.authed
def lock_page():
    nxt = safe_next(request.args.get("next"))
    if not is_owner() or state(g.user) != "locked":
        return redirect(nxt, 303)
    g.lock_page = True
    body = (
        "<h2>Unlock the app</h2><p class=\"muted\">Your doctor account has the fingerprint lock on.</p>"
        f'<div class="card lkcard"><div class="lkic">{H.ico(I_FINGER)}</div>'
        "<p><b>Use this phone's fingerprint, face or screen lock to open the app.</b></p>"
        '<button class="btn" id="lkgo" type="button">Unlock with fingerprint or face</button>'
        '<p class="lkm muted sm" id="lk-wait" hidden role="status">Touch the fingerprint sensor or look at the phone.</p>'
        '<p class="lkm sm" id="lk-ok" hidden role="status">Unlocked. Opening the app…</p>'
        '<p class="lkm lkbad sm" id="lk-fail" hidden role="alert">That did not work. Please try again.</p>'
        '<p class="lkm lkbad sm" id="lk-nokeys" hidden role="alert">This account has no phone for the lock. Please sign out and sign in again.</p>'
        '<p class="lkm lkbad sm" id="lk-nosupport" hidden role="alert">This browser cannot use a fingerprint or face. Open the app in Chrome or Safari on the phone you added.</p>'
        "</div>"
        '<div class="card"><h3>Lost your phone or changed it?</h3><p class="muted sm">Ask the other doctor to open '
        "<b>Me → Fingerprint lock</b> and switch your lock off. Then sign in with your password and turn it on with the new phone.</p>"
        '<form method="post" action="/logout"><button class="btn ghost">Sign out</button></form></div>'
    )
    return A.page(body, "/account", True, LOCK_JS.replace("__NEXT__", json.dumps(nxt)))


@app.post("/lock/begin")
@A.authed
def lock_begin():
    if not is_owner():
        return err("not_owner", 403)
    keys = A.db_get("owner_locks", select="cred_id")
    if not keys:
        return err("nokeys")
    return jsonify(challenge=new_challenge("get"), rpId=rp_id(), allow=[k["cred_id"] for k in keys])


@app.post("/lock/finish")
@A.authed
def lock_finish():
    if not is_owner():
        return err("not_owner", 403)
    d = request.get_json(silent=True) or {}
    ch = take_challenge("get")
    cred = str(d.get("id") or "")
    if not ch or not _CRED.fullmatch(cred):
        return err("fail")
    rows = A.db_get("owner_locks", cred_id=f"eq.{cred}", select="cred_id,public_key,alg")
    if not rows:
        return err("fail")
    try:
        cd, ad, sig = unb64u(d.get("cd")), unb64u(d.get("ad")), unb64u(d.get("sig"))
        check_client(cd, "webauthn.get", ch)
        _, count = check_auth_data(ad)
        verify_sig(rows[0]["public_key"], rows[0]["alg"], ad + hashlib.sha256(cd).digest(), sig)
    except (ValueError, KeyError, TypeError, InvalidSignature, UnicodeDecodeError):
        return err("fail")
    res = rpc("lock_verified", {"p_secret": A.PAY_SECRET, "p_cred": cred, "p_count": count})
    if res != "ok":
        return err("fail")
    remember(sid_of(g.user), "ok", time.time() + HOURS * 3600)
    return jsonify(ok=True)


# ------------------------------------------------------------------ turn it on, add or remove phones, help another doctor
def _label():
    ua = request.headers.get("User-Agent", "")
    for k, v in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("Macintosh", "Mac"), ("Windows", "Windows computer")):
        if k in ua:
            return v
    return "Phone"


def _key_rows(keys):
    out = ""
    for k in keys:
        used = f'<span>Last used</span> {A.fmt_dt(k["last_used_at"])}' if k.get("last_used_at") else "<span>Not used yet</span>"
        last = len(keys) == 1
        q = ("Remove this phone? This switches the fingerprint lock off." if last else "Remove this phone?")
        out += (f'<div class="lkrow"><span class="mi">{H.ico(I_FINGER)}</span><span class="mt"><b>{esc(k["label"])}</b>'
                f'<small><span>Added</span> {A.fmt_dt(k["created_at"])} · {used}</small></span>'
                f'<form method="post" action="/security/remove/{int(k["id"])}" onsubmit="return confirm({esc(json.dumps(q))})">'
                '<button class="btn ghost sm">Remove</button></form></div>')
    return out


@app.get("/security")
@A.authed
def security_page():
    if not is_owner():
        return redirect("/account", 303)
    st, keys, others = A.par(lambda: rpc("lock_state") or {}, lambda: A.db_get("owner_locks", order="created_at"),
                             lambda: rpc("lock_others") or [])
    on = bool(st.get("on"))
    if on:
        until = f' <span>Unlocked on this phone until</span> {A.fmt_dt(st["until"])}.' if st.get("until") else ""
        status = (f'<div class="card"><div class="between"><h3>Status</h3><span class="chip bad">On</span></div>'
                  "<p class=\"sm\">After you sign in with your password, the app asks for your fingerprint or face. "
                  f"It asks again every {HOURS} hours.{until}</p></div>")
        add_t, add_b = "Add another phone or computer", "Add this phone"
    else:
        status = ('<div class="card"><div class="between"><h3>Status</h3><span class="chip">Off</span></div>'
                  "<p class=\"sm\">Turn it on so that your password alone cannot open patients' records. After you sign in, "
                  "the app asks for this phone's fingerprint or face (or its screen lock).</p></div>")
        add_t, add_b = "Turn it on with this phone", "Turn on fingerprint lock"
    phones = (f'<div class="card"><h3>Phones that can unlock</h3><div class="lklist">{_key_rows(keys)}</div></div>' if keys else "")
    add = (f'<div class="card form"><h3>{add_t}</h3>'
           f'<label>Name for this phone<input id="sklab" maxlength="40" value="{esc(_label())}"></label>'
           f'<button class="btn" id="skgo" type="button">{add_b}</button>'
           '<p class="lkm muted sm" id="sk-wait" hidden role="status">Touch the fingerprint sensor or look at the phone.</p>'
           '<p class="lkm lkbad sm" id="sk-fail" hidden role="alert">That did not work. Please try again.</p>'
           '<p class="lkm lkbad sm" id="sk-exists" hidden role="alert">This phone is already added.</p>'
           '<p class="lkm lkbad sm" id="sk-full" hidden role="alert">You can add up to 5 phones. Remove one first.</p>'
           '<p class="lkm lkbad sm" id="sk-noplat" hidden role="alert">This phone has no fingerprint, face or screen lock set up. Set one up in the phone\'s settings first.</p>'
           '<p class="lkm lkbad sm" id="sk-nosupport" hidden role="alert">This browser cannot use a fingerprint or face. Open the app in Chrome or Safari.</p>'
           "</div>") if len(keys) < 5 else ""
    help_o = ""
    if others:
        items = "".join(
            f'<div class="lkrow"><span class="mi">{H.ico(H.I_DOCTOR)}</span><span class="mt"><b>{esc(o["name"])}</b>'
            f'<small><span>Fingerprint lock is on</span> · {int(o["keys"])} <span>{"phone" if int(o["keys"]) == 1 else "phones"}</span></small></span>'
            f'<form method="post" action="/security/reset/{esc(o["user"])}" onsubmit="return confirm({esc(json.dumps("Switch off this doctor's fingerprint lock?"))})">'
            '<button class="btn ghost sm">Switch off</button></form></div>' for o in others)
        help_o = ('<div class="card"><h3>Other doctors</h3><p class="muted sm">If a doctor loses their phone, switch their lock off here. '
                  f'They can turn it on again with the new phone.</p><div class="lklist">{items}</div></div>')
    how = ('<details class="card"><summary><b>How it works</b></summary><ul class="muted sm lkhow">'
           "<li>Only for the clinic's doctor accounts. Patients never see it.</li>"
           "<li>Your fingerprint or face never leaves the phone. The phone only proves it is you.</li>"
           "<li>Someone who knows your password still cannot see patients, chats, calls or recordings without your phone.</li>"
           f"<li>The app asks again every {HOURS} hours and after every new sign-in.</li>"
           "<li>Incoming video calls still ring. Unlock first, then answer.</li>"
           "<li>Lost your phone? The other doctor can switch your lock off from this page.</li></ul></details>")
    body = ("<h2>Fingerprint lock</h2>" + status + phones + add + help_o + how)
    return A.page(body, "/account", True, ADD_JS)


@app.post("/security/add/begin")
@A.authed
def security_add_begin():
    if not is_owner():
        return err("not_owner", 403)
    keys = A.db_get("owner_locks", select="cred_id")
    if len(keys) >= 5:
        return err("full")
    import uuid
    return jsonify(challenge=new_challenge("create"), rpId=rp_id(), userId=b64u(uuid.UUID(g.user["id"]).bytes),
                   userName=g.user["email"], userDisplay=g.user.get("name") or g.user["email"],
                   exclude=[k["cred_id"] for k in keys])


@app.post("/security/add/finish")
@A.authed
def security_add_finish():
    if not is_owner():
        return err("not_owner", 403)
    d = request.get_json(silent=True) or {}
    ch = take_challenge("create")
    if not ch:
        return err("fail")
    try:
        cd, ao = unb64u(d.get("cd")), unb64u(d.get("ao"))
        check_client(cd, "webauthn.create", ch)
        att, _ = cbor(ao)
        ad = att["authData"]
        flags, _ = check_auth_data(ad)
        if not flags & 0x40 or len(ad) < 55:
            raise ValueError("no key")
        n = int.from_bytes(ad[53:55], "big")
        cred = ad[55:55 + n]
        if len(cred) != n or b64u(cred) != str(d.get("id") or ""):
            raise ValueError("id")
        key, alg = cose_key(cbor(ad, 55 + n)[0])
    except (ValueError, KeyError, TypeError, IndexError, UnicodeDecodeError):
        return err("fail")
    spki = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    label = re.sub(r"\s+", " ", str(d.get("label") or "")).strip()[:40] or _label()
    res = rpc("lock_add", {"p_secret": A.PAY_SECRET, "p_cred": b64u(cred), "p_key": base64.b64encode(spki).decode(), "p_alg": alg, "p_label": label})
    if res in ("exists", "full"):
        return err(res)
    if res != "ok":
        return err("fail")
    remember(sid_of(g.user), "ok", time.time() + HOURS * 3600)
    resp = jsonify(ok=True)
    resp.set_cookie("flash", "o:Fingerprint lock is on for this phone.", max_age=20, httponly=True, samesite="Lax")
    return resp


@app.post("/security/remove/<int:kid>")
@A.authed
def security_remove(kid):
    if not is_owner():
        return redirect("/account", 303)
    res = rpc("lock_remove", {"p_id": kid})
    g.lk_set = ""  # look again next time
    if res == "ok":
        return A.go("/security", "Phone removed.")
    return A.go("/security", "That did not work. Please try again.", True)


@app.post("/security/reset/<uid>")
@A.authed
def security_reset(uid):
    if not is_owner() or not re.fullmatch(r"[0-9a-f-]{36}", uid):
        return redirect("/account", 303)
    res = rpc("lock_reset", {"p_user": uid})
    if res == "ok":
        return A.go("/security", "Their fingerprint lock is off. They can sign in with the password and turn it on again.")
    return A.go("/security", "That did not work. Please try again.", True)


# ------------------------------------------------------------------ rows on Me and the Clinic list
def _on():
    try:
        return bool(A.db_get("owner_locks", select="id", limit="1"))
    except Exception:
        return False


def account_rows():
    if not is_owner():
        return []
    on = _on()
    return [("/security", I_FINGER, "Fingerprint lock", "On: asks for your fingerprint or face" if on else "Off: tap to turn it on",
             f'<span class="chip{" bad" if on else ""}">{"On" if on else "Off"}</span>')]


def clinic_row():
    on = _on()
    return ("/security", I_FINGER, "Fingerprint lock", "A password alone can't open patients' records" if on else "Off: tap to turn it on",
            f'<span class="chip{" bad" if on else ""}">{"On" if on else "Off"}</span>')


A.TAB_GROUPS["/account"] = A.TAB_GROUPS["/account"] + ("security", "lock")
A.PAGE_ICONS.setdefault("/security", I_FINGER)
A.PAGE_ICONS.setdefault("/lock", I_FINGER)
A.PAGE_SUBS.setdefault("/security", "A second lock for the clinic's doctor accounts.")
A.CSS_PARTS.append(
    ".lkcard{display:grid;justify-items:center;text-align:center;gap:12px}"
    ".lkic{width:84px;height:84px;border-radius:50%;background:#FDECEC;display:grid;place-items:center}"
    ".lkic svg{width:46px;height:46px}.lkic svg path{stroke:#D32F2F}"
    ".lkbad{color:#B71C1C;font-weight:700}"
    ".lklist{display:grid;gap:10px}.lkrow{display:flex;align-items:center;gap:12px}"
    ".lkrow .mt{flex:1;min-width:0;display:flex;flex-direction:column}.lkrow .mt small{color:#6F5557}"
    ".lkrow .mi{width:38px;height:38px;flex:none;border-radius:12px;background:#FFF5F5;display:grid;place-items:center}"
    ".lkrow .mi svg{width:20px;height:20px}.lkrow form{margin:0}"
    ".lkhow{margin:10px 0 0;padding-left:18px;display:grid;gap:6px}"
)

_B64 = ("function b64u(buf){var s='',a=new Uint8Array(buf);for(var i=0;i<a.length;i++)s+=String.fromCharCode(a[i]);"
        "return btoa(s).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');}"
        "function unb(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var r=atob(s),a=new Uint8Array(r.length);"
        "for(var i=0;i<r.length;i++)a[i]=r.charCodeAt(i);return a.buffer;}"
        "function show(id){document.querySelectorAll('.lkm').forEach(function(e){e.hidden=e.id!==id;});}"
        "function post(u,b){return fetch(u,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},"
        "body:JSON.stringify(b||{})}).then(function(r){return r.json();});}")

LOCK_JS = ("<script>(function(){" + _B64 +
           "var b=document.getElementById('lkgo'),next=__NEXT__;"
           "if(!window.PublicKeyCredential||!navigator.credentials){b.disabled=true;show('lk-nosupport');return;}"
           "b.onclick=function(){b.disabled=true;show('lk-wait');"
           "post('/lock/begin').then(function(o){if(o.error)throw o.error;"
           "return navigator.credentials.get({publicKey:{challenge:unb(o.challenge),rpId:o.rpId,timeout:60000,userVerification:'required',"
           "allowCredentials:o.allow.map(function(i){return{type:'public-key',id:unb(i)};})}});})"
           ".then(function(c){return post('/lock/finish',{id:c.id,cd:b64u(c.response.clientDataJSON),ad:b64u(c.response.authenticatorData),sig:b64u(c.response.signature)});})"
           ".then(function(d){if(!d.ok)throw d.error||'fail';show('lk-ok');location.replace(next);})"
           ".catch(function(e){b.disabled=false;show(e==='nokeys'?'lk-nokeys':'lk-fail');});};"
           "})();</script>")

ADD_JS = ("<script>(function(){" + _B64 +
          "var b=document.getElementById('skgo'),lab=document.getElementById('sklab');if(!b)return;"
          "if(!window.PublicKeyCredential||!navigator.credentials){b.disabled=true;show('sk-nosupport');return;}"
          "if(PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable){PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()"
          ".then(function(ok){if(!ok){b.disabled=true;show('sk-noplat');}}).catch(function(){});}"
          "b.onclick=function(){b.disabled=true;show('sk-wait');"
          "post('/security/add/begin').then(function(o){if(o.error)throw o.error;"
          "return navigator.credentials.create({publicKey:{challenge:unb(o.challenge),rp:{id:o.rpId,name:'AK Healthcare'},"
          "user:{id:unb(o.userId),name:o.userName,displayName:o.userDisplay},"
          "pubKeyCredParams:[{type:'public-key',alg:-7},{type:'public-key',alg:-257},{type:'public-key',alg:-8}],"
          "authenticatorSelection:{authenticatorAttachment:'platform',userVerification:'required',residentKey:'discouraged'},"
          "attestation:'none',timeout:60000,excludeCredentials:o.exclude.map(function(i){return{type:'public-key',id:unb(i)};})}});})"
          ".then(function(c){return post('/security/add/finish',{id:c.id,cd:b64u(c.response.clientDataJSON),ao:b64u(c.response.attestationObject),label:lab.value});})"
          ".then(function(d){if(!d.ok)throw d.error||'fail';location.replace('/security');})"
          ".catch(function(e){b.disabled=false;var n=(e&&e.name)||e;show(n==='exists'||n==='InvalidStateError'?'sk-exists':n==='full'?'sk-full':'sk-fail');});};"
          "})();</script>")
