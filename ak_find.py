"""Find anything, and a back link on inner pages (organization run 2026-12-20).

Owner 2026-12-20: "मुझे चाहिए ये देखो कि हमारा ऐप ज़्यादा ऑर्गेनाइज्ड है बाकी हेल्थ केयर ऐप से।" (make our app more organized
than other health apps). Measured: 125 patient pages, none deeper than 3 taps, but 67 inner pages had no way back on an
installed app (no browser back button there), and nothing listed the whole app in one place.
- `/find` (🔍 in the header, signed-in only): every part of the app in labelled groups, with a search box. Typing filters
  the rows by their words (English or Hindi on screen) plus extra words people use (`KEYS`: "bp", "dawa", "parchi" …).
  Each row is listed once. Owners and reception also get the clinic's rows. Idea from MyChart's menu (every activity in
  categories, with a search field) and the NHS App.
- `back(body)`: "← <the page it belongs to>" at the top of inner pages (NHS design system back link, top left, plain
  words). The parent comes from the hubs: My health groups, the Doctor tab's groups, Me, the owners' Clinic list.
  Since 2026-12-21 (owner: "Add the back link and rename Visits to My bookings") also on the booking pages and lists:
  a booking → My bookings, My bookings / video call / X-ray and ultrasound → Doctor, a doctor's own page → Our doctors,
  the clinic's bookings list → Home. Not on the "Check your booking" step (its Change button goes back with the choice
  kept), receipts, tab pages, gates, calls or the alarm, and not where the page already has a Back link.
"""
import json
import re

from flask import g, request

import ak_app as A
import ak_home as H

app = A.app

I_FIND = "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-4.6-4.6"
I_BELL = "M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0"
I_TEXT = "M4 7V5h10v2M9 5v14M7 19h4M14 13v-1h6v1M17 12v7M16 19h2"
I_BIN = "M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v5M14 11v5"


def ico(d):
    return f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{d}"/></svg>'


