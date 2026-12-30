"""Patients outside India (owner 2026-12-08: "some patients are international, from Nepal, Russia ... think like every
continent ... patients should feel happy, and the doctor should not be blamed").

The app was opened as visitors from Russia, Nepal, the USA, the UK, the UAE, Australia, Nigeria, Brazil and Japan
(Playwright with each country's time zone, language and Vercel country header). What was wrong for them, and the fix:
1. "Call 112" everywhere (108 since 2026-12-22). India's number does not reach an ambulance everywhere (USA 911, Nepal 102, UAE 998, Australia 000 ...).
   SOS (from Wikipedia's "List of emergency telephone numbers", read 2026-12-08; only clear entries, the rest keep 112,
   which most mobile phones still route to the local service) + WORLD_JS swap the number on every page, only when the
   visitor's country (Vercel) AND the phone's clock are outside India, so someone in India on a VPN still sees 108.
2. Booking times are India time with no label: a patient in Moscow picking "10:00 AM" meant their own morning. Every
   time box now says "This is India time" with the same moment on their clock, and bookings show "Your time (city)".
3. Medicine reminders came on India time. The phone's time zone goes to the cookie aktz (A.my_tz / A.my_today for the
   medicine pages) and to profiles.tz (/api/tz) for the reminder SQL (migration 20261208100000_patient_time_zone).
   Phones on India time never save anything, so nothing changes for patients in India.
4. Ask AI: questions in other languages got answers the medicine filter could not read. Now the AI writes English
   (LANG_RULE), ak_ai.safe_text checks it, and translate() puts the checked text into the patient's language.
5. /abroad: one page with everything that is different for them. rx_note() under a prescription: the medicine names are
   the ones sold in India, so a local doctor or pharmacist must check them before buying (protects the doctor).
"""
import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import g, request

import ak_app as A
import ak_home
import ak_place
from ak_plus import maybe_user

app = A.app

# Country -> (name, number to call for an ambulance or any emergency). Countries not listed get 112 (here_sos).
SOS = {
    "NP": ("Nepal", "102"), "BD": ("Bangladesh", "999"), "PK": ("Pakistan", "1122"), "MM": ("Myanmar", "192"),
    "AE": ("United Arab Emirates", "998"), "SA": ("Saudi Arabia", "997"), "QA": ("Qatar", "999"), "OM": ("Oman", "9999"),
    "BH": ("Bahrain", "999"), "JO": ("Jordan", "911"), "LB": ("Lebanon", "140"), "IQ": ("Iraq", "122"), "IR": ("Iran", "115"),
    "IL": ("Israel", "101"), "EG": ("Egypt", "123"), "SG": ("Singapore", "995"), "MY": ("Malaysia", "999"),
    "TH": ("Thailand", "1669"), "PH": ("Philippines", "911"), "VN": ("Vietnam", "115"), "CN": ("China", "120"),
    "HK": ("Hong Kong", "999"), "TW": ("Taiwan", "119"), "JP": ("Japan", "119"), "KR": ("South Korea", "119"),
    "US": ("United States", "911"), "CA": ("Canada", "911"), "MX": ("Mexico", "911"), "GB": ("United Kingdom", "999"),
    "AU": ("Australia", "000"), "NZ": ("New Zealand", "111"), "FJ": ("Fiji", "911"), "ZA": ("South Africa", "10177"),
    "TZ": ("Tanzania", "114"), "BR": ("Brazil", "192"), "AR": ("Argentina", "107"), "CL": ("Chile", "131"),
    "CO": ("Colombia", "123"), "PE": ("Peru", "106"), "UA": ("Ukraine", "103"), "UZ": ("Uzbekistan", "103"),
}
SOS_SOURCE = "https://en.wikipedia.org/wiki/List_of_emergency_telephone_numbers"
TZ_RE = re.compile(r"[A-Za-z]+(/[A-Za-z0-9_+-]+){1,2}")


