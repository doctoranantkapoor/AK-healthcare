"""My notifications (improvement run 2026-12-30 2:43 AM, detail audit 16; ideas from the NHS App ("Your messages": every
message stays in an inbox, removed ones can be brought back), Australia's 1800MEDICARE (a Notifications tab with each
alert), FollowMyHealth (a badge for new information) and Doctolib (reminders also shown inside the app)).

What was missing (walked in the fake backend: every push the app sends, ak_calls.push_to and its 26 callers):
- A message the app sent ("🧪 Your lab report is ready", "❌ Your booking was cancelled", "📝 Dr. … sent your
  prescription", "📅 New time for your booking" …) lived only on the phone's lock screen. Swiped away, it was gone.
- A patient whose phone never shows them (iPhone without the app on the Home Screen, battery saver, notifications off,
  a new phone) never saw them at all.

Now every message the app sends a patient is also kept in the app for 60 days (newest 200), even when no phone got it:
- /notifications "My notifications": newest first, "New" on unread ones, the time on the patient's own clock; tap one
  to open the page it is about (it is then read); Mark all as read; Remove all (asked first, in the page).
- A bell 🔔 in the header of every signed-in page, with a small gold count of unread messages (loaded after the page,
  remembered for a minute, so pages are not slower), and a row under Me > My account.
- Not kept: medicine-time alarms (Today on My medicines has them), video-call rings, test notifications, and the
  clinic's own messages to owners. A message with the same tag replaces the older one, like the phone does.
Database: public.notifications (migration 20261230090000): own rows to read, mark as read and remove; only the server
adds them (notif_add with the server secret). Delete my account removes them; Download my data includes them.
"""
import json
import re
from datetime import datetime, timezone

from flask import g, request

import ak_app as A
import ak_calls
import ak_find
import ak_home as H
import ak_store
from ak_app import app, authed, esc

TITLE = "My notifications"
LIST = "/notifications"
I_BELL = ak_find.I_BELL
A.PAGE_ICONS[LIST] = I_BELL
SKIP = {"dose", "call", "stop", "ring", "fb"}  # medicine alarms, call rings, feedback for the owners: not kept
KEEP_DAYS = 60

A.CSS_PARTS.append("header.bar .brand{min-width:0;flex:0 1 auto}header.bar .brand>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    "@media (max-width:400px){header.bar .wrap{gap:6px}header.bar .fbtn{width:34px;height:34px}header.bar .lgd summary{padding:6px 8px}}"  # with the bell, a long translated name (Malayalam, Russian …) shortens with … instead of pushing the bar off a small phone
    """
.nbell{position:relative}
.nbell .ndot{position:absolute;top:-4px;right:-5px;min-width:18px;height:18px;padding:0 5px;border-radius:999px;background:#E9A21E;color:#2B1B21;font:800 11px/18px system-ui,sans-serif;text-align:center;box-shadow:0 0 0 2px #fff}
.nlist{padding:0;overflow:hidden}
.nrow{display:flex;gap:10px;align-items:flex-start;padding:13px 14px;border-top:1px solid var(--line);color:inherit;text-decoration:none}
.nrow:first-child{border-top:0}
.nrow:hover{background:#FFF8F4}.nrow:focus-visible{outline:3px solid #B71C1C;outline-offset:-3px}
.nrow .nx{flex:1;min-width:0}
.nrow .nt{display:block;font-weight:600;color:var(--ink)}
.nrow.new .nt{font-weight:800}
.nrow .nb{display:block;color:var(--muted);font-size:14px;margin-top:2px;overflow-wrap:anywhere}
.nrow .nw{display:block;color:var(--muted);font-size:13px;margin-top:4px}
.nrow .nnew{flex:none;align-self:center;font-size:12px;font-weight:800;color:#5C1029;background:#FBEEF2;border-radius:999px;padding:2px 9px}
.nrow.new{background:#FFFBF6}
.ntop{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:4px 0 10px}
""")