# Extra words people type for each place (English, Hinglish, Hindi). The row's own words are searched too.
KEYS = {
    "/doctor": "book booking appointment consult consultation doctor ko dikhana डॉक्टर अपॉइंटमेंट बुकिंग दिखाना",
    "/telehealth": "video call online consult phone from home वीडियो कॉल ऑनलाइन",
    "/doctors": "doctor anil siddharth dentist profile qualifications डॉक्टर",
    "/visits": "booking bookings appointment appointments cancel change time बुकिंग अपॉइंटमेंट",
    "/report": "summary print readings for doctor रिपोर्ट",
    "/call-test": "camera microphone mic speaker sound volume internet wifi network test कैमरा माइक आवाज़ इंटरनेट नेटवर्क जाँच",
    "/chat": "message messages chat ask doctor मैसेज चैट",
    "/checks": "doctor check ai answer checked जाँच",
    "/care": "care team emergency contact",
    "/clinic": "clinic address map directions location kapoor clinic palia क्लिनिक पता रास्ता",
    "/scans": "xray x-ray x ray ultrasound sonography scan prepare preparation ready fasting empty stomach full bladder एक्स-रे अल्ट्रासाउंड तैयारी खाली पेट पेशाब",
    "/aftercare": "after treatment tooth extraction filling stitches wound दांत टांके",
    "/articles": "articles read tips learn लेख",
    "/helper": "ask ai question chat bot sawal सवाल पूछें",
    "/vitals": "bp blood pressure pressure heart rate pulse oxygen spo2 weight temperature fever बीपी ब्लड प्रेशर धड़कन वजन बुखार",
    "/sugar": "sugar glucose diabetes meter शुगर डायबिटीज",
    "/meds": "medicine medicines tablet tablets pill dose reminder alarm calendar dawa dawai goli दवा दवाई गोली कैलेंडर",
    "/water": "water drink glasses pani पानी",
    "/food": "food diet meal eat khana खाना",
    "/pulse": "check-in mood feeling today",
    "/sleep": "sleep neend नींद",
    "/move": "walk walking exercise steps activity चलना",
    "/breathe": "breathing breathe calm relax stress anxiety saans सांस",
    "/cycle": "period periods menstrual cycle mc पीरियड माहवारी",
    "/check": "symptom symptoms sick unwell bimar बीमार लक्षण",
    "/check/history": "history saved earlier old result results checkup jaanch jaanch itihas इतिहास पुरानी जाँच नतीजा",
    "/bodymap": "pain hurts body ache dard दर्द",
    "/teeth": "teeth tooth dental dentist photo daant दांत",
    "/shops": "medical store chemist pharmacy shop dawa dawai dukan दवा की दुकान",
    "/bmi": "bmi weight height obesity वजन",
    "/risk": "diabetes sugar risk test",
    "/mind": "mood stress depression anxiety tension mental तनाव",
    "/reports": "reports lab test xray scan upload prescription prescriptions parcha parchi rx doctor notes blood urine रिपोर्ट पर्चा पर्ची नुस्खा लैब खून जाँच",
    "/vaccines": "vaccine vaccination injection tika टीका",
    "/abha": "abha health id",
    "/insurance": "insurance policy claim bima बीमा",
    "/emergency-card": "emergency blood group allergy इमरजेंसी",
    "/journey": "plan goals",
    "/insights": "ai insights summary",
    "/export": "download data backup",
    "/payments": "payment payments receipt bill money paid पैसे रसीद",
    "/family": "family child children parents wife husband परिवार बच्चे",
    "/buddies": "family alert missed dose परिवार",
    "/my-place": "address city country state पता",
    "/language": "language hindi english भाषा हिंदी",
    "/account#rem-card": "notification notifications reminder alarm सूचना",
    "/account#textsize": "text size big letters font बड़े अक्षर",
    "/help": "help faq questions मदद",
    "/feedback": "feedback complaint problem suggestion शिकायत",
    "/privacy": "privacy data safe",
    "/install": "install download app home screen",
    "/account/password": "password change new password sign in security पासवर्ड बदलें",
    "/share": "share whatsapp send friends",
    "/account/delete": "delete remove account",
    "/pricing": "fees fee price cost charges फीस",
    "/refunds": "refund cancel money back पैसे वापस",
    "/abroad": "abroad international outside india nepal foreign विदेश",
    "/manage": "bookings list confirm appointments reception",
    "/dose": "dose calculator child paediatric",
    "/recordings": "recordings video calls",
    "/security": "fingerprint face lock",
}

ASK_AI = ("Ask AI", (("/helper", H.I_CHAT, "Ask a health question", "Type or speak. The AI answers in simple words."),))
BOOK = (
    ("/doctor", H.I_DOCTOR, "Book a doctor", "A video call or a clinic visit with our doctors"),
    ("/telehealth", H.I_VIDEO, "Video call with a doctor", "From home, at the time you book"),
    ("/doctors", H.I_DOCTOR, "Our doctors", "Dr. Anil Kapoor and Dr. Siddharth Kapoor"),
)
MORE = {  # rows only on Find anything, added under these Me groups
    "My account": (("/buddies", H.I_TEAM, "Family alerts", "A family member is told if you miss a dose"),),
    "Settings": (("/account#rem-card", I_BELL, "Reminders and alerts", "Turn on reminders on this phone"),
                 ("/account#textsize", I_TEXT, "Text size", "Make the words bigger")),
    "Help and privacy": (("/account/delete", I_BIN, "Delete my account", "Remove your account from the app"),),
}
ABOUT = ("About us and rules", (
    ("/about", H.I_HEART, "About AK Healthcare", "Who we are and what the app does"),
    ("/pricing", A.I_RUPEE, "Fees and how to pay", "What each visit costs"),
    ("/refunds", A.I_RUPEE, "Refunds and cancelling", "When you get your money back"),
    ("/abroad", H.I_GLOBE, "Patients outside India", "Fees, times and emergency numbers"),
    ("/terms", H.I_DOC, "Terms of use", "The rules for using the app"),
    ("/contact", H.I_MAIL, "Contact us", "How to reach the clinic"),
))