def country():
    return (request.headers.get("x-vercel-ip-country") or "").strip().upper()


def here_sos():
    """(country name, number) for a visitor outside India: where the visitor is (Vercel's country), else the country the
    patient gave for their account (ak_place). The app says 108, India's ambulance number (owner 2026-12-22: "Change
    emergency 112 to 108"); abroad it becomes the country's own number, or 112 where SOS has none (most mobile phones
    send 112 to the local emergency service)."""
    import ak_place
    cc = ak_place.where_cc()
    if not cc or cc == "IN":
        return None
    return SOS.get(cc) or ((ak_place.COUNTRIES.get(cc) or (cc,))[0], "112")


def far(b=None):
    """True for a patient who is (or lives) outside India: visitor's country, the phone's clock, or a foreign number."""
    return bool(A.abroad() or A.my_tz() is not A.TZ or (b and str(b.get("contact_phone") or "").startswith("+")))


# ------------------------------------------------------------------ the script on every page
WORLD_JS = r"""<script>(function(){
var z='';try{z=Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(e){}
if(z&&z.indexOf('/')<0)z=/^(UTC|UCT|GMT|Universal|Zulu|Greenwich)$/.test(z)?'Etc/UTC':'';
var IN=/^Asia\/(Kolkata|Calcutta)$/.test(z),away=new Date().getTimezoneOffset()!==-330;
function ck(n){var m=document.cookie.match(new RegExp('(?:^|; )'+n+'=([^;]*)'));return m?decodeURIComponent(m[1]):''}
/* 1. the phone's time zone: medicine days and reminders follow the patient's own clock */
if(z&&ck('aktz')!==z)document.cookie='aktz='+encodeURIComponent(z)+';path=/;max-age=31536000;samesite=lax';
if(window.AKIN&&z){var sv='';try{sv=localStorage.getItem('aktzs')||''}catch(e){}
 if(sv!==z&&(away||sv))fetch('/api/tz',{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json'},body:JSON.stringify({tz:z})})
  .then(function(r){if(r.ok){try{localStorage.setItem('aktzs',z)}catch(e){}}}).catch(function(){});
 else if(sv!==z){try{localStorage.setItem('aktzs',z)}catch(e){}}}
/* 2. Away from India time the patient reads and picks every time on their own clock; India time is shown under it,
   so patient and clinic both know the moment (owner 2026-12-08). The server already wrote times on this clock when
   window.AKRZ (the zone it used) is this phone's zone; forms get a hidden tz so the server turns it back into India time. */
var city=(z.split('/').pop()||'').replace(/_/g,' ');
var WD=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'],MO=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function p2(n){return (n<10?'0':'')+n}
function hm(h,m){return ((h%12)||12)+':'+p2(m)+' '+(h<12?'AM':'PM')}
function f(d){return WD[d.getDay()]+' '+d.getDate()+' '+MO[d.getMonth()]+', '+hm(d.getHours(),d.getMinutes())}
function fi(d){var x=new Date(d.getTime()+330*60000);return WD[x.getUTCDay()]+' '+x.getUTCDate()+' '+MO[x.getUTCMonth()]+', '+hm(x.getUTCHours(),x.getUTCMinutes())}
function line(lab,c){var s=document.createElement('div');s.className='yt';var a=document.createElement('span');a.textContent=lab;s.appendChild(a);
 s.appendChild(document.createTextNode(c?' ('+c+'): ':': '));var b=document.createElement('b');s.appendChild(b);return [s,b]}
function toLoc(v){var m=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(v||'');if(!m)return v;
 var d=new Date(Date.UTC(+m[1],m[2]-1,+m[3],+m[4],+m[5])-330*60000);
 return d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate())+'T'+p2(d.getHours())+':'+p2(d.getMinutes())}
if(away){
 var mine=window.AKRZ===z;
 document.querySelectorAll('[data-at]').forEach(function(e){var d=new Date(e.getAttribute('data-at'));if(isNaN(d))return;
  var x=mine?line('India time'):line('Your time',city);x[1].textContent=mine?fi(d):f(d);e.appendChild(x[0])});
 document.querySelectorAll('input[type="datetime-local"]').forEach(function(i){
  if(i.getAttribute('data-own'))return;i.setAttribute('data-own','1');
  if(i.value)i.value=toLoc(i.value);if(i.min)i.min=toLoc(i.min);if(i.max)i.max=toLoc(i.max);
  var fm=i.form;if(fm&&!fm.querySelector('input[name="tz"]')){var hd=document.createElement('input');hd.type='hidden';hd.name='tz';hd.value=z;fm.appendChild(hd)}
  var own=document.createElement('span');own.className='yt-own';var ot=document.createElement('span');ot.textContent='Your time';
  own.appendChild(ot);own.appendChild(document.createTextNode(' ('+city+')'));i.parentNode.insertBefore(own,i);
  var x=line('India time'),box=x[0],day=(i.getAttribute('data-day')||'').split('-'),dn=null;
  if(day.length===2){dn=document.createElement('div');dn.className='yt';var dl=document.createElement('span');dl.textContent='Video calls on this day, your time';
   dn.appendChild(dl);dn.appendChild(document.createTextNode(': '));dn.appendChild(document.createElement('b'));box.appendChild(dn)}
  function upd(){var v=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(i.value||'');if(!v){box.hidden=true;return}box.hidden=false;
   var d=new Date(+v[1],v[2]-1,+v[3],+v[4],+v[5]);x[1].textContent=fi(d);
   if(dn){var ist=new Date(d.getTime()+330*60000),Y=ist.getUTCFullYear(),M=ist.getUTCMonth(),D=ist.getUTCDate(),
     a=new Date(Date.UTC(Y,M,D,+day[0])-330*60000),b=new Date(Date.UTC(Y,M,D,+day[1])-330*60000),h=ist.getUTCHours(),bad=h<+day[0]||h>=+day[1];
    dn.lastChild.textContent=hm(a.getHours(),a.getMinutes())+' – '+hm(b.getHours(),b.getMinutes());box.classList.toggle('yt-bad',bad)}}
  var l=i.closest('label')||i,w=l.nextElementSibling;((w&&w.getAttribute('aria-live'))?w:l).insertAdjacentElement('afterend',box);
  i.addEventListener('input',upd);i.addEventListener('change',upd);upd()})}
/* 3. the local emergency number instead of 108 (after the Hindi words are in place) */
var S=window.AKSOS;if(!S||IN)return;
var RX=/(^|[^\d\/.,:₹])108(?!\s?(?:[\d\/.,:]|mg|mm|bpm|kg|%|°))/g,W=/call|emergency|ambulance|कॉल|इमरजेंसी|एम्बुलेंस|आपात/i;
/* other languages (ak_lang): the words are checked in English before they are swapped for the translation */
window.AKSOSFIX=function(en,tx){return W.test(en)?tx.replace(RX,function(m,a){return a+S}):tx};
function fix(root){if(!root||!root.querySelectorAll)return;
 if(root.matches&&root.matches('a[href="tel:108"]'))root.setAttribute('href','tel:'+S);
 root.querySelectorAll('a[href="tel:108"]').forEach(function(a){a.setAttribute('href','tel:'+S)});
 var t=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),n,L=[];while((n=t.nextNode()))if(n.nodeValue.indexOf('108')>=0)L.push(n);
 L.forEach(function(n){var p=n.parentElement,v=n.nodeValue;if(!p||/^(SCRIPT|STYLE|TEXTAREA)$/.test(p.nodeName))return;
  if(p.closest('a[href^="tel:"]')||W.test(v)||(v.trim()==='108'&&p.parentElement&&W.test(p.parentElement.textContent)))n.nodeValue=v.replace(RX,function(m,a){return a+S})})}
var on=false,hi=false;function start(){if(on)return;on=true;fix(document.body);
 new MutationObserver(function(ms){ms.forEach(function(m){m.addedNodes.forEach(function(x){fix(x.nodeType===1?x:x.parentElement)})})}).observe(document.body,{childList:true,subtree:true})}
document.addEventListener('akl',function(){hi=true;start()});
document.addEventListener('DOMContentLoaded',function(){if(!window.AKL||hi)start();else setTimeout(start,4000)});
})();</script>"""

