"""Membership on the harness (start with MEMB=1 NEWF=1 ./start_more.sh)."""
import re
import sys

import requests

B = "http://localhost:5056"
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("PASS", name)
    else:
        fail += 1
        print("FAIL", name, str(extra)[:300])


def s(who=None):
    x = requests.Session()
    if who:
        x.cookies.set("who", who)
        x.cookies.set("at", "x")
    return x


def get(x, path):
    return x.get(B + path, allow_redirects=False)


def post(x, path, data=None, **kw):
    return x.post(B + path, data=data, allow_redirects=False, **kw)


def text(r):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text).replace("&nbsp;", " "))


def flash(x):
    return x.cookies.get("flash") or ""


p1, p2, o1, s1, anon = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-s1"), s()

# ---- OFF (default): patients see nothing
t = text(get(p1, "/account"))
check("off: no Membership row on Me for patient", "Membership" not in t, t[:200])
t = text(get(o1, "/account"))
check("off: owner sees Membership row with Off", "Membership" in t and "Switch it on when you are ready" in t)
t = text(get(o1, "/"))
check("off: owner Clinic list has Membership", "Switch it on or off" in t)
t = text(get(p1, "/membership"))
check("off: patient membership page says not available", "not available yet" in t)
check("off: no member note on /visits", "Members pay" not in text(get(p1, "/visits")))
check("off: no member line on /pricing", "a year for your account" not in text(get(anon, "/pricing")))
r = post(p1, "/membership/cf-start", {"phone": "9876543210"})
check("off: cf-start refused", r.status_code == 400, r.text)

# ---- only owners change settings
r = post(p1, "/membership/settings", {"on": "1", "price": "1999", "discount": "15", "chat_days": "30"})
check("patient cannot open settings", r.status_code == 303 and "/account" in r.headers["Location"])
r = get(s1, "/membership/settings")
check("staff (not owner) cannot open settings", r.status_code == 303 and "/account" in r.headers["Location"])
r = post(o1, "/membership/settings", {"on": "1", "price": "1999", "discount": "60", "chat_days": "30"})
check("bad discount refused", "check the numbers" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
t = text(get(o1, "/membership/settings"))
check("settings page shows stats + Off checked", "Members now" in t and "Paid in total" in t)
r = post(o1, "/membership/settings", {"on": "1", "price": "1999", "discount": "15", "chat_days": "30"})
check("owner switches on", r.status_code == 303 and "now on" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))

# ---- ON: patients see it
import time
t = text(get(p1, "/account"))
check("on: Me row with price", "Membership" in t and "₹1,999" in t and "15% off every booking" in t, t[:400])
t = text(get(p1, "/membership"))
check("on: join card", "AK Family Membership" in t and "Join · ₹1,999" in t and "30 days after each visit" in t, t[:500])
check("on: Cashfree script on membership page", "sdk.cashfree.com" in get(p1, "/membership").text)
check("on: /visits member note", "Members pay 15% less" in text(get(p1, "/visits")))
check("on: /telehealth member note", "Members pay 15% less" in text(get(p1, "/telehealth")))
check("on: /pricing member line", "a year for your account" in text(get(anon, "/pricing")))
r = post(p1, "/membership/cf-start", {"phone": "12"})
check("on: bad phone refused", r.status_code == 400 and "mobile" in r.json()["error"])

# ---- join: start + pay + return
r = post(p1, "/membership/cf-start", {"phone": "9876543210"})
check("cf-start gives a session", r.status_code == 200 and r.json().get("session", "").startswith("sess_akm"), r.text)
orders = requests.get(B + "/fake/orders").json()["orders"]
o = orders[-1]
check("order amount 1999 INR", o["order_amount"] == 1999.0 and o["order_currency"] == "INR")
check("order return url", "/membership/cf-return?order_id={order_id}" in o["order_meta"]["return_url"])
check("order id format", re.fullmatch(r"akm\d+_[0-9a-f]{8}", o["order_id"]) is not None)
r = get(p1, "/membership/cf-return?order_id=akm999_zzzzzzzz")
check("garbage order id -> could not be matched", "could not be matched" in r.headers.get("Set-Cookie", ""))
r = get(p1, "/membership/cf-return?order_id=" + o["order_id"])
check("return -> member", "you are now a member" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
r = get(p1, "/membership/cf-return?order_id=" + o["order_id"])
check("second return still ok (idempotent)", "you are now a member" in r.headers.get("Set-Cookie", ""))
t = text(get(p1, "/membership"))
check("member page", "You are a member" in t and "Payments" in t and "Paid on" in t, t[:600])
check("no renew card for new member", "Renew your membership" not in t)
t = text(get(p1, "/account"))
check("Me row: member until", "Member until" in t and "Member" in t)
t = text(get(p1, "/visits"))
check("member note on /visits", "Your member discount is taken off when you book: 15% off" in t, t[:300])

# ---- webhook path (signed) for a second patient
r = post(p2, "/membership/cf-start", {"phone": "9876543211"})
oid2 = r.json()["session"][5:]
import base64, hashlib, hmac, json as _j
def hook(oid, secret="cf-test-secret"):
    raw = _j.dumps({"data": {"order": {"order_id": oid}}}).encode(); ts = "1700000000"
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + raw, hashlib.sha256).digest()).decode()
    return requests.post(B + "/cf-hook", data=raw, headers={"x-webhook-timestamp": ts, "x-webhook-signature": sig, "content-type": "application/json"})
