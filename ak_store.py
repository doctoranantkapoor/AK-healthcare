"""Things the app stores need (owner 2026-12-07: "this app should be on Play Store, App Store, Microsoft Store, every store").

- "Delete my account" (/account/delete): Google Play and the App Store both require it inside the app, and Google also
  wants a web page that explains how. Signed in: the form. Signed out: the steps. The database function
  delete_my_account() removes the patient's own health data and closes the sign-in; records the clinic must keep by
  law stay (payments and receipts, doctor's notes, pre-visit form, doctor chats, call records, doctor checks).
  Report files are removed first through Storage (the patient may delete their own files).
"""
import json

import requests
from flask import g, request

import ak_app as A

app = A.app
esc = A.esc

GONE = (
    "Your readings, sugar, medicines and reminders",
    "Your reports and the files you added",
    "Your check-ins, sleep, walking, water, food, periods, health checks, mood checks and vaccines",
    "Your family list, insurance, ABHA and personal details",
    "Your sign-in: this email and password will stop working",
)
KEPT = (
    "Payment receipts, because the law asks the clinic to keep them",
    "Consultation records: the doctor's notes, your chats with the doctor, video call recordings and doctor checks",
)


def _lists():
    li = lambda xs: "".join(f"<li>{x}</li>" for x in xs)
    return (f'<div class="card"><h3>What is deleted</h3><ul class="dl">{li(GONE)}</ul></div>'
            f'<div class="card"><h3>What the clinic keeps</h3><ul class="dl">{li(KEPT)}</ul>'
            '<p class="muted sm">Doctors in India must keep consultation records. Only the clinic can see them.</p></div>')


A.CSS_PARTS.append("""
.dl{margin:0;padding-left:20px;display:grid;gap:6px}
.btn.danger{background:#B42318;box-shadow:none}
.delnote{text-align:center;color:#5C1029;font-weight:700;padding:6px 0}
""")


def account_link():
    """A small link under Sign out on the Me page (owner accounts can't delete themselves here)."""
    if (g.user.get("email") or "").lower() in A.OWNER_EMAILS:
        return ""
    return '<a class="link delnote" href="/account/delete">Delete my account</a>'


@app.get("/account/delete")
def delete_page():
    u = A.session()
    if not u:  # the public page Google asks for: how to delete an account
        body = ("<h2>Delete your account</h2>"
                '<p class="muted">You can delete your AK Healthcare account and your health data inside the app.</p>'
                '<div class="card"><h3>How to delete it</h3><ol class="dl">'
                "<li>Sign in to AK Healthcare.</li><li>Tap Me at the bottom of the screen.</li>"
                "<li>Scroll down and tap Delete my account.</li></ol>"
                '<p class="muted sm">Forgot your password? <a class="link" href="/forgot">Choose a new password</a></p></div>'
                + _lists() + '<a class="btn" href="/login">Sign in</a>')
        return A.page(body, None, False)
    g.user = u
    if (u.get("email") or "").lower() in A.OWNER_EMAILS:
        body = ("<h2>Delete my account</h2>"
                '<div class="card"><p>Owner accounts run the clinic, so they can\'t be deleted from the app.</p></div>'
                '<a class="btn ghost" href="/account">Back</a>')
        return A.page(body, None, True)
    body = ("<h2>Delete my account</h2>"
            '<p class="muted">This can\'t be undone.</p>'
            + _lists()
            + '<div class="card"><p>Want a copy first? <a class="link" href="/export">Download my data</a></p></div>'
            '<form method="post" action="/account/delete" class="card form">'
            '<label class="tick-row" style="flex-direction:row;align-items:center;gap:10px;color:var(--ink)">'
            '<input type="checkbox" name="sure" value="1" required style="width:auto"><span>I understand. Delete my account and my health data.</span></label>'
            '<button class="btn danger">Delete my account</button></form>'
            '<a class="btn ghost" href="/account">Keep my account</a>')
    return A.page(body, None, True)