A.CSS_PARTS.append("""
.yt{display:block;margin-top:4px;font-size:13.5px;line-height:1.35;color:#6C5960;font-weight:600}.yt b{color:#2B1B21}
.yt .yt{margin-top:2px}.yt-bad .yt,.yt-bad .yt b{color:#6E1534}
.yt-own{display:block;font-size:13px;font-weight:700;color:#6E1534;margin:0 0 2px}
.upc .yt,.bk .yt{margin:6px 0 0}
.wl{display:flex;flex-direction:column;gap:10px}
.wl-c{display:flex;gap:12px;align-items:flex-start;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px}
.wl-c h3{margin:0 0 4px;font-size:16.5px}.wl-c p{margin:0;color:#4B3A41;line-height:1.45}
.wl-i{flex:none;width:40px;height:40px;border-radius:12px;background:#FBEEF2;color:#8E1C42;display:grid;place-items:center;font-size:20px}
.wl-sos{margin-top:8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.wl-tab{width:100%;border-collapse:collapse;margin-top:8px;font-size:14.5px}.wl-tab td{padding:6px 4px;border-top:1px solid var(--line)}.wl-tab td+td{text-align:right;font-weight:800}
.rx-far{margin-top:10px;background:#FFF8F4;border:1px solid #F0D9E0;border-radius:14px;padding:10px 12px;color:#4B3A41;font-size:14.5px;line-height:1.45}
""")
A.PAGE_ICONS["/abroad"] = ak_home.I_GLOBE
A.PAGE_SUBS["/abroad"] = "Video calls, times, payment and emergencies for patients in other countries."