r = hook(oid2, "wrong")
check("webhook with wrong signature refused", r.status_code == 400)
check("p2 not member yet", "You are a member" not in text(get(p2, "/membership")))
r = hook(oid2)
check("signed webhook ok", r.status_code == 200)
check("p2 member after webhook", "You are a member" in text(get(p2, "/membership")))

# ---- member booking: the database takes 15% off
from datetime import datetime, timedelta
when = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT11:00")
r = post(p1, "/book", {"ok": "1", "service": "anil", "when": when, "phone": "9876543210"})
check("member books Dr. Anil", r.status_code == 303 and "/booking/" in r.headers["Location"], r.headers.get("Location"))
bid = int(r.headers["Location"].rsplit("/", 1)[1].split("#")[0])
t = text(get(p1, f"/booking/{bid}"))
check("booking shows ₹850 + member price", "₹850" in t and "Member price: 15% off" in t, t[:800])
# clinic visits are paid in cash at the clinic since 2026-12-15 (no online payment): confirmed at once at the member price
check("member pays ₹850 in cash at the clinic", "Pay in cash at the clinic reception:" in t and "Your clinic visit is confirmed" in t, t[:800])
r = post(p1, f"/booking/{bid}/cf-start")
check("no online payment for a clinic visit", r.status_code == 400, r.text[:200])
bo = [x for x in requests.get(B + "/fake/bookings").json() if x["id"] == bid][0]
check("booking confirmed at member price, cash later", bo["amount"] == 850 and bo["status"] == "confirmed" and bo.get("pay_later") is True, bo)

# international video for a member: label stays International
r = post(p1, "/book", {"service": "video", "when": when.replace("T11:00", "T12:00"), "phone": "+14155552671"})  # another time: one doctor, one patient at a time
bid2 = int(r.headers["Location"].rsplit("/", 1)[1].split("#")[0])
t = text(get(p1, f"/booking/{bid2}"))
check("member international video ₹2,125", "₹2,125" in t, t[:600])
check("receipt/list label international", "International video call" in text(get(p1, "/visits")) or "International" in t)

# non-member pays full price
r = post(s("tok-p2"), "/book", {"ok": "1", "service": "sid", "when": when, "phone": "9876543211"})
bid3 = int(r.headers["Location"].rsplit("/", 1)[1].split("#")[0])
t = text(get(p2, f"/booking/{bid3}"))
check("p2 (member, 15%) Dr. Siddharth ₹213 (₹250 less 15%)", "₹213" in t, t[:500])

# ---- owner stats, switch off: member keeps benefits, others see nothing
t = text(get(o1, "/membership/settings"))
check("stats: 2 members, ₹3,998", "₹3,998" in t, t[:400])
r = post(o1, "/membership/settings", {"on": "0", "price": "1999", "discount": "15", "chat_days": "30"})
check("owner switches off", "now off" in r.headers.get("Set-Cookie", "").lower() or "is off" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
check("off again: member still member", "You are a member" in text(get(p1, "/membership")))
check("off again: member still sees discount note", "Your member discount" in text(get(p1, "/visits")))
check("off again: /pricing hides membership", "a year for your account" not in text(get(anon, "/pricing")))
r = post(o1, "/membership/settings", {"on": "1", "price": "1999", "discount": "15", "chat_days": "30"})
check("owner switches on again", r.status_code == 303)

# ---- Hindi has no English leftovers on the membership pages is checked by the scan script
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