def _clinic():
    """The owners' and reception's rows (no counts), else []."""
    email = (g.user.get("email") or "").lower()
    owner = email in A.OWNER_EMAILS
    if not owner:
        try:
            if not A.db_get("staff", select="email"):
                return []
        except Exception:
            return []
    return [(t, tuple(it[:4] for it in items if it)) for t, items in H.clinic_groups(owner, email in A.FEEDBACK_READERS)]


def groups():
    """Every place in the app for this account: [(title, rows)], each row once (the first group that has it)."""
    dg = H.doctor_groups()
    hg = [(t, H.group_rows(k)) for k, t, *_ in H.HEALTH_GROUPS]
    me = [(t, tuple(items) + MORE.get(t, ())) for t, items, _ in A.me_groups(cards=False)]
    clinic = _clinic()
    out, seen = [], set()
    for t, items in clinic + [("See a doctor", BOOK + tuple(dg[0][1]))] + dg[1:] + [ASK_AI] + hg + me + [ABOUT]:
        keep = []
        for it in items:
            if it and it[0] not in seen:
                seen.add(it[0])
                keep.append(it)
        if keep:
            out.append((t, keep))
    return out


def _key(href):
    return KEYS.get(href) or KEYS.get(href.split("?")[0].split("#")[0], "")


def row(it, extra=False):
    href, d, title, line = it[:4]
    k = it[4] if extra and len(it) > 4 else _key(href)
    kd = ' data-k="' + A.esc(k) + '"' if k else ""
    cls, hid = ("mrow fxr", " hidden") if extra else ("mrow", "")  # extra rows show only while typing
    return (f'<a class="{cls}" href="{href}"{kd}{hid}><span class="mi">{ico(d)}</span>'
            f'<span class="mt"><b>{title}</b><small>{line}</small></span><span class="chev" aria-hidden="true"></span></a>')


# Owner 2026-12-21: "डॉक्टर्स लिख रहा हूँ तो डॉक्टर्स वाला पेज, ये सारे ऑप्शंस उसमें आ जाने चाहिए ... जो भी सर्च करूँ हमारे ऐप में
# वो आ जाना चाहिए। उसमें केवल एक ही पेज की चीज़ें नहीं आनी चाहिए।" So the search also finds things INSIDE pages (each doctor,
# booking with each doctor, X-ray or ultrasound, help answers, after-care sheets, our doctors' articles), shown only while
# typing, and "doctors" finds every "doctor" row (plural or singular, English or Hindi: `fm()` in MATCH_JS).
def extras():
    import ak_care
    out = [
        ("/doctors/anil", H.I_DOCTOR, "Dr. Anil Kapoor", "Doctor · fees, free times and booking", "doctor doctors anil kapoor md medicine डॉक्टर अनिल"),
        ("/doctors/sid", H.I_DOCTOR, "Dr. Siddharth Kapoor", "Dentist · fees, free times and booking", "doctor doctors dentist teeth tooth siddharth डॉक्टर सिद्धार्थ दांत दाँत "
         # treatments on his pad (improvement run 2026-12-29: typing "root canal" or "braces" found nothing)
         "root canal rct filling cleaning scaling braces implant denture crown bridge extraction wisdom gum pyorrhoea whitening "
         "jaw laser रूट कैनाल फिलिंग ब्रेसेस इम्प्लांट नकली मसूड़े"),
        ("/visits?service=anil#book", A.I_CLINIC, "Clinic visit with Dr. Anil Kapoor", "Book a time at Kapoor Clinic", "doctor booking appointment डॉक्टर बुकिंग"),
        ("/visits?service=sid#book", A.I_CLINIC, "Clinic visit with Dr. Siddharth Kapoor", "Book a time at Kapoor Clinic", "doctor dentist teeth booking appointment डॉक्टर बुकिंग दांत"),
        ("/telehealth?doc=sid", H.I_VIDEO, "Video call with Dr. Siddharth Kapoor", "From home, at the time you book", "doctor dentist online डॉक्टर वीडियो कॉल"),
        ("/scans?kind=xray#book", __import__("ak_scans").I_SCANS, "Book an X-ray", "At Kapoor Clinic · pay in cash at the clinic", "xray x-ray x ray एक्स-रे"),
        ("/scans?kind=ultrasound#book", __import__("ak_scans").I_SCANS, "Book an ultrasound", "At Kapoor Clinic · pay in cash at the clinic", "ultrasound sonography अल्ट्रासाउंड"),
        ("tel:108", H.I_HEART, "Call 108", "Emergency ambulance", "emergency ambulance 112 एम्बुलेंस इमरजेंसी"),
    ]
    out += [("/help", H.I_HELP, q, "Help · a quick answer", "help faq मदद") for q, _ in A.HELP_FAQ]
    out += [(f"/aftercare/{k}", s[2], s[0][0], s[1][0], "after care treatment देखभाल") for k, s in ak_care.SHEETS.items()]
    try:
        arts = A.db_get("articles", status="eq.published", select="id,title", order="published_at.desc.nullslast", limit="30")
    except Exception:
        arts = []
    out += [(f"/articles/{a['id']}", H.I_BOOK, A.esc(a["title"]), "Health article by our doctors", "article read लेख") for a in arts]
    return out