@app.after_request
def world_inject(resp):
    """Adds WORLD_JS to every full page (runs before ak_app.lang_inject, which then adds the Hindi script after it)."""
    try:
        if resp.mimetype != "text/html" or resp.direct_passthrough or resp.status_code >= 500 or g.get("lock_page"):
            return resp
        b = resp.get_data(as_text=True)
        if "</header>" not in b or "</body>" not in b or "window.AKIN" in b:
            return resp
        s = here_sos()
        flags = ("window.AKIN=1;" if getattr(g, "user", None) else "window.AKIN=0;") + (f'window.AKSOS="{s[1]}";' if s else "")
        flags += f'window.AKRZ="{A.my_tz().key}";'  # the zone the server wrote this page's times in
        resp.set_data(b.replace("</body>", f"<script>{flags}</script>{WORLD_JS}</body>", 1))
    except Exception:
        pass
    return resp


# ------------------------------------------------------------------ the phone's time zone
@app.post("/api/tz")
@A.authed
def api_tz():
    """The phone tells the app its time zone; medicine reminders then come on that clock. India time saves nothing."""
    z = str((request.get_json(silent=True) or {}).get("tz") or "")[:64]
    z = "Etc/UTC" if z in ("UTC", "UCT", "GMT", "Universal", "Zulu", "Greenwich") else z
    if not TZ_RE.fullmatch(z):
        return app.response_class('{"error":"bad time zone"}', status=400, mimetype="application/json")
    try:
        zz = ZoneInfo(z)
    except Exception:
        return app.response_class('{"error":"bad time zone"}', status=400, mimetype="application/json")
    val = None if datetime.now(zz).utcoffset() == datetime.now(A.TZ).utcoffset() else z
    try:
        A.db("POST", "profiles", params={"on_conflict": "user_id"}, body={"user_id": g.user["id"], "tz": val},
             prefer="resolution=merge-duplicates,return=minimal")
    except A.Fail:
        return app.response_class('{"error":"not saved"}', status=502, mimetype="application/json")
    return app.response_class(json.dumps({"ok": True, "tz": val}), mimetype="application/json")


