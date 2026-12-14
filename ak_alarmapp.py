"""The loud medicine alarm of the Android app (owner 2026-12-14: "whatever I am doing, the phone is locked, I am watching
a movie or YouTube, the alarm should come at once ... the page should open by itself").

A website cannot ring or open itself over other apps (phones block that for every website, so no advert or scam page
can take over the screen). The Android app (android/, site.akhealthcare.app, from version 1.1.0) can: it keeps its
own alarm clock. This file is the website's half:

- The app opens the site with ?akapp=1, so the site remembers (cookie `akapp`) that it runs inside the app, and the
  reminders card on /meds and Me shows "Turn on the loud alarm".
- POST /alarm/phone makes a private key for this phone (database alarm_new(); only its hash is stored) and hands it to
  the app with an intent link (akalarm://link?t=...). The app then reads the medicine times itself with that key
  (alarm_schedule), sets real alarms on the phone, rings a siren on the alarm volume and shows the red alarm screen,
  also over other apps when the patient allows it. "✓ I took it" on the phone ticks the dose (alarm_taken).
- "Phones with the loud alarm" lists the patient's phones; Remove stops a lost phone at its next check.
- send_dose_reminders() (ak_app) skips the web push at the dose time for patients whose alarm phone checked in within
  26 hours (alarm_live), so the same dose does not ring twice. The "Did you take it?" push 30 minutes later still comes.
"""
import json
import re
import urllib.parse
from datetime import datetime

from flask import g, request

import ak_app as A

app = A.app
esc = A.esc
PKG = "site.akhealthcare.app"
FALLBACK = "https://akhealthcare.site/install"
A.TAB_GROUPS["/health"] = A.TAB_GROUPS["/health"] + ("alarm",)
A.PAGE_ICONS["/alarm/phone"] = A.PAGE_ICONS["/meds"]
A.PAGE_SUBS["/alarm/phone"] = "Rings at each dose time, even over other apps."
A.CSS_PARTS.append(
    ".alarmapp{margin:10px 0 4px;padding:12px;border:2px solid var(--accent);border-radius:14px;background:#FFF5F5}"
    ".alarmapp h4{margin:0 0 4px;font-size:1.05em}.alarmapp .mlist{margin-top:8px}"
    ".alarmapp .aph{display:flex;align-items:center;gap:8px;justify-content:space-between;padding:6px 0;border-top:1px solid var(--line)}"
    ".alarmapp .aph form{margin:0}.alarmapp .on{color:#6E1534;font-weight:700}")


def intent(path, **q):
    """A link that opens the Android app's alarm screen (Chrome turns intent:// links into the app)."""
    qs = ("?" + urllib.parse.urlencode(q)) if q else ""
    return (f"intent://{path}{qs}#Intent;scheme=akalarm;package={PKG};"
            f"S.browser_fallback_url={urllib.parse.quote(FALLBACK, safe='')};end")


def in_app():
    return request.cookies.get("akapp") == "1" or request.args.get("akapp") == "1"


@app.after_request
def remember_app(resp):
    """The Android app (1.1.0+) opens the site with ?akapp=1: remember it for a year."""
    if request.args.get("akapp") == "1" and request.cookies.get("akapp") != "1":
        resp.set_cookie("akapp", "1", max_age=365 * 86400, samesite="Lax", path="/")
    return resp


def phones():
    try:
        return A.db_get("alarm_devices", select="id,label,made_at,seen_at", order="made_at.desc")
    except Exception:
        return []


def when(ts):
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(A.TZ)
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%b')}, {A.t12(d.strftime('%H:%M'))}"


