"""Doctors' fingerprint lock on the harness (start with NEWF=1 ./start_more.sh). A software authenticator signs like a phone."""
import base64
import hashlib
import json
import os
import re
import sys

import requests
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

B = "http://localhost:5056"
ORIGIN = B
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("PASS", name)
    else:
        fail += 1
        print("FAIL", name, str(extra)[:300])


def s(who):
    x = requests.Session()
    x.cookies.set("who", who)
    x.cookies.set("at", "x")
    return x


def get(x, p):
    return x.get(B + p, allow_redirects=False)


def post(x, p, data=None, js=None):
    return x.post(B + p, data=data, json=js, allow_redirects=False)


def text(r):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text).replace("&nbsp;", " "))


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def ce(x):
    def head(mt, n):
        if n < 24:
            return bytes([mt << 5 | n])
        for ai, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([mt << 5 | ai]) + n.to_bytes(size, "big")
    if isinstance(x, bool):
        return bytes([0xF5 if x else 0xF4])
    if isinstance(x, int):
        return head(0, x) if x >= 0 else head(1, -1 - x)
    if isinstance(x, bytes):
        return head(2, len(x)) + x
    if isinstance(x, str):
        b = x.encode()
        return head(3, len(b)) + b
    if isinstance(x, dict):
        return head(5, len(x)) + b"".join(ce(k) + ce(v) for k, v in x.items())
    raise TypeError


class Phone:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred = os.urandom(32)
        self.count = 0

    def cose(self):
        n = self.key.public_key().public_numbers()
        return ce({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})

    def register(self, o, origin=ORIGIN, challenge=None, flags=0x45, rp="localhost", cred=None, typ="webauthn.create"):
        cd = json.dumps({"type": typ, "challenge": challenge or o["challenge"], "origin": origin, "crossOrigin": False}).encode()
        ad = hashlib.sha256(rp.encode()).digest() + bytes([flags]) + (0).to_bytes(4, "big") + bytes(16) + len(self.cred).to_bytes(2, "big") + self.cred + self.cose()
        return {"id": b64u(cred or self.cred), "cd": b64u(cd), "ao": b64u(ce({"fmt": "none", "attStmt": {}, "authData": ad})), "label": "Test phone"}

    def sign(self, o, origin=ORIGIN, challenge=None, flags=0x05, rp="localhost", count=None, typ="webauthn.get", bad=False):
        self.count = self.count + 1 if count is None else count
        cd = json.dumps({"type": typ, "challenge": challenge or o["challenge"], "origin": origin}).encode()
        ad = hashlib.sha256(rp.encode()).digest() + bytes([flags]) + self.count.to_bytes(4, "big")
        sig = self.key.sign(ad + hashlib.sha256(cd).digest() + (b"x" if bad else b""), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cred), "cd": b64u(cd), "ad": b64u(ad), "sig": b64u(sig)}


p1, o1, o1b, o2 = s("tok-p1"), s("tok-o1"), s("tok-o1b"), s("tok-o2")

# ---- patients never see it
check("patient /security -> /account", get(p1, "/security").headers.get("Location", "").endswith("/account"))
check("patient /lock -> home", get(p1, "/lock").status_code == 303)
check("patient lock/begin refused", post(p1, "/lock/begin").status_code == 403)
check("patient add/begin refused", post(p1, "/security/add/begin").status_code == 403)
check("patient Me has no Fingerprint lock row", "Fingerprint lock" not in text(get(p1, "/account")))

# ---- owner, lock off
check("owner home opens (lock off)", get(o1, "/").status_code == 200)
t = text(get(o1, "/account"))
check("owner Me row: Fingerprint lock Off", "Fingerprint lock" in t and "Off: tap to turn it on" in t, t[:300])
check("owner Clinic list row", "Fingerprint lock" in text(get(o1, "/")))
t = text(get(o1, "/security"))
check("security page off", "Turn on fingerprint lock" in t and "How it works" in t, t[:400])
check("lock page when off -> next", get(o1, "/lock?next=/manage").headers.get("Location") == "/manage")
check("lock page next is safe", get(o1, "/lock?next=//evil.example").headers.get("Location") == "/")

# ---- turning it on: every bad registration is refused
ph = Phone()
def add(x, **kw):
    o = post(x, "/security/add/begin").json()
    return post(x, "/security/add/finish", js=ph.register(o, **kw)), o
r, o = add(o1, origin="https://evil.example")
check("add: wrong website refused", r.json().get("error") == "fail", r.text)
check("add begin options", o["rpId"] == "localhost" and o["userName"] == "owner1@example.com" and o["exclude"] == [], o)
check("add: wrong challenge refused", add(o1, challenge=b64u(os.urandom(32)))[0].json().get("error") == "fail")
check("add: no fingerprint (UV) refused", add(o1, flags=0x41)[0].json().get("error") == "fail")
check("add: other site's key refused", add(o1, rp="evil.example")[0].json().get("error") == "fail")
check("add: wrong type refused", add(o1, typ="webauthn.get")[0].json().get("error") == "fail")
check("add: id mismatch refused", add(o1, cred=os.urandom(32))[0].json().get("error") == "fail")
o = {"challenge": b64u(os.urandom(32))}
r = post(o1, "/security/add/finish", js=ph.register(o))
check("add: finish without begin refused", r.json().get("error") == "fail")
check("still off after bad tries", "Turn on fingerprint lock" in text(get(o1, "/security")))
r, _ = add(o1)
check("add: real phone ok", r.json().get("ok") is True, r.text)
check("add: flash", "Fingerprint lock is on" in r.headers.get("Set-Cookie", ""))
t = text(get(o1, "/security"))
check("security page on + phone listed", "Test phone" in t and "Unlocked on this phone until" in t and "Add another phone" in t, t[:500])
check("Me row On", "On: asks for your fingerprint or face" in text(get(o1, "/account")))
check("same session stays unlocked", get(o1, "/").status_code == 200)
r, _ = add(o1)
check("add same phone again -> exists", r.json().get("error") == "exists", r.text)