# ------------------------------------------------------------------ Ask AI in the patient's own language
LANG_RULE = ("\n\nPATIENTS FROM OTHER COUNTRIES: if the question is written in a language other than English, Hindi or Hinglish "
             "(for example Nepali, Russian, Arabic, Urdu, Bengali, Tamil, French or Spanish), write your whole answer in simple "
             "English, because the app checks it for safety and then translates it for them. "
             "At the very end, after the NEXT line, add one more line: LANG: and the English name of the language the question "
             "was written in (for example LANG: Russian, or LANG: English).")
_LANG_LINE = re.compile(r"(?im)^[ \t*_`]*LANG[ \t]*:[ \t]*([A-Za-z][A-Za-z ()-]{1,30}?)[ \t*_`.]*$\n?")
HOME_LANGS = ("english", "hindi", "hinglish", "")


def spoke_note(spoke):
    if spoke in ("English", "Hindi"):
        return f"(The person spoke this aloud in {spoke}. Reply in {spoke}.)\n"
    return f"(The person spoke this aloud in {spoke}.)\n"


def pop_lang(text):
    """Takes the LANG: line out of the AI's answer. Returns (answer, language name or "")."""
    lang = ""
    for m in _LANG_LINE.finditer(text or ""):
        lang = m.group(1).strip()
    return _LANG_LINE.sub("", text or "").rstrip(), lang


TRANSLATE_SYS = ("Translate this answer from a health app into {lang}, for a patient. Translate only: keep the meaning exactly, "
                 "do not add, remove or soften anything, and never add a medicine, home remedy, supplement or dose. Keep **bold** "
                 "markers, line breaks, bullet points, numbers, units and phone numbers exactly as they are. Reply with the "
                 "translation only.")
NOT_TRANSLATED = "(We could not translate this answer right now, so it is shown in English.)"


def translate(text, lang):
    """The already-checked English answer in the patient's language (Nepali, Russian ...); English and Hindi stay as they are."""
    lang = re.sub(r"[^A-Za-z ()-]", "", lang or "").strip()[:30]
    if not text or lang.lower() in HOME_LANGS:
        return text
    key = os.environ.get("GEMINI_API_KEY")
    out = ""
    if key:
        body = {"systemInstruction": {"parts": [{"text": TRANSLATE_SYS.format(lang=lang)}]},
                "contents": [{"role": "user", "parts": [{"text": text}]}], "generationConfig": {"maxOutputTokens": 3000}}
        for model in ("gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-flash-latest"):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key, "content-type": "application/json"}, json=body, timeout=(6, 25))
            except requests.RequestException:
                continue
            if r.ok:
                parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                out = "".join(p.get("text", "") for p in parts).strip()
                if out:
                    break
            elif r.status_code not in (404, 429, 500, 503):
                break
    if not out:
        return text + "\n\n" + NOT_TRANSLATED
    import ak_ai
    return ak_ai.safe_text(out, ak_ai.own_med_names())  # one more check on the translated words


# ------------------------------------------------------------------ under a prescription
def rx_note(b, n):
    """Visit notes with medicines, for a patient outside India: the names are Indian; a local doctor or pharmacist checks."""
    if not (n or {}).get("medicines") or not far(b):
        return ""
    return ('<div class="rx-far"><b>Outside India?</b> <span>The medicine names here are the ones sold in India. '
            "Before you buy anything, show this prescription to a local doctor or pharmacist: the name, the strength "
            "or the rules can be different in your country.</span></div>")


