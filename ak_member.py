"""Membership (owner's plan 2026-12-06). OFF until an owner switches it on at /membership/settings.

One yearly payment per account (it covers family members booked from that account):
- a discount on every booking (default 15%). The DATABASE takes it off (trigger `bookings_insert_guard`), so the app
  only shows it; nobody can fake a member price.
- the patient can message the doctor for longer after each appointment (default 30 days instead of 7; SQL `chat_open`).
- a Member badge.
Settings live in `app_settings` (key 'membership': on, price, discount, chat_days; owners change them). Memberships are
made by `member_start()` and activated by `member_confirm()` after Cashfree says PAID (order id `akm<id>_<8 hex>`; the
webhook in ak_app.cf_hook sends those here). Migration: supabase/migrations/20261206120000_membership.sql.
No automatic renewal: it ends after a year unless the patient pays again (a renewal starts when the old one ends).
"""
import json
import re
import secrets
import time

import requests
from flask import g, request

import ak_app as A
import ak_home as H
from ak_app import app

DEFAULTS = {"on": False, "price": 1999, "discount": 15, "chat_days": 30}
BASE_DAYS = 7
I_STAR = "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"
_S = {"t": 0.0, "v": dict(DEFAULTS)}


def settings(fresh=False):
    """The membership settings (public row), kept for 30 seconds. Off when the database can't be reached."""
    if not fresh and time.time() - _S["t"] < 30:
        return _S["v"]
    v = dict(DEFAULTS)
    try:
        r = A.http("GET", "/rest/v1/app_settings", params={"key": "eq.membership", "select": "value"})
        rows = r.json() if r.ok else []
        if rows:
            v.update(rows[0]["value"])
    except Exception:
        pass
    _S.update(t=time.time(), v=v)
    return v


def is_owner():
    u = getattr(g, "user", None) or {}
    return (u.get("email") or "").lower() in A.OWNER_EMAILS


def mine():
    """This account's membership running now, or None (kept for the request)."""
    if "member_row" in g.__dict__:
        return g.member_row
    row = None
    try:
        n = A.now()
        for m in A.db_get("memberships", user_id=f"eq.{g.user['id']}", status="eq.active", order="ends_at.desc", limit="5"):
            if A.parse_ts(m["starts_at"]) <= n < A.parse_ts(m["ends_at"]):
                row = m
                break
    except Exception:
        row = None
    g.member_row = row
    return row


def history():
    try:
        return A.db_get("memberships", user_id=f"eq.{g.user['id']}", status="eq.active", order="paid_at.desc", limit="10")
    except Exception:
        return []


def chat_days():
    """How many days after an appointment this patient can send messages (members longer)."""
    m = mine()
    return max(BASE_DAYS, int(m["chat_days"])) if m else BASE_DAYS


def day(ts):
    return A.parse_ts(ts).strftime("%d %b %Y").lstrip("0")


def badge():
    return f'<span class="mbadge">{H.ico(I_STAR)}<span>Member</span></span>'


def price_note():
    """One line on the booking forms: the member price, or (when membership is on) how to get it."""
    m = mine()
    if m:
        return (f'<div class="mnote">{badge()} <span>Your member discount is taken off when you book:</span> '
                f'{int(m["discount"])}% <span>off</span></div>')
    s = settings()
    if s["on"] and s["discount"]:
        return (f'<div class="mnote"><span>Members pay</span> {int(s["discount"])}% <span>less for every booking.</span> '
                '<a class="link" href="/membership">See membership</a></div>')
    return ""


def account_rows():
    """The Membership row on the Me page: for members, when it is on, and for owners (to switch it on)."""
    s, m = settings(), mine()
    if m:
        return [("/membership", I_STAR, "Membership", f'<span>Member until</span> {day(m["ends_at"])}', badge())]
    if s["on"]:
        return [("/membership", I_STAR, "Membership", f'{A.rupees(s["price"])} <span>a year:</span> {int(s["discount"])}% <span>off every booking</span>')]
    if is_owner():
        return [("/membership/settings", I_STAR, "Membership", "Off. Switch it on when you are ready", '<span class="chip">Off</span>')]
    return []


def clinic_row():
    s = settings()
    chip = '<span class="chip">On</span>' if s["on"] else '<span class="chip">Off</span>'
    return ("/membership/settings", I_STAR, "Membership", "Switch it on or off, set the price and discount", chip)