# ------------------------------------------------------------------ keeping a copy of each message
def keep(who, data):
    """Called by ak_calls.push_to before it sends: keep a copy of a patient's message (None when not kept)."""
    try:
        who = str(who or "")
        if not who or who == "owners" or not isinstance(data, dict) or data.get("test"):
            return None
        if (data.get("t") or "") in SKIP or not data.get("title"):
            return None
        if "@" in who and not data.get("keep"):  # emails are owners (doctor chats, feedback); a family alert says keep
            return None
        if not A.PAY_SECRET:
            return None
        url = str(data.get("url") or "/")
        if not url.startswith("/") or url.startswith("//"):
            url = "/"
        r = A.http("POST", "/rest/v1/rpc/notif_add", None, data=json.dumps({
            "p_secret": A.PAY_SECRET, "p_who": who, "p_tag": str(data.get("tag") or data.get("t") or "note")[:80],
            "p_kind": str(data.get("t") or "remind")[:20], "p_title": str(data["title"])[:200],
            "p_body": str(data.get("body") or "")[:600], "p_url": url[:300]}))
        return bool(r.ok)
    except Exception:
        return None  # a copy that could not be kept never stops the message itself


ak_calls.KEEP = keep


# ------------------------------------------------------------------ the bell in the header
def for_me():
    """Patients only: clinic accounts get their messages as "owners", which are not kept, so their bell would stay empty."""
    try:
        u = g.get("user")
        if not u:  # public pages (a doctor's page, /clinic …) don't load the user: read the sign-in cookie, no network
            u = A.claims(request.cookies.get("at") or "") or A.session() or {}
        return (u.get("email") or "").lower() not in A.OWNER_EMAILS
    except RuntimeError:  # outside a request (tests)
        return True


def bell(path):
    if not for_me():
        return ""
    on = " aria-current=page" if path == LIST else ""
    return (f'<a class="fbtn nbell" href="{LIST}"{on}>{ak_find.ico(I_BELL)}<span class="sr">My notifications</span>'
            f'<b class="ndot" hidden></b></a>')


_find_btn = A.FIND_BTN
A.FIND_BTN = lambda path: bell(path) + (_find_btn(path) if _find_btn else "")

BELL_JS = """<script>(function(){var b=document.querySelector('.nbell');if(!b)return;var d=b.querySelector('.ndot'),k='aknn';
function show(n){if(n>0){d.textContent=n>9?'9+':String(n);d.hidden=false}else{d.hidden=true}}
var c=null;try{c=JSON.parse(sessionStorage.getItem(k)||'null')}catch(e){}
if(c&&typeof c.n==='number'&&Date.now()-c.t<60000){show(c.n);return}
fetch('/api/notifs/new',{credentials:'same-origin'}).then(function(r){return r.ok?r.json():null}).then(function(j){
if(!j||typeof j.n!=='number')return;show(j.n);try{sessionStorage.setItem(k,JSON.stringify({t:Date.now(),n:j.n}))}catch(e){}}).catch(function(){})})();</script>"""
A.REMIND_JS = A.REMIND_JS + BELL_JS  # REMIND_JS goes on every signed-in page


@app.get("/api/notifs/new")
@ak_calls.api
def api_notifs_new():
    rows = A.db("GET", "notifications", {"select": "id", "read_at": "is.null", "limit": "100"})
    return {"n": len(rows or [])}


# ------------------------------------------------------------------ the list
def when(ts):
    try:
        return A.fmt_dt(ts)
    except Exception:
        return ""


def row(n):
    new = not n.get("read_at")
    body = f'<span class="nb">{esc(n.get("body") or "")}</span>' if n.get("body") else ""
    return (f'<a class="nrow{" new" if new else ""}" href="{LIST}/{int(n["id"])}"><span class="nx">'
            f'<span class="nt">{esc(n.get("title") or "")}</span>{body}<span class="nw">{when(n.get("created_at") or "")}</span></span>'
            + ('<span class="nnew">New</span>' if new else "") + '</a>')