# word matching shared by /find and the Home box: "doctors" also finds "doctor", "medicines" "medicine", डॉक्टरों डॉक्टर
MATCH_JS = """function n(s){return(s||'').toLowerCase().replace(/\\s+/g,' ').trim()}
var SUF=['इयाँ','इयों','ियाँ','ियों','याँ','ों','ें','एँ','ओं'];
function fm(x){var f=[x];if(x.length>3){if(/ies$/.test(x))f.push(x.slice(0,-3)+'y');else if(/es$/.test(x))f.push(x.slice(0,-2));if(/s$/.test(x))f.push(x.slice(0,-1))}
SUF.forEach(function(s){if(x.length>s.length+1&&x.slice(-s.length)===s)f.push(x.slice(0,-s.length))});return f}
function hit(h,w){return w.every(function(x){return fm(x).some(function(y){return h.indexOf(y)>=0})})}
function hay(r){return n(r.textContent+' '+(r.getAttribute('data-k')||'')+' '+r.getAttribute('href'))}"""

FIND_JS = """<script>(function(){var q=document.getElementById('fq'),no=document.getElementById('fnone');if(!q)return;
""" + MATCH_JS + """
var R=[].slice.call(document.querySelectorAll('.fgrp .mrow'));
function run(){var w=n(q.value).split(' ').filter(Boolean),any=0;R.forEach(function(r){var ok=w.length?hit(hay(r),w):!r.classList.contains('fxr');r.hidden=!ok;if(ok)any++});
document.querySelectorAll('.fgrp').forEach(function(s){s.hidden=!s.querySelector('.mrow:not([hidden])')});no.hidden=any>0;
try{history.replaceState(null,'',w.length?'/find?q='+encodeURIComponent(q.value):'/find')}catch(e){}}
q.addEventListener('input',run);q.addEventListener('search',run);document.addEventListener('akl',run);
q.form&&q.form.addEventListener('submit',function(e){e.preventDefault();q.blur()});if(q.value)run();})();</script>"""


def sections(frag=False):
    """Every group, then "More in the app" (the extra rows; on the page they show only while typing)."""
    out = "".join(f'<section class="fgrp">{H.sec(t)}<div class="card mlist">{"".join(row(it) for it in items)}</div></section>'
                  for t, items in groups())
    ex = "".join(row(it, True) for it in extras())
    if frag:  # the Home box's copy: nothing hidden, it is filtered there
        ex = ex.replace(" hidden>", ">")
    return out + f'<section class="fgrp fx"{"" if frag else " hidden"}>{H.sec("More in the app")}<div class="card mlist">{ex}</div></section>'