MEM_CSS = """
.mbadge{display:inline-flex;width:fit-content;justify-self:start;align-self:flex-start;align-items:center;gap:5px;background:linear-gradient(145deg,#D32F2F,#B71C1C);color:#fff;font-weight:800;font-size:13px;border-radius:99px;padding:4px 11px 4px 8px;vertical-align:middle}
.mbadge svg{width:15px;height:15px}.mbadge svg path{fill:#fff;stroke:#fff}
.mnote{display:flex;flex-wrap:wrap;align-items:center;gap:6px;background:#FFF5F5;border:1px solid #F6D5D5;border-radius:12px;padding:9px 12px;font-size:14px;font-weight:600}
.mplan{border:2px solid #D32F2F}
.mprice{display:flex;align-items:baseline;gap:6px}.mprice b{font:800 34px/1 var(--display);color:#B71C1C}
.mperks{list-style:none;margin:0;padding:0;display:grid;gap:9px}
.mperks li{display:flex;gap:10px;align-items:flex-start;font-size:15.5px}
.mperks li::before{content:"✓";flex:none;width:24px;height:24px;border-radius:50%;background:#D32F2F;color:#fff;font-weight:900;font-size:13px;display:grid;place-items:center}
.mswitch{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.mswitch label{flex-direction:row;align-items:center;justify-content:center;gap:8px;border:1.5px solid var(--line);border-radius:12px;padding:12px;font-size:16px;color:var(--ink);cursor:pointer;background:#fff}
.mswitch label:has(input:checked){border-color:#D32F2F;background:#FDECEC;color:#B71C1C}
.mswitch input{width:auto}
"""
A.CSS_PARTS.append(MEM_CSS)  # ships in the one cached style sheet (/app.css)
A.PAGE_ICONS.setdefault("/membership", I_STAR)
A.PAGE_ICONS.setdefault("/membership/settings", I_STAR)
A.PAGE_SUBS.setdefault("/membership", "One yearly payment. Lower prices for you and your family.")
A.PAGE_SUBS.setdefault("/membership/settings", "Only the clinic's owner accounts see this page.")

MEM_JS = r"""<script>(function(){var f=document.getElementById('mform');if(!f)return;var b=f.querySelector('button'),m=document.getElementById('mmsg');
function fail(t){b.disabled=false;m.textContent=t;}
f.addEventListener('submit',function(e){e.preventDefault();b.disabled=true;m.textContent='Opening payment...';
fetch('/membership/cf-start',{method:'POST',body:new FormData(f)}).then(function(r){return r.json();}).then(function(o){
 if(!o.session){fail(o.error||'Could not start the payment. Try again.');return;}
 Cashfree({mode:o.mode}).checkout({paymentSessionId:o.session,redirectTarget:'_self'});
}).catch(function(){fail('Could not start the payment. Check your connection and try again.');});});})();</script>"""


def perks(s):
    return ('<ul class="mperks">'
            f'<li><span>{int(s["discount"])}% <span>off every doctor booking: clinic visits and video calls.</span></span></li>'
            '<li><span>For you and the family members you book for from your account.</span></li>'
            f'<li><span><span>Chat with your doctor for</span>&nbsp;{int(s["chat_days"])}&nbsp;<span>days after each visit, instead of 7.</span></span></li>'
            '<li><span>A Member badge on your account.</span></li></ul>')