def empty_card():
    return ('<div class="card" id="nempty"><h3>No notifications yet.</h3>'
            '<p class="muted">When the clinic sends you something, like a new prescription, a lab report or a change to '
            'your booking, it appears here.</p></div>')


def help_card():
    return ('<div class="card"><h3>About these messages</h3>'
            f'<p class="muted">Messages stay here for {KEEP_DAYS} days, even if your phone did not show them.</p>'
            '<p class="muted">Medicine reminders are not kept here. Today\'s doses are on My medicines.</p>'
            '<div class="row"><a class="btn ghost sm" href="/meds">My medicines</a>'
            '<a class="btn ghost sm" href="/account#rem-card">Turn on reminders on this phone</a></div></div>')


@app.get(LIST)
@authed
def notifications_page():
    rows = A.db("GET", "notifications", {"select": "id,title,body,url,created_at,read_at", "order": "created_at.desc,id.desc", "limit": "100"}) or []
    unread = sum(1 for n in rows if not n.get("read_at"))
    top = ""
    if rows:
        top = ('<div class="ntop">'
               + (f'<span class="muted"><b>{unread}</b> <span>new</span></span>' if unread else '<span class="muted">All read</span>')
               + ('<form method="post" action="/notifications/read-all"><button class="btn ghost sm" id="nreadall">Mark all as read</button></form>' if unread else "")
               + '</div>')
    lst = f'<div class="card nlist" id="nlist">{"".join(row(n) for n in rows)}</div>' if rows else empty_card()
    clear = ""
    if rows:
        clear = ('<form method="post" action="/notifications/clear" data-ask>'
                 + A.ask("Remove all notifications?", yes="Yes, remove all", note="This cannot be undone.")
                 + '<button class="btn ghost sm" id="nclear">Remove all</button></form>')
    body = (f'<h2>{TITLE}</h2><p class="muted">Messages the app sent you: prescriptions, lab reports, changes to your '
            f'bookings and replies from your doctor.</p>{top}{lst}{help_card()}{clear}')
    script = ("<script>(function(){try{sessionStorage.setItem('aknn',JSON.stringify({t:Date.now(),n:%d}))}catch(e){}"
              "document.querySelectorAll('.nrow').forEach(function(a){a.addEventListener('click',function(){"
              "try{sessionStorage.removeItem('aknn')}catch(e){}})})})();</script>") % unread
    return A.page(body, "account", True, script=script)


@app.get(LIST + "/<int:nid>")
@authed
def notification_open(nid):
    now = datetime.now(timezone.utc).isoformat()
    rows = A.db("PATCH", "notifications", {"id": f"eq.{nid}", "select": "url"}, {"read_at": now}, prefer="return=representation") or []
    if not rows:
        return A.go(LIST, "That notification was not found.", True)
    url = str(rows[0].get("url") or "/")
    if not url.startswith("/") or url.startswith("//") or re.search(r"[\s\\]", url):
        url = "/"
    return A.go(url)


@app.post(LIST + "/read-all")
@authed
def notifications_read_all():
    now = datetime.now(timezone.utc).isoformat()
    A.db("PATCH", "notifications", {"read_at": "is.null"}, {"read_at": now}, prefer="return=minimal")
    return A.go(LIST, "All marked as read.")


@app.post(LIST + "/clear")
@authed
def notifications_clear():
    A.db("DELETE", "notifications", {"id": "gt.0"}, prefer="return=minimal")
    return A.go(LIST, "All notifications removed.")