@app.get("/find")
@A.authed
def find_page():
    q = (request.args.get("q") or "")[:60]
    if request.args.get("frag"):  # the rows only, for the Home box (loaded when it is first tapped)
        r = A.make_response(sections(True))
        r.headers["Cache-Control"] = "private, no-store"
        return r
    body = (
        "<h2>Find anything</h2><p class=\"muted\">Every part of the app in one list. Type a word to find it.</p>"
        '<form class="fbox" role="search" action="/find" method="get">'
        f'<label class="sr" for="fq">Find anything</label><span class="fi">{ico(I_FIND)}</span>'
        f'<input type="search" id="fq" name="q" value="{A.esc(q)}" placeholder="Type a word, like doctor, medicine or BP" '
        'autocomplete="off" enterkeyhint="search" maxlength="60"></form>'
        '<div class="card" id="fnone" hidden><p><b>Nothing found for this word.</b></p>'
        '<p class="muted sm">Try another word, or ask your question.</p><div class="row">'
        '<a class="btn" href="/helper">Ask a health question</a><a class="btn ghost" href="/feedback">Tell the clinic what you were looking for</a></div></div>'
        + sections()
        + '<p class="muted sm">In an emergency, call 108. Do not wait for an appointment.</p>'
    )
    return A.page(body, None, True, FIND_JS)


# Home: results right under the box while typing (up to 8, rows whose name has the word first), "See all results" opens
# Find anything. The rows come from /find?frag=1 the first time the box is tapped, so Home itself stays as fast as before.
HOME_JS = """<script>(function(){var q=document.getElementById('hq'),box=document.getElementById('hres'),hold=document.getElementById('hall');if(!q||!box)return;
""" + MATCH_JS + """
var all=null,busy=0;
function load(cb){if(all){cb();return}if(busy)return;busy=1;fetch('/find?frag=1',{credentials:'same-origin'}).then(function(r){return r.ok?r.text():''})
.then(function(t){hold.innerHTML=t;all=[].slice.call(hold.querySelectorAll('.mrow'));busy=0;setTimeout(cb,0)}).catch(function(){busy=0})}
function item(href,b,s){var a=document.createElement('a');a.className='mrow hmore';a.href=href;var m=document.createElement('span');m.className='mt';
var x=document.createElement('b');x.textContent=b;m.appendChild(x);if(s){var y=document.createElement('small');y.textContent=s;m.appendChild(y)}a.appendChild(m);
var c=document.createElement('span');c.className='chev';a.appendChild(c);return a}
function run(){var v=q.value,w=n(v).split(' ').filter(Boolean);if(!w.length){box.hidden=true;box.innerHTML='';return}
load(function(){w=n(q.value).split(' ').filter(Boolean);if(!w.length)return;var seen={},m=[];
all.forEach(function(r){var k=r.getAttribute('href');if(seen[k]||!hit(hay(r),w))return;seen[k]=1;m.push([hit(n(r.querySelector('b').textContent),w)?0:1,m.length,r])});
m.sort(function(a,b){return a[0]-b[0]||a[1]-b[1]});box.innerHTML='';
m.slice(0,8).forEach(function(x){var c=x[2].cloneNode(true);c.hidden=false;box.appendChild(c)});
box.appendChild(m.length?item('/find?q='+encodeURIComponent(q.value),'See all results'):item('/helper','Nothing found for this word.','Ask a health question'));
box.hidden=false})}
q.addEventListener('input',run);q.addEventListener('search',run);q.addEventListener('focus',function(){load(function(){})});
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!box.hidden){box.hidden=true}});})();</script>"""


def home_box():
    """Home: a search box right under the "Good evening, <name>" block (owner 2026-12-20: "उस पूरे ब्लॉक के नीचे आए
    फाइंड एनीथिंग"). Results show under it while typing; pressing search opens Find anything with that word."""
    return ('<form class="fbox fhome" role="search" action="/find" method="get">'
            f'<label class="sr" for="hq">Find anything</label><span class="fi">{ico(I_FIND)}</span>'
            '<input type="search" id="hq" name="q" placeholder="Find anything, like doctor, medicine or BP" '
            'autocomplete="off" enterkeyhint="search" maxlength="60" aria-controls="hres"></form>'
            '<div class="card mlist hres" id="hres" aria-label="Found in the app" hidden></div><div id="hall" hidden></div>'
            + HOME_JS)


def find_btn(path):
    if path == "/":
        return ""  # Home has the search box under the greeting instead
    on = " aria-current=page" if path == "/find" else ""
    return f'<a class="fbtn" href="/find"{on}>{ico(I_FIND)}<span class="sr">Find anything</span></a>'