@app.get("/membership")
@A.authed
def membership_page():
    s, m = settings(fresh=True), mine()
    owner = is_owner()
    top = ('<div class="card"><div class="between"><div><b>Owner settings</b><div class="muted sm">'
           + ("Membership is on. Patients can join." if s["on"] else "Membership is off. Patients do not see it.")
           + '</div></div><a class="btn sm ghost" href="/membership/settings">Change</a></div></div>') if owner else ""
    body = "<h2>Membership</h2>" + top
    if m:
        n = A.now()
        left = (A.parse_ts(m["ends_at"]) - n).days
        body += (f'<div class="card mplan">{badge()}<h3>You are a member</h3>'
                 f'<div><span>Your membership runs until</span> <b>{day(m["ends_at"])}</b>.</div>'
                 + perks({"discount": m["discount"], "chat_days": m["chat_days"]}) + "</div>")
        if s["on"] and left <= 30:
            body += join_card(s, renew=True)
    elif s["on"]:
        body += join_card(s)
    elif not owner:
        body += '<div class="card"><h3>Membership is not available yet</h3><p class="muted">Please check again later.</p></div>'
    paid = history()
    if paid:
        body += ('<div class="card"><h3>Payments</h3>' + "".join(
            f'<div class="item"><div><b>{A.rupees(p["amount"])}</b><div class="muted sm"><span>Paid on</span> {day(p["paid_at"])} · '
            f'<span>Ends on</span> {day(p["ends_at"])}</div></div></div>'
            for p in paid) + "</div>")
    body += ('<p class="muted sm">The membership lasts one year from the day you pay. It does not renew by itself: nothing is taken '
             'from your account unless you pay again. Questions? <a class="link" href="/feedback">Send us a message</a>.</p>')
    script = ('<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>' + MEM_JS) if (s["on"] and A.CF_ON) else ""
    return A.page(body, "/account", True, script)


def join_card(s, renew=False):
    title = "Renew your membership" if renew else "AK Family Membership"
    if not A.CF_ON:
        pay = '<p class="muted sm">Online payment is not set up yet. Please try again later.</p>'
    else:
        ph = A.phone_label().replace("Only used by the doctor to reach you about this booking.", "The payment service needs it.")
        pay = ('<form id="mform" class="form" method="post" action="/membership/cf-start">' + ph
               + f'<button class="btn"><span>{"Renew" if renew else "Join"}</span> · {A.rupees(s["price"])}</button>'
               '<div class="muted sm" id="mmsg" role="status"></div></form>')
    return (f'<div class="card mplan"><h3>{title}</h3>'
            f'<div class="mprice"><b>{A.rupees(s["price"])}</b><span class="muted">a year</span></div>'
            + perks(s) + pay + "</div>")


@app.post("/membership/cf-start")
@A.authed
def membership_cf_start():
    s = settings(fresh=True)
    if not s["on"]:
        return {"error": "Membership is not available."}, 400
    if not A.CF_ON:
        return {"error": "Online payment is not set up yet."}, 503
    ph, _foreign = A.parse_phone(request.form.get("phone", ""))
    if not ph:
        return {"error": "Enter your mobile number. Outside India, start with + and your country code."}, 400
    r = A.http("POST", "/rest/v1/rpc/member_start", g.user["token"], data="{}")
    if not r.ok:
        return {"error": A.err_msg(r)}, 400
    d = r.json()
    mid, amount = int(d["id"]), int(d["amount"])
    oid = f"akm{mid}_{secrets.token_hex(4)}"
    body = {
        "order_id": oid, "order_amount": float(amount), "order_currency": "INR",
        "customer_details": {"customer_id": "u" + re.sub(r"[^A-Za-z0-9]", "", g.user["id"])[:40], "customer_phone": ph,
                             "customer_email": g.user["email"], "customer_name": (g.user["name"] or "Patient")[:60]},
        "order_meta": {"return_url": "https://" + request.host + "/membership/cf-return?order_id={order_id}"},
        "order_note": "AK Family Membership, 1 year",
    }
    try:
        r = A.cf("POST", "/orders", data=json.dumps(body))
        if not r.ok and ph.startswith("+") and "phone" in r.text.lower():
            body["customer_details"]["customer_phone"] = ph[1:]
            r = A.cf("POST", "/orders", data=json.dumps(body))
    except requests.RequestException:
        return {"error": "The payment service is not available. Try again in a minute."}, 502
    try:
        o = r.json()
    except ValueError:
        o = {}
    if not r.ok or not o.get("payment_session_id"):
        return {"error": "Payment could not start" + (": " + str(o.get("message"))[:120] if o.get("message") else ".")}, 502
    return {"session": o["payment_session_id"], "mode": "production" if A.CF_LIVE else "sandbox"}


