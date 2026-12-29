"""Sign-up and password emails that are easy to follow (improvement run 2026-12-29 10:43, detail audit 14; ideas from
NHS login, the GOV.UK "Confirm an email address" pattern, MyChart and Amwell).

What was wrong (walked in the fake backend as a new patient):
- "Forgot password" said "we have sent a link" in a small message that vanished after 3.5 seconds.
- Tapping the "confirm your email" link opened the front page with no word that it worked (and the sign-in tokens
  stayed in the address bar); an expired or used link also opened the front page with nothing.
- No "Send the link again" on the check-your-email page or when sign-in says the email is not confirmed yet.
- With "Confirm email" on, sign-up gives no session, so the place typed at sign-up (country, state, city, full
  address) was thrown away and asked again at /my-place after the first sign-in.

Now:
- Confirm link -> /login?confirmed=1: "Your email is confirmed. Sign in to start.", the email filled in (read in the
  browser from the link, kept only in this tab; never sent anywhere), the tokens removed from the address bar.
- Expired or used link -> /login?link=expired with what to do (sign in, or get a new link).
- /signup/resend: "Send the link again" (Supabase /auth/v1/resend); also under the not-confirmed sign-in error and on
  the check-your-email page.
- Forgot password -> a whole "Check your email" page with the address, "Send it again" and "Type it again".
- New password saved -> a banner on the sign-in page that stays (not a vanishing message).
- The place typed at sign-up travels in the sign-up's own record (user metadata) and is saved on the profile at the
  first sign-in (only when the profile has no place yet); then it is removed from the sign-up record.
No database change.
"""
import json

import requests
from flask import request

import ak_app as A
import ak_home as H
import ak_place
from ak_app import app, esc

NOT_CONFIRMED = "Please confirm your email first: open the link we sent you (look in spam too), then sign in."
SLOW = "We sent one a moment ago. Please wait a minute before asking again."

# every page: what to do with an email link's #hash (the recovery redirect was the only one before)
A.LINK_JS = """<script>(function(){var h=location.hash||'',p=location.pathname;
if(h.indexOf('type=recovery')>0&&p!=='/reset'){location.replace('/reset'+h);return}
if(p!=='/reset'&&h.indexOf('error_code=')>0&&h.indexOf('error_description=')>0){location.replace('/login?link=expired');return}
if(/[#&]type=signup(&|$)/.test(h)&&h.indexOf('access_token=')>0){var e='';
try{var t=h.match(/access_token=([^&]+)/)[1].split('.')[1].replace(/-/g,'+').replace(/_/g,'/');while(t.length%4)t+='=';e=JSON.parse(atob(t)).email||''}catch(x){}
try{if(e)sessionStorage.setItem('akem',e)}catch(x){}location.replace('/login?confirmed=1')}})();</script>"""

# sign-in, forgot password, send again: the email typed once is filled in on the next of these pages (this tab only)
EMAIL_JS = """<script>(function(){var i=document.querySelector('form input[name=email][type=email]');if(!i)return;
try{if(!i.value){var v=sessionStorage.getItem('akem');if(v)i.value=v}}catch(x){}
var f=i.form;if(f)f.addEventListener('submit',function(){try{if(i.value)sessionStorage.setItem('akem',i.value.trim())}catch(x){}})})();</script>"""

A.CSS_PARTS.append("""
.si-ok{background:#E9F6EE;border:1px solid #A7D7B8;color:#14532D;border-radius:12px;padding:10px 12px;font-weight:600}
.si-warn{background:#FFF6E5;border:1px solid #F0D09A;color:#5C3B00;border-radius:12px;padding:10px 12px;line-height:1.45}
.si-warn b,.si-warn span{display:block}.si-warn a{display:block;margin-top:6px;color:#8E1C42;font-weight:700}
.si-again{margin-top:4px}.si-again .muted{margin:0 0 6px}
.si-law{font-size:14px;margin:2px 0 0}
""")