# ------------------------------------------------------------------ the back link
NO_BACK = {"/", "/doctor", "/health", "/helper", "/account", "/find", "/book",
           "/my-place", "/ai-agree", "/lock", "/login", "/reset", "/forgot", "/language", "/lang-pick"}
NO_BACK_START = ("/booking/", "/call/", "/j/", "/meds/alarm", "/health/", "/lock", "/manage/", "/doctors/", "/scans/",
                 "/notes/", "/chat/") + ("/textsize/", "/lang/")  # a chat has its own "←" back to the chats
SUB = (  # inner pages under a list (regex on the path → parent, parent's name)
    (r"/booking/\d+", "/visits", "My bookings"),  # booking pages: owner said yes 2026-12-21 (only the patient's own)
    (r"/doctors/(?:anil|sid)", "/doctors", "Our doctors"),
    (r"/notes/\d+", "/reports", "Reports"),  # a patient's prescriptions are in My reports (2026-12-28)
    (r"/aftercare/[\w-]+", "/aftercare", "Care at home after treatment"),
    (r"/articles/(?:\d+|new)(?:/edit)?", "/articles", "Health articles"),
    (r"/checks/\d+", "/checks", "Doctor checks"),
    (r"/check/history/\d+", "/check/history", "My health checks"),
    (r"/meds/\d+/edit", "/meds", "My medicines"),
    (r"/insurance/claim", "/insurance", "My insurance"),
    (r"/clinic/settings", "/", "Home"),
    (r"/membership/settings", "/", "Home"),
)
FIX = {"/buddies": ("/meds", "My medicines"), "/membership": ("/account", "Me")}
TAB_NAME = {"/doctor": "Doctor", "/health": "My health", "/account": "Me", "/": "Home"}
# the Me page's rows (A.me_groups reads the database for the membership row, so not called on every page;
# test_find checks this list against the Me page)
ME_PATHS = {"/visits", "/payments", "/family", "/my-place", "/membership", "/reports", "/notes", "/emergency-card", "/export",
            "/language", "/security", "/membership/settings", "/help", "/feedback", "/privacy", "/install", "/share", "/account/delete", "/account/password"}
# owners: "Clinic prescriptions" (/notes) and "Patient reports" (/reports/all) are clinic lists, opened from the Bookings
# list; their back link said "← Me" and "← My health" (the patient's places)
OWNER_HOME = {"/notes", "/reports/all"}
_HAS_BACK = re.compile(r'class="(?:link )?back"|class="[^"]*\bback\b|>\s*Back\b|>←')


def parent(path):
    """(href, name) of the page this page belongs to, or None."""
    for rx, href, name in SUB:
        if re.fullmatch(rx, path):
            # a doctor's notes page is under Doctor's notes; the notes writer and other doctor tools stay as they are
            return (href, name)
    if path in NO_BACK or path.startswith(NO_BACK_START):
        return None
    if path in FIX:
        return FIX[path]
    try:
        email = ((g.get("user") or {}).get("email") or "").lower()
    except RuntimeError:  # outside a request (tests)
        email = ""
    owner = email in A.OWNER_EMAILS
    plain = lambda it: it and it[0].split("?")[0].split("#")[0]
    if owner:
        if path in OWNER_HOME:  # the clinic's own lists (detail audit 18, 2026-12-30): back to the clinic list on Home
            return ("/", "Home")
        for t, items in H.clinic_groups(True, email in A.FEEDBACK_READERS):
            if any(plain(it) == path for it in items):
                return ("/", "Home")
    tab = A.tab_of(path)
    doc = any(plain(it) == path for _, items in H.doctor_groups() for it in items)
    if doc and tab == "/doctor":
        return ("/doctor", "Doctor")
    for k, t, *_ in H.HEALTH_GROUPS:
        if any(plain(it) == path for it in H.group_rows(k)):
            return (f"/health/{k}", t)
    if doc:
        return ("/doctor", "Doctor")
    if path in ME_PATHS:
        return ("/account", "Me")
    if tab in TAB_NAME:
        return (tab, TAB_NAME[tab])
    return None