def confirm(oid):
    """Check the order with Cashfree and activate the membership. Returns 'ok', 'pending' or 'bad'."""
    m = re.fullmatch(r"akm(\d+)_[0-9a-f]{8}", oid or "")
    if not m:
        return "bad"
    try:
        r = A.cf("GET", f"/orders/{oid}")
        d = r.json() if r.ok else {}
    except (requests.RequestException, ValueError):
        return "pending"
    if d.get("order_status") != "PAID":
        return "pending"
    if d.get("order_currency") != "INR":
        return "bad"
    r = A.http("POST", "/rest/v1/rpc/member_confirm", None, data=json.dumps(
        {"p_id": int(m.group(1)), "p_pay_id": oid, "p_amount": float(d.get("order_amount") or 0), "p_secret": A.PAY_SECRET}))
    res = r.json() if r.ok else None
    return "ok" if res == "ok" else ("bad" if res in ("bad_amount", "missing") else "pending")


@app.get("/membership/cf-return")
@A.authed
def membership_cf_return():
    if not A.CF_ON:
        return A.go("/membership", "Online payment is not set up yet.", True)
    res = confirm(request.args.get("order_id", ""))
    if res == "ok":
        return A.go("/membership", "Payment received. Welcome, you are now a member.")
    if res == "bad":
        return A.go("/membership", "This payment could not be matched to your membership. Please send us a message.", True)
    return A.go("/membership", "We have not received the payment yet. If money was taken, it will confirm by itself in a few minutes.", True)


# ------------------------------------------------------------------ owners: switch on/off, price, discount, chat days
def _num(v, lo, hi):
    v = (v or "").strip()
    return int(v) if v.isdigit() and lo <= int(v) <= hi else None


@app.route("/membership/settings", methods=["GET", "POST"])
@A.authed
def membership_settings():
    if not is_owner():
        return A.go("/account", "Only the clinic's owner accounts can change membership.", True)
    if request.method == "POST":
        f = request.form
        price, disc, days = _num(f.get("price"), 99, 99999), _num(f.get("discount"), 0, 50), _num(f.get("chat_days"), 7, 365)
        if price is None or disc is None or days is None:
            return A.go("/membership/settings", "Please check the numbers: price 99 to 99999, discount 0 to 50, chat days 7 to 365.", True)
        val = {"on": f.get("on") == "1", "price": price, "discount": disc, "chat_days": days}
        try:
            saved = A.db("PATCH", "app_settings", {"key": "eq.membership"}, {"value": val}, "return=representation")
        except A.Fail as e:
            return A.go("/membership/settings", e.msg, True)
        if not saved:
            return A.go("/membership/settings", "This could not be saved. Sign in with an owner account and try again.", True)
        settings(fresh=True)
        return A.go("/membership/settings", "Membership is now on. Patients can join." if val["on"] else "Membership is off. Patients do not see it.")
    s = settings(fresh=True)
    try:
        rows = A.db_get("memberships", status="eq.active", select="amount,ends_at,paid_at", limit="5000")
    except A.Fail:
        rows = []
    n = A.now()
    active = sum(1 for r in rows if A.parse_ts(r["ends_at"]) > n)
    total = sum(int(r["amount"]) for r in rows)
    on = s["on"]
    body = (
        "<h2>Membership settings</h2>"
        f'<div class="card"><div class="between"><div><div class="lbl">Members now</div><div class="big">{active}</div></div>'
        f'<div><div class="lbl">Paid in total</div><div class="big">{A.rupees(total)}</div></div></div></div>'
        '<form method="post" class="card form"><h3>Membership for patients</h3>'
        '<div class="mswitch">'
        f'<label><input type="radio" name="on" value="1"{" checked" if on else ""}><span>On</span></label>'
        f'<label><input type="radio" name="on" value="0"{"" if on else " checked"}><span>Off</span></label></div>'
        '<p class="muted sm">When it is off, patients do not see membership anywhere. People who already paid keep their benefits until their year ends.</p>'
        f'<label>Price for one year (₹)<input name="price" type="number" inputmode="numeric" min="99" max="99999" value="{int(s["price"])}" required></label>'
        f'<label>Discount on every booking (%)<input name="discount" type="number" inputmode="numeric" min="0" max="50" value="{int(s["discount"])}" required></label>'
        f'<label>Days a member can chat with the doctor after each visit<input name="chat_days" type="number" inputmode="numeric" min="7" max="365" value="{int(s["chat_days"])}" required></label>'
        '<p class="muted sm">A change applies to new members. People who already paid keep the price, discount and chat days they joined with.</p>'
        '<button class="btn">Save</button></form>'
        '<p class="muted sm"><a class="link" href="/membership">See the membership page as patients see it</a></p>'
    )
    return A.page(body, "/account", True)