def top(up, err="", email=""):
    """(banner above the form, extra part under the form) for /login."""
    a = request.args
    ban = after = ""
    if not up and a.get("confirmed") == "1":
        ban = '<div class="si-ok" role="status">✓ <span>Your email is confirmed. Sign in to start.</span></div>'
    elif a.get("link") == "expired":
        ban = ('<div class="si-warn" role="alert"><b>This email link has expired or was already used.</b>'
               '<span>Already confirmed your email? Then just sign in below.</span>'
               '<span>Need a new link?</span><a href="/signup/resend">Send the confirmation link again</a>'
               '<a href="/forgot">Forgot password? Get a new link</a></div>')
    elif not up and a.get("pw") == "changed":
        ban = '<div class="si-ok" role="status">✓ <span>Your password was changed. Sign in with your new password.</span></div>'
    elif not up and a.get("pw") == "same":
        ban = '<div class="si-ok" role="status"><span>That is already your password. Please sign in with it.</span></div>'
    if err == NOT_CONFIRMED and email:
        after = again_form(email, "Didn't get the email? It can take a few minutes. Look in spam too.")
    if up:
        after += ('<p class="muted si-law"><span>See how we keep your data private:</span> '
                  '<a href="/privacy">Privacy policy</a> · <a href="/terms">Terms</a></p>')
    return ban, after


def again_form(email, line):
    return ('<form method="post" action="/signup/resend" class="si-again">'
            f'<p class="muted">{esc(line)}</p><input type="hidden" name="email" value="{esc(email)}">'
            '<button class="btn ghost">Send the link again</button></form>')


def check_email_body(email, again=False, slow=False):
    head = "We sent the link again to this address:" if again else "We sent a link to this address:"
    return (
        '<div class="auth card form" id="check-email"><h1>Check your email</h1>'
        + (f'<div class="si-warn" role="status"><span>{SLOW}</span></div>' if slow else "")
        + f'<p><span>{head}</span><br><b class="ce-addr">{esc(email)}</b></p>'
        '<p class="muted">Open the link to confirm your account, then sign in. Look in spam too.</p>'
        '<a class="btn" href="/login">Sign in</a>'
        + again_form(email, "Didn't get it? It can take a few minutes.")
        + '<p class="muted">Is this address wrong? Then the email will not reach you. Create the account again with the right address.</p>'
        '<a class="link" href="/login?mode=up">Create the account again</a></div>')


def sent_page(email, slow=False):
    """After "Forgot password": a page that stays (it was a message that vanished after 3.5 seconds)."""
    body = (
        '<div class="auth card form" id="reset-sent"><h1>Check your email</h1>'
        + (f'<div class="si-warn" role="status"><span>{SLOW}</span></div>' if slow else "")
        + '<p><span>If this email has an account, we sent a link to choose a new password to:</span><br>'
        f'<b class="ce-addr">{esc(email)}</b></p>'
        '<p class="muted">Open the link on this phone soon: it stops working after a while. Look in spam too.</p>'
        '<a class="btn" href="/login">Back to sign in</a>'
        '<form method="post" action="/forgot" class="si-again"><p class="muted">Didn\'t get it? It can take a few minutes.</p>'
        f'<input type="hidden" name="email" value="{esc(email)}"><button class="btn ghost">Send it again</button></form>'
        '<p class="muted"><span>Is this address wrong?</span> <a class="link" href="/forgot">Type it again</a></p></div>')
    return A.page(body)


def send_recover(email):
    """True when Supabase says "too soon"."""
    try:
        r = A.http("POST", "/auth/v1/recover", params={"redirect_to": request.host_url + "reset"}, data=json.dumps({"email": email}))
    except requests.RequestException:
        return False
    return r.status_code == 429


@app.route("/signup/resend", methods=["GET", "POST"])
def signup_resend():
    err = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip()[:200]
        if "@" in email and "." in email.split("@")[-1]:
            try:
                r = A.http("POST", "/auth/v1/resend", params={"redirect_to": request.host_url},
                           data=json.dumps({"type": "signup", "email": email}))
                slow = r.status_code == 429
            except requests.RequestException:
                slow = False
            return A.page(check_email_body(email, again=True, slow=slow))
        err = "Please check your email address."
    body = ('<div class="auth card form"><h1>Send the confirmation link again</h1>'
            '<p class="muted">Type the email you used to create your account. We will send the link again.</p>'
            '<form method="post" class="form"><label>Email<input name="email" type="email" autocomplete="email" required></label>'
            + (f'<div class="form-err" role="alert">{esc(err)}</div>' if err else "")
            + '<button class="btn">Send the link again</button></form><a class="link" href="/login">Back to sign in</a></div>')
    return A.page(body, script=EMAIL_JS)