def back(body):
    """Put "← <parent>" at the top of an inner page, unless it already has a way back."""
    try:
        path = request.path
        if path.startswith("/notes/") and not re.fullmatch(r"/notes/\d+", path):
            return body  # the notes writer and its actions are reached from the clinic's booking list: left as they are
        p = parent(path)
        if not p:
            return body
        rest = re.sub(r'^\s*(?:<style>.*?</style>\s*)*', "", body, count=1, flags=re.S)  # skip a page's own styles
        top = rest[:rest.find('<div class="phead">')] if '<div class="phead">' in rest[:1500] else rest[:700]
        if _HAS_BACK.search(top):
            return body
        return f'<div class="row noprint"><a class="link back" href="{p[0]}">← <span>{p[1]}</span></a></div>' + body
    except Exception:
        return body


A.BACK_LINK = back
A.FIND_BTN = find_btn
A.PAGE_ICONS["/find"] = I_FIND

A.CSS_PARTS.append("""
.fbtn{display:inline-flex;align-items:center;justify-content:center;width:38px;height:38px;flex:none;border-radius:999px;border:1px solid var(--line);background:#fff;color:#5C1029;text-decoration:none}
.fbtn svg{width:19px;height:19px}.fbtn[aria-current]{background:#FBEEF2;border-color:#E2A6BA}
.fbtn:focus-visible{outline:3px solid #B71C1C;outline-offset:2px}
.fbox{position:relative;margin:0 0 6px}.fbox .fi{position:absolute;left:14px;top:50%;transform:translateY(-50%);color:#6C5960;display:flex}
.fbox .fi svg{width:20px;height:20px}
.fbox input{width:100%;min-height:52px;font-size:17px;padding:12px 14px 12px 44px;border:1.5px solid #9A8A90;border-radius:16px;background:#fff;color:#2B1B21}
.fbox input:focus{border-color:#8E1C42;outline:3px solid rgba(142,28,66,.18)}
.fgrp[hidden],.fgrp .mrow[hidden]{display:none!important}
.fbox.fhome{margin:14px 0 4px}.fhome input{box-shadow:0 2px 10px rgba(92,16,41,.06)}
.hres{margin:4px 0 10px}.hres[hidden]{display:none!important}.hres .hmore .mt{padding-left:4px}.hres .hmore b{color:#8E1C42}
.card[id]{scroll-margin-top:76px}
.row.noprint>.link.back{font-weight:700}
""")