@app.post("/account/delete")
@A.authed
def delete_do():
    if (g.user.get("email") or "").lower() in A.OWNER_EMAILS:
        return A.go("/account", "Owner accounts can't be deleted from the app.", True)
    if request.form.get("sure") != "1":
        return A.go("/account/delete", "Please tick the box to confirm.", True)
    try:  # report files first (the patient may delete their own files); then the database
        for r in A.db_get("reports", user_id=f"eq.{g.user['id']}", select="file_path"):
            A.drop_file(r.get("file_path"))
        r = A.http("POST", "/rest/v1/rpc/delete_my_account", g.user["token"], data=json.dumps({}))
    except requests.RequestException:
        return A.go("/account/delete", "Something went wrong. Please try again.", True)
    if not r.ok:
        return A.go("/account/delete", "Something went wrong. Please try again.", True)
    resp = A.go("/", "Your account has been deleted.")
    A.clear_session(resp)
    for k in ("akstaff", "lk", "seeded"):
        resp.delete_cookie(k)
    return resp


A.PAGE_ICONS.setdefault("/account/delete", "M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6")


# ------------------------------------------------------------------ install on any phone, tablet or computer
# (owner 2026-12-07: "App can be used on everything like iPad, laptop, desktop, Samsung phone, Nokia phone, every phone")
DEVICES = (
    ("ios", "iPhone or iPad", (
        "Open akhealthcare.site in Safari.",
        "Tap the Share button (a square with an arrow).",
        "Tap Add to Home Screen, then tap Add.",
        "Open AK Healthcare from your Home Screen. Reminders work only when you open it from there.",
    )),
    ("android", "Android phone or tablet: Samsung, Nokia, Xiaomi, Vivo, Oppo, OnePlus, Realme, Motorola and others", (
        "Open akhealthcare.site in Chrome.",
        "Tap the menu (three dots) at the top right.",
        "Tap Install app or Add to Home screen.",
        "In Samsung Internet, tap the menu (three lines), then Add page to, then Home screen.",
    )),
    ("win", "Windows laptop or computer", (
        "Open akhealthcare.site in Chrome or Edge.",
        "Click the Install icon at the right end of the address bar.",
        "Or open the browser menu and choose Install AK Healthcare.",
        "The app gets its own window and a place in the Start menu.",
    )),
    ("mac", "Mac", (
        "In Safari, open akhealthcare.site, then choose File, then Add to Dock.",
        "In Chrome, click the Install icon at the right end of the address bar.",
    )),
)

INSTALL_JS = """<script>(function(){
var ua=navigator.userAgent,d=document,k=/iPhone|iPad|iPod/.test(ua)||(/Macintosh/.test(ua)&&navigator.maxTouchPoints>1)?'ios':/Android/.test(ua)?'android':/Windows/.test(ua)?'win':/Macintosh/.test(ua)?'mac':'';
var el=k&&d.getElementById('dv-'+k);if(el){el.open=true;el.parentNode.insertBefore(el,el.parentNode.firstChild);}
var b=d.getElementById('instb'),c=d.getElementById('instc'),done=d.getElementById('instd'),ev=null;
if(matchMedia('(display-mode: standalone)').matches||navigator.standalone){done.hidden=false;}
addEventListener('beforeinstallprompt',function(e){e.preventDefault();ev=e;c.hidden=false;});
b.onclick=function(){if(!ev)return;ev.prompt();ev.userChoice.then(function(r){if(r.outcome==='accepted'){c.hidden=true;done.hidden=false;}ev=null;});};
addEventListener('appinstalled',function(){c.hidden=true;done.hidden=false;});
})();</script>"""


@app.get("/install")
def install_page():
    u = A.session()
    if u:
        g.user = u
    li = lambda xs: "".join(f"<li>{x}</li>" for x in xs)
    devs = "".join(f'<details class="card" id="dv-{k}"><summary><b>{t}</b></summary><ol class="dl">{li(steps)}</ol></details>'
                   for k, t, steps in DEVICES)
    body = ("<h2>Install the app</h2>"
            '<p class="muted">Put AK Healthcare on your phone, tablet or computer. It opens like any other app.</p>'
            '<div class="card" id="instd" hidden><p>AK Healthcare is installed on this device.</p></div>'
            '<div class="card" id="instc" hidden><h3>Install on this device</h3>'
            '<p class="muted sm">One tap. No app store needed.</p>'
            '<button class="btn" type="button" id="instb">Install AK Healthcare</button></div>'
            '<div class="hsec">Steps for your device</div>' + f'<div>{devs}</div>'
            '<p class="muted sm">It is free to install. Your sign-in, readings and medicines are the same on every device.</p>')
    return A.page(body, "/account" if u else None, bool(u), INSTALL_JS)


A.PAGE_ICONS.setdefault("/install", "M12 3v12M7 10l5 5 5-5M5 21h14")