# ------------------------------------------------------------------ /abroad
def _card(icon, title, text):
    return f'<div class="wl-c"><span class="wl-i" aria-hidden="true">{icon}</span><div><h3>{title}</h3>{text}</div></div>'


@app.get("/abroad")
@maybe_user
def abroad_page():
    signed = bool(g.user)
    here = here_sos()
    now_in = A.now()
    sos = ('<div class="wl-sos"><span>You seem to be in</span> <b>' + A.esc(here[0]) + "</b>. "
           f'<a class="btn emergency sm" href="tel:{here[1]}"><span>Call</span> {here[1]}</a></div>') if here else ""
    table = "".join(f'<tr><td data-cc="{cc}">{A.esc(nm)}</td><td>{num}</td></tr>'  # data-cc: the country's name in the app's language (LG_JS)
                    for cc, (nm, num) in sorted(SOS.items(), key=lambda kv: kv[1]))
    book = "/telehealth" if signed else "/login?mode=up"
    body = (
        "<h2>Patients outside India</h2>"
        '<p class="muted">You can see our doctors by video call from any country. This is what works differently for you.</p>'
        '<div class="wl">'
        + _card("📹", "Video call from any country",
                f'<p><span>An international video call costs</span> <b class="fee">{ak_place.price(A.INTL_FEE)}</b> <span>with Dr. Anil Kapoor or with Dr. Siddharth Kapoor (dentist).</span> '
                "<span>You book and pay in the app, and the call happens inside the app at your booked time.</span></p>"
                + ak_place.money_note())
        + _card("🕒", "Book in your own time",
                "<p>When your phone is not on India time, you choose the time on your own clock. The app shows India time "
                "(IST, GMT+5:30) next to it, and the clinic sees both. You can book a doctor from 11:00 AM to 1:00 PM and "
                "from 3:00 to 5:00 PM India time; the booking form shows these times on your clock.</p>"
                f'<p class="sm" style="margin-top:6px"><span>Time in India now:</span> <b>{A.t12(now_in.strftime("%H:%M"))}</b></p>'
                f'<div data-at="{now_in.isoformat()}"></div>')
        + _card("💳", "Paying",
                "<p>You pay in Indian rupees, by card, UPI or net banking. Your bank changes it into your money. If your card is "
                "refused, ask your bank to allow international payments, or write to us on the Feedback page.</p>")
        + _card("🚑", "In an emergency",
                "<p>Call your local emergency number. Do not wait for a video call: our doctors cannot send help to you.</p>"
                + sos
                + '<details style="margin-top:8px"><summary class="link">Emergency numbers in other countries</summary>'
                f'<table class="wl-tab">{table}</table>'
                '<p class="muted sm">In most other countries, 112 works from a mobile phone. '
                f'<a class="link" href="{SOS_SOURCE}" rel="noopener" target="_blank">Source</a></p></details>')
        + _card("💊", "Medicines and prescriptions",
                "<p>Our doctors are registered in India, and the medicine names in their prescriptions are the ones sold in India. "
                "In your country the same medicine may have another name or strength, or may need a local prescription. Show "
                "the prescription to a local doctor or pharmacist before you buy anything.</p>")
        + _card("🩺", "What a video call can do",
                "<p>A video call is good for advice, test reports and follow-ups. It cannot replace an examination. If the "
                "doctor asks for a test or a check-up, get it done near you and add the report in the app.</p>")
        + _card("⏰", "Medicine reminders on your clock",
                "<p>Medicine reminders come at the time on your phone's clock, wherever you are. After you travel, open the "
                "app once so it knows your new time.</p>")
        + _card("🗣️", "Your language",
                "<p>The app is in English and Hindi. You can ask the AI helper in your own language, for example Nepali, "
                "Russian or Arabic, and it answers in your language.</p>")
        + _card("📱", "Your phone number",
                "<p>Write your mobile number with + and your country code, for example +977 for Nepal, +7 for Russia or "
                "+971 for the UAE.</p>")
        + "</div>"
        f'<div class="row" style="margin-top:14px"><a class="btn" href="{book}">Book an international video call</a>'
        f'<a class="btn ghost" href="{"/helper" if signed else "/login"}">Ask the AI helper</a></div>')
    return A.page(body, "/doctor", signed)