def keep_place(d, resp):
    """First sign-in after confirming the email: save the place typed at sign-up (if the profile has none yet), then take
    it out of the sign-up record. Any failure just leaves /my-place to ask, as before."""
    u = d.get("user") or {}
    pl = (u.get("user_metadata") or {}).get("place")
    tok, uid = d.get("access_token"), u.get("id")
    if not isinstance(pl, dict) or not tok or not uid:
        return
    f = {k: str(pl.get(k) or "") for k in ("country", "region", "city", "address")}
    f["region_in"] = f["region"]
    place, _ = ak_place.read_place(f)
    try:
        if place:
            r = A.http("GET", "/rest/v1/profiles", tok, params={"user_id": f"eq.{uid}", "select": "country"})
            rows = r.json() if r.ok else None
            if isinstance(rows, list) and not (rows and (rows[0] or {}).get("country")):
                if ak_place.save(place, tok, uid):
                    ak_place.set_cc(resp, place)
        A.http("PUT", "/auth/v1/user", tok, data=json.dumps({"data": {"place": None}}))
    except Exception:  # noqa: BLE001
        pass


HI_PAIRS = (
    ("Your email is confirmed. Sign in to start.", "आपका ईमेल पक्का हो गया। शुरू करने के लिए साइन इन करें।"),
    ("This email link has expired or was already used.", "यह ईमेल लिंक पुराना हो गया है या पहले ही इस्तेमाल हो चुका है।"),
    ("Already confirmed your email? Then just sign in below.", "ईमेल पहले ही पक्का कर चुके हैं? तो नीचे साइन इन करें।"),
    ("Need a new link?", "नया लिंक चाहिए?"),
    ("Send the confirmation link again", "पक्का करने वाला लिंक फिर से भेजें"),
    ("Forgot password? Get a new link", "पासवर्ड भूल गए? नया लिंक लें"),
    ("Your password was changed. Sign in with your new password.", "आपका पासवर्ड बदल गया। नए पासवर्ड से साइन इन करें।"),
    ("That is already your password. Please sign in with it.", "यही आपका पासवर्ड है। इसी से साइन इन करें।"),
    ("Didn't get the email? It can take a few minutes. Look in spam too.",
     "ईमेल नहीं मिला? इसमें कुछ मिनट लग सकते हैं। स्पैम में भी देखें।"),
    ("Send the link again", "लिंक फिर से भेजें"),
    ("See how we keep your data private:", "देखें हम आपकी जानकारी कैसे प्राइवेट रखते हैं:"),
    ("We sent the link again to this address:", "हमने इस पते पर लिंक फिर से भेजा है:"),
    ("Didn't get it? It can take a few minutes.", "नहीं मिला? इसमें कुछ मिनट लग सकते हैं।"),
    (SLOW, "हमने अभी-अभी एक भेजा है। फिर से माँगने से पहले एक मिनट रुकें।"),
    ("If this email has an account, we sent a link to choose a new password to:",
     "अगर इस ईमेल से अकाउंट बना है, तो हमने नया पासवर्ड चुनने का लिंक यहाँ भेजा है:"),
    ("Open the link on this phone soon: it stops working after a while. Look in spam too.",
     "लिंक इसी फ़ोन पर जल्दी खोलें: कुछ समय बाद यह काम नहीं करता। स्पैम में भी देखें।"),
    ("Back to sign in", "साइन इन पर वापस"),
    ("Send it again", "फिर से भेजें"),
    ("Is this address wrong?", "क्या यह पता गलत है?"),
    ("Type it again", "फिर से लिखें"),
    ("Type the email you used to create your account. We will send the link again.",
     "वह ईमेल लिखें जिससे आपने अकाउंट बनाया था। हम लिंक फिर से भेज देंगे।"),
)


def _merge():
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