HI_PAIRS = (
    ("Find anything", "कुछ भी ढूँढें"),
    ("Every part of the app in one list. Type a word to find it.", "ऐप की हर चीज़ एक लिस्ट में। ढूँढने के लिए कोई शब्द लिखें।"),
    ("Type a word, like medicine or BP", "कोई शब्द लिखें, जैसे दवा या बीपी"),
    ("Find anything, like medicine or BP", "कुछ भी ढूँढें, जैसे दवा या बीपी"),
    # 2026-12-21: the search finds things inside pages too
    ("Type a word, like doctor, medicine or BP", "कोई शब्द लिखें, जैसे डॉक्टर, दवा या बीपी"),
    ("Find anything, like doctor, medicine or BP", "कुछ भी ढूँढें, जैसे डॉक्टर, दवा या बीपी"),
    ("More in the app", "ऐप में और"),
    ("See all results", "सारे नतीजे देखें"),
    ("Doctor · fees, free times and booking", "डॉक्टर · फीस, खाली समय और बुकिंग"),
    ("Dentist · fees, free times and booking", "दाँतों के डॉक्टर · फीस, खाली समय और बुकिंग"),
    ("Book a time at Kapoor Clinic", "कपूर क्लिनिक में समय बुक करें"),
    ("Book an X-ray", "एक्स-रे बुक करें"),
    ("Book an ultrasound", "अल्ट्रासाउंड बुक करें"),
    ("At Kapoor Clinic · pay in cash at the clinic", "कपूर क्लिनिक में · पैसे क्लिनिक पर नकद दें"),
    ("Call 108", "108 पर कॉल करें"),
    ("Emergency ambulance", "इमरजेंसी एम्बुलेंस"),
    ("Help · a quick answer", "मदद · छोटा सा जवाब"),
    ("Health article by our doctors", "हमारे डॉक्टरों का सेहत का लेख"),
    ("Nothing found for this word.", "इस शब्द से कुछ नहीं मिला।"),
    ("Try another word, or ask your question.", "कोई और शब्द लिखें, या अपना सवाल पूछें।"),
    ("Tell the clinic what you were looking for", "क्लिनिक को बताएँ कि आप क्या ढूँढ रहे थे"),
    ("Ask AI", "एआई से पूछें"),
    ("Type or speak. The AI answers in simple words.", "लिखें या बोलें। एआई आसान शब्दों में जवाब देता है।"),
    ("Book a doctor", "डॉक्टर की बुकिंग करें"),
    ("A video call or a clinic visit with our doctors", "हमारे डॉक्टरों से वीडियो कॉल या क्लिनिक पर मिलना"),
    ("Video call with a doctor", "डॉक्टर से वीडियो कॉल"),
    ("From home, at the time you book", "घर से, आपके बुक किए समय पर"),
    ("Our doctors", "हमारे डॉक्टर"),
    ("Dr. Anil Kapoor and Dr. Siddharth Kapoor", "डॉ. अनिल कपूर और डॉ. सिद्धार्थ कपूर"),
    ("Family alerts", "परिवार को अलर्ट"),
    ("A family member is told if you miss a dose", "दवा छूटने पर परिवार के किसी सदस्य को बताया जाता है"),
    ("Reminders and alerts", "रिमाइंडर और अलर्ट"),
    ("Turn on reminders on this phone", "इस फ़ोन पर रिमाइंडर चालू करें"),
    ("Text size", "अक्षरों का साइज़"),
    ("Make the words bigger", "अक्षर बड़े करें"),
    ("Delete my account", "मेरा अकाउंट डिलीट करें"),
    ("Remove your account from the app", "ऐप से अपना अकाउंट हटाएँ"),
    ("About us and rules", "हमारे बारे में और नियम"),
    ("About AK Healthcare", "एके हेल्थकेयर के बारे में"),
    ("Who we are and what the app does", "हम कौन हैं और ऐप क्या करता है"),
    ("Fees and how to pay", "फीस और पैसे कैसे दें"),
    ("What each visit costs", "हर विज़िट की फीस"),
    ("Refunds and cancelling", "पैसे वापसी और कैंसल करना"),
    ("When you get your money back", "आपको पैसे कब वापस मिलते हैं"),
    ("Patients outside India", "भारत से बाहर के मरीज़"),
    ("Fees, times and emergency numbers", "फीस, समय और इमरजेंसी नंबर"),
    ("Terms of use", "इस्तेमाल की शर्तें"),
    ("The rules for using the app", "ऐप इस्तेमाल करने के नियम"),
    ("Contact us", "हमसे संपर्क करें"),
    ("How to reach the clinic", "क्लिनिक तक कैसे पहुँचें"),
    # the Doctor tab's groups and My records' parts (2026-12-20)
    ("Your visits", "आपकी विज़िट"),
    ("Talk to your doctor", "डॉक्टर से बात करें"),
    ("At Kapoor Clinic", "कपूर क्लिनिक में"),
    ("Read and learn", "पढ़ें और जानें"),
    ("For your doctor", "डॉक्टर के लिए"),
    ("Papers and IDs", "कागज़ और आईडी"),
    ("Plans and downloads", "प्लान और डाउनलोड"),
    # back link names
    ("Doctor", "डॉक्टर"),
    ("Home", "होम"),
    ("Me", "मैं"),
    ("My medicines", "मेरी दवाएँ"),
    ("Doctor's notes", "डॉक्टर के नोट्स"),
    ("Care at home after treatment", "इलाज के बाद घर पर देखभाल"),
    ("Health articles", "सेहत के लेख"),
    ("Doctor checks", "डॉक्टर की जाँच"),
    ("My insurance", "मेरा बीमा"),
    ("Back to My bookings", "मेरी बुकिंग पर वापस"),
)


def _merge():
    """Add our Hindi only where the app has none yet (existing wording wins)."""
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