# ------------------------------------------------------------------ Hindi
WORDS = (
    ("Your time", "आपका समय"),
    ("This is India time.", "यह भारत का समय है।"),
    ("India time", "भारत का समय"),
    ("Video calls on this day, your time", "इस दिन वीडियो कॉल, आपके समय में"),
    ("Video calls are from 9 AM to 8 PM India time.", "वीडियो कॉल भारत के समय से सुबह 9 बजे से रात 8 बजे तक होती हैं।"),
    ("Patients outside India", "भारत से बाहर के मरीज़"),
    ("Video calls, times, payment and emergencies for patients in other countries.",
     "दूसरे देशों के मरीज़ों के लिए वीडियो कॉल, समय, भुगतान और इमरजेंसी।"),
    ("You can see our doctors by video call from any country. This is what works differently for you.",
     "आप किसी भी देश से वीडियो कॉल पर हमारे डॉक्टरों को दिखा सकते हैं। आपके लिए ये बातें अलग हैं।"),
    ("Video call from any country", "किसी भी देश से वीडियो कॉल"),
    ("An international video call with Dr. Anil Kapoor costs", "डॉ. अनिल कपूर के साथ अंतरराष्ट्रीय वीडियो कॉल की फ़ीस है"),
    ("You book and pay in the app, and the call happens inside the app at your booked time.",
     "आप ऐप में बुक करके भुगतान करते हैं, और कॉल आपके बुक किए समय पर ऐप के अंदर ही होती है।"),
    ("Times are India time", "समय भारत का है"),
    ("All booking times are India time (IST, GMT+5:30). Under every booking and every time box, the app also shows the same "
     "time on your phone's clock.",
     "बुकिंग के सारे समय भारत के समय (IST, GMT+5:30) में हैं। हर बुकिंग और हर समय वाले बॉक्स के नीचे ऐप वही समय आपके फ़ोन की घड़ी के "
     "हिसाब से भी दिखाता है।"),
    ("Time in India now:", "भारत में अभी का समय:"),
    ("Paying", "भुगतान"),
    ("You pay in Indian rupees, by card, UPI or net banking. Your bank changes it into your money. If your card is refused, "
     "ask your bank to allow international payments, or write to us on the Feedback page.",
     "आप भारतीय रुपये में कार्ड, UPI या नेट बैंकिंग से भुगतान करते हैं। आपका बैंक इसे आपकी मुद्रा में बदल देता है। अगर कार्ड न चले, तो "
     "अपने बैंक से अंतरराष्ट्रीय भुगतान चालू करने को कहें, या फ़ीडबैक पेज पर हमें लिखें।"),
    ("In an emergency", "इमरजेंसी में"),
    ("Call your local emergency number. Do not wait for a video call: our doctors cannot send help to you.",
     "अपने देश का इमरजेंसी नंबर कॉल करें। वीडियो कॉल का इंतज़ार न करें: हमारे डॉक्टर आप तक मदद नहीं भेज सकते।"),
    ("You seem to be in", "लगता है आप यहाँ हैं:"),
    ("Call", "कॉल करें"),
    ("Emergency numbers in other countries", "दूसरे देशों के इमरजेंसी नंबर"),
    ("In most other countries, 112 works from a mobile phone.", "ज़्यादातर दूसरे देशों में मोबाइल फ़ोन से 112 काम करता है।"),
    ("Source", "स्रोत"),
    ("Medicines and prescriptions", "दवाएँ और पर्चे"),
    ("Our doctors are registered in India, and the medicine names in their prescriptions are the ones sold in India. In your "
     "country the same medicine may have another name or strength, or may need a local prescription. Show the prescription "
     "to a local doctor or pharmacist before you buy anything.",
     "हमारे डॉक्टर भारत में रजिस्टर्ड हैं, और उनके पर्चे में दवाओं के नाम वही हैं जो भारत में बिकते हैं। आपके देश में वही दवा किसी दूसरे "
     "नाम या ताक़त में हो सकती है, या उसके लिए वहाँ का पर्चा चाहिए हो सकता है। कुछ भी ख़रीदने से पहले पर्चा अपने यहाँ के "
     "डॉक्टर या फ़ार्मासिस्ट को दिखाएँ।"),
    ("What a video call can do", "वीडियो कॉल से क्या हो सकता है"),
    ("A video call is good for advice, test reports and follow-ups. It cannot replace an examination. If the doctor asks for "
     "a test or a check-up, get it done near you and add the report in the app.",
     "वीडियो कॉल सलाह, जाँच रिपोर्ट और फ़ॉलो-अप के लिए अच्छी है। यह शारीरिक जाँच की जगह नहीं ले सकती। अगर डॉक्टर कोई जाँच या "
     "चेक-अप कहें, तो अपने पास करवाएँ और रिपोर्ट ऐप में जोड़ें।"),
    ("Medicine reminders on your clock", "आपकी घड़ी पर दवा के रिमाइंडर"),
    ("Medicine reminders come at the time on your phone's clock, wherever you are. After you travel, open the app once so it "
     "knows your new time.",
     "आप जहाँ भी हों, दवा के रिमाइंडर आपके फ़ोन की घड़ी के समय पर आते हैं। सफ़र के बाद ऐप एक बार खोलें ताकि उसे आपका नया समय पता चले।"),
    ("Your language", "आपकी भाषा"),
    ("The app is in English and Hindi. You can ask the AI helper in your own language, for example Nepali, Russian or Arabic, "
     "and it answers in your language.",
     "ऐप अंग्रेज़ी और हिंदी में है। आप AI हेल्पर से अपनी भाषा में पूछ सकते हैं, जैसे नेपाली, रूसी या अरबी, और वह आपकी भाषा में जवाब देता है।"),
    ("Your phone number", "आपका फ़ोन नंबर"),
    ("Write your mobile number with + and your country code, for example +977 for Nepal, +7 for Russia or +971 for the UAE.",
     "अपना मोबाइल नंबर + और अपने देश के कोड के साथ लिखें, जैसे नेपाल के लिए +977, रूस के लिए +7 या UAE के लिए +971।"),
    ("Book an international video call", "अंतरराष्ट्रीय वीडियो कॉल बुक करें"),
    ("Ask the AI helper", "AI हेल्पर से पूछें"),
    ("Outside India?", "भारत से बाहर हैं?"),
    ("The medicine names here are the ones sold in India. Before you buy anything, show this prescription to a local "
     "doctor or pharmacist: the name, the strength or the rules can be different in your country.",
     "यहाँ दवाओं के नाम वही हैं जो भारत में बिकते हैं। कुछ भी ख़रीदने से पहले यह पर्चा अपने यहाँ के डॉक्टर या फ़ार्मासिस्ट को "
     "दिखाएँ: आपके देश में नाम, ताक़त या नियम अलग हो सकते हैं।"),
    ("Living outside India? Read this first →", "भारत से बाहर रहते हैं? पहले यह पढ़ें →"),
    (NOT_TRANSLATED, "(अभी यह जवाब अनुवाद नहीं हो सका, इसलिए अंग्रेज़ी में दिखाया गया है।)"),
)
ak_home.HI = json.dumps({**json.loads(ak_home.HI), **{ak_home._hash(en): hi for en, hi in WORDS}}, ensure_ascii=False, separators=(",", ":"))