def card():
    """Shown inside the reminders card (/meds, Me): only in the Android app, or when the patient has alarm phones."""
    if not getattr(g, "user", None):
        return ""
    ps = phones()
    here = in_app()
    if not ps and not here:
        return ""
    out = ['<div class="alarmapp" id="loud-alarm"><h4>🚨 Loud alarm on this phone</h4>'
           '<p class="sm">At each dose time the AK Healthcare app rings a siren with your name and opens the alarm screen by itself, '
           'even when the app is closed, the phone is locked or you are watching something else.</p>']
    if here and request.cookies.get("akalarm") == "1" and ps:
        out.append('<p class="sm on">✓ The loud alarm is on for this phone.</p>'
                   f'<div class="row"><a class="btn ghost sm" href="{esc(intent("open"))}">Alarm settings on this phone</a></div>')
    elif here:
        out.append('<form method="post" action="/alarm/phone"><button class="btn">Turn on the loud alarm</button></form>')
    if ps:
        rows = "".join(
            f'<div class="aph"><span><b>{esc(p.get("label") or "Android phone")}</b><br><span class="muted sm">'
            + (f'<span>Last checked</span> {esc(when(p["seen_at"]))}' if p.get("seen_at") else '<span>Not set up yet</span>')
            + f'</span></span><form method="post" action="/alarm/phone/{int(p["id"])}/remove">'
              f'<button class="btn ghost sm">Remove</button></form></div>' for p in ps)
        out.append(f'<details><summary class="link sm"><span>Phones with the loud alarm</span> ({len(ps)})</summary>{rows}'
                   '<p class="muted sm">Remove a phone you lost or gave away. It stops ringing at its next check.</p></details>')
    out.append('</div>')
    return "".join(out)


A.ALARM_APP_CARD = card


def phone_label():
    ua = request.headers.get("User-Agent", "")
    m = re.search(r"Android [\d.]+; ([^;)]+)\)", ua)
    model = m.group(1).strip() if m else ""
    if model in ("K", "") or len(model) > 30:
        model = "Android phone"
    return f"{model}, added {A.now().day} {A.now().strftime('%b')}"


@app.post("/alarm/phone")
@A.authed
def alarm_phone():
    r = A.http("POST", "/rest/v1/rpc/alarm_new", g.user["token"], data=json.dumps({"p_label": phone_label()}))
    tok = r.json() if r.ok else None
    if not (isinstance(tok, str) and re.fullmatch(r"[0-9a-f]{64}", tok)):
        return A.go("/meds#loud-alarm", "Could not turn on the alarm. Please try again.", True)
    link = intent("link", t=tok)
    body = ('<h2>Loud alarm</h2><div class="card">'
            '<p>Opening the alarm settings of the AK Healthcare app.</p>'
            f'<a class="btn" id="alarm-go" href="{esc(link)}">Open the alarm settings</a>'
            '<p class="muted sm">There, allow what the app asks for, then tap Test the alarm.</p>'
            '<p class="muted sm">If nothing opens, update the AK Healthcare app and try again.</p>'
            '<a class="link" href="/meds">Back to my medicines</a></div>')
    resp = A.app.make_response(A.page(body, "health", True, "setTimeout(function(){var a=document.getElementById('alarm-go');if(a)location.href=a.href},400);"))
    resp.headers["Cache-Control"] = "no-store"
    resp.set_cookie("akalarm", "1", max_age=365 * 86400, samesite="Lax", path="/")
    return resp


@app.post("/alarm/phone/<int:pid>/remove")
@A.authed
def alarm_phone_remove(pid):
    A.db("DELETE", "alarm_devices", {"id": f"eq.{pid}"}, prefer="return=minimal")
    resp = A.go("/meds#loud-alarm", "Removed. That phone will not ring any more.")
    if not [p for p in phones() if p["id"] != pid]:
        resp.delete_cookie("akalarm", path="/")
    return resp


def live_users():
    """Patients whose alarm phone checked in within 26 hours (their phone rings the dose itself)."""
    try:
        r = A.http("POST", "/rest/v1/rpc/alarm_live", None, data=json.dumps({"p_secret": A.ak_calls.server_secret()}))
        return set(r.json() or []) if r.ok else set()
    except Exception:
        return set()