# ---- a second sign-in (someone with only the password) is locked
r = get(o1b, "/")
check("new session home -> /lock", r.status_code == 303 and r.headers["Location"].startswith("/lock?next=%2F"), r.headers.get("Location"))
check("new session /manage -> /lock", get(o1b, "/manage").headers.get("Location", "").startswith("/lock?next=%2Fmanage"))
check("new session /security -> /lock", get(o1b, "/security").headers.get("Location", "").startswith("/lock"))
check("new session /dose -> /lock", get(o1b, "/dose").headers.get("Location", "").startswith("/lock"))
check("new session JSON api -> 423", o1b.post(B + "/api/rx-check", json={"meds": []}, allow_redirects=False).status_code == 423)
r = post(o1b, "/security/remove/1")
check("new session cannot remove the phone", r.status_code == 303 and r.headers["Location"].startswith("/lock"))
r = post(o1b, "/security/add/begin")
check("new session cannot add its own phone", r.status_code == 303 and r.headers["Location"].startswith("/lock"))
t = text(get(o1b, "/lock?next=/manage"))
check("lock page", "Unlock with fingerprint or face" in t and "Lost your phone" in t and "Sign out" in t, t[:300])
check("logout still works when locked", post(o1b, "/logout").status_code == 303)

# ---- unlocking: bad signatures refused
def unlock(x, **kw):
    o = post(x, "/lock/begin").json()
    return post(x, "/lock/finish", js=ph.sign(o, **kw)), o
r, o = unlock(o1b, bad=True)
check("unlock: bad signature refused", r.json().get("error") == "fail")
check("unlock begin lists the phone", o["allow"] == [b64u(ph.cred)] and o["rpId"] == "localhost")
check("unlock: wrong website refused", unlock(o1b, origin="https://evil.example")[0].json().get("error") == "fail")
check("unlock: no fingerprint refused", unlock(o1b, flags=0x01)[0].json().get("error") == "fail")
check("unlock: wrong type refused", unlock(o1b, typ="webauthn.create")[0].json().get("error") == "fail")
check("unlock: other site refused", unlock(o1b, rp="evil.example")[0].json().get("error") == "fail")
other = Phone()
o = post(o1b, "/lock/begin").json()
d = other.sign(o)
check("unlock: unknown phone refused", post(o1b, "/lock/finish", js=d).json().get("error") == "fail")
check("still locked", get(o1b, "/").status_code == 303)
r, o = unlock(o1b, count=5)
check("unlock: real phone ok", r.json().get("ok") is True, r.text)
check("unlocked: home opens", get(o1b, "/").status_code == 200)
check("unlocked: /manage opens", get(o1b, "/manage").status_code == 200)
r = post(o1b, "/lock/finish", js=ph.sign(o, count=6))
check("unlock: same challenge twice refused", r.json().get("error") == "fail")
o1b.cookies.pop("lk", None)
requests.post(B + "/fake/lock-age", json={"sid": "tok-o1b", "hours": 13})
check("after 12 hours locked again", get(o1b, "/").status_code == 303)
r, _ = unlock(o1b, count=5)
check("unlock: replayed counter refused", r.json().get("error") == "fail", r.text)
r, _ = unlock(o1b, count=7)
check("unlock: next counter ok", r.json().get("ok") is True, r.text)

# ---- another doctor switches the lock off (lost phone)
t = text(get(o2, "/security"))
check("other doctor sees Dr Anil's lock", "Other doctors" in t and "Dr Anil" in t and "1 phone" in t, t[:600])
check("Dr Anil does not see himself under other doctors", "Other doctors" not in text(get(o1, "/security")))
r = post(p1, "/security/reset/22222222-2222-4222-8222-222222222222")
check("patient cannot reset", r.status_code == 303 and r.headers["Location"].endswith("/account"))
r = post(o2, "/security/reset/22222222-2222-4222-8222-222222222222")
check("other doctor resets", "lock is off" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
fresh = s("tok-o1b")
check("after reset: new session opens", get(fresh, "/").status_code == 200)
check("after reset: off", "Turn on fingerprint lock" in text(get(o1, "/security")))

# ---- remove the last phone switches it off
ph = Phone()
r, _ = add(o1)
check("turn on again", r.json().get("ok") is True)
kid = re.search(r"/security/remove/(\d+)", get(o1, "/security").text).group(1)
r = post(o1, f"/security/remove/{kid}")
check("remove phone", "Phone removed" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
check("after remove: off", "Turn on fingerprint lock" in text(get(o1, "/security")))
check("after remove: other sessions open", get(s("tok-o1b"), "/").status_code == 200)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