# ------------------------------------------------------------------ elsewhere in the app
A.EXPORT_TABLES.append(("notifications", "notifications", "created_at.desc"))
ak_store.GONE = ak_store.GONE[:-1] + ("The messages kept in My notifications",) + ak_store.GONE[-1:]
ak_find.ME_PATHS.add(LIST)  # "← Me" at the top
ak_find.KEYS[LIST] = ("notifications notification messages alerts bell inbox reminders sent "
                      "नोटिफ़िकेशन नोटिफिकेशन मैसेज सूचना घंटी")

HI_PAIRS = (
    ("My notifications", "मेरे नोटिफ़िकेशन"),
    ("Messages the app sent you: prescriptions, lab reports, changes to your bookings and replies from your doctor.",
     "ऐप ने आपको जो मैसेज भेजे: पर्चे, लैब रिपोर्ट, बुकिंग में बदलाव और डॉक्टर के जवाब।"),
    ("Messages from the clinic, kept for 60 days", "क्लिनिक के मैसेज, 60 दिन तक रखे जाते हैं"),
    ("new", "नए"),
    ("New", "नया"),
    ("All read", "सब पढ़ लिए"),
    ("Mark all as read", "सबको पढ़ा हुआ करें"),
    ("All marked as read.", "सब पढ़े हुए हो गए।"),
    ("Remove all", "सब हटाएँ"),
    ("Remove all notifications?", "सारे नोटिफ़िकेशन हटा दें?"),
    ("Yes, remove all", "हाँ, सब हटा दें"),
    ("All notifications removed.", "सारे नोटिफ़िकेशन हटा दिए गए।"),
    ("That notification was not found.", "यह नोटिफ़िकेशन नहीं मिला।"),
    ("No notifications yet.", "अभी कोई नोटिफ़िकेशन नहीं।"),
    ("When the clinic sends you something, like a new prescription, a lab report or a change to your booking, it appears here.",
     "जब क्लिनिक आपको कुछ भेजेगा, जैसे नया पर्चा, लैब रिपोर्ट या बुकिंग में बदलाव, तो वह यहाँ दिखेगा।"),
    ("About these messages", "इन मैसेज के बारे में"),
    ("Messages stay here for 60 days, even if your phone did not show them.",
     "मैसेज यहाँ 60 दिन तक रहते हैं, चाहे फ़ोन पर न भी दिखे हों।"),
    ("Medicine reminders are not kept here. Today's doses are on My medicines.",
     "दवा के रिमाइंडर यहाँ नहीं रखे जाते। आज की दवाएँ 'मेरी दवाएँ' में हैं।"),
    ("Turn on reminders on this phone", "इस फ़ोन पर रिमाइंडर चालू करें"),
    ("The messages kept in My notifications", "'मेरे नोटिफ़िकेशन' में रखे मैसेज"),
    ("Notifications are kept for you.", "नोटिफ़िकेशन आपके लिए रखे जाते हैं।"),
    ("Messages the app sends you, like a new prescription or a change to your booking, are also kept under your account for 60 days so you can read them again. Only you can see them. Medicine-time alarms are not kept.",
     "ऐप के भेजे मैसेज, जैसे नया पर्चा या बुकिंग में बदलाव, आपके अकाउंट में 60 दिन तक रखे जाते हैं ताकि आप उन्हें फिर पढ़ सकें। इन्हें सिर्फ़ आप देख सकते हैं। दवा के समय वाले अलार्म नहीं रखे जाते।"),
    # the messages' own fixed titles (the rest of a message keeps its words)
    ("🧪 Your lab report is ready", "🧪 आपकी लैब रिपोर्ट तैयार है"),
    ("📅 Follow-up due", "📅 फ़ॉलो-अप का समय"),
    ("📅 New time for your booking", "📅 आपकी बुकिंग का नया समय"),
    ("❌ Your booking was cancelled", "❌ आपकी बुकिंग कैंसल हो गई"),
    ("📹 Time for your video call", "📹 आपकी वीडियो कॉल का समय"),
    ("Video call in 10 minutes", "10 मिनट में वीडियो कॉल"),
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
