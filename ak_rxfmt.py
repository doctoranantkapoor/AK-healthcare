"""The full prescription format (owner 2026-12-28, Hindi: "उस प्रिस्क्रिप्शन को एकदम प्रिस्क्रिप्शन फॉर्मेशन में बना दो अच्छे से, फुल
प्रिस्क्रिप्शन फॉर्मेशन। तुम एक बार अपोलो का चेक करो ... लोगों को समझ आना चाहिए"; then "जब भी कोई भी प्रिस्क्रिप्शन शेयर करे तो पूरा
प्रिस्क्रिप्शन PDF ... चली जानी चाहिए"; and "प्रिस्क्रिप्शन टेली हेल्थ कॉल में भी दिखना चाहिए").

What an Indian prescription must show (registration number of the doctor, the patient's age, a diagnosis before any
medicine, each medicine's strength, dose, how often and how long, the doctor's name and signature) and what the big
apps add (Apollo 24|7, Practo, Eka: vitals in the patient header, a medicine table, a QR code, the medicine timetable):

- details: age, sex, weight, known allergies and the vitals (BP, pulse, temperature, SpO2, sugar, height) the doctor
  types in the writer (visit_notes.details, migration 20261228130000; only these keys, short texts).
- the medicine table: NAME in capital letters (the strength stays as written), generic name, dose, the Indian
  "1 - 0 - 1" code with the words (Morning · Night), food, how many days and until which date.
- "Rx No. RX-000123", the consultation type, and for a video call the line that it followed a video consultation.
- the doctor's block: name, qualifications, registration, when it was issued, and a QR code that opens
  /rx/check/<signed token>: a public page that says the prescription is real (doctor, date, number, the patient's
  initials, how many medicines). It reads nothing from the database: the facts are in the signed token itself.
- "How to take your medicines": a timetable (Morning, Afternoon, Evening, Night) under the prescription, printable on
  its own.
- Share = the whole prescription as a PDF file (RXPDF_JS): the phone draws the sheet as it looks on screen (pad,
  watermark, QR code) with html2canvas (MIT, public/js/html2canvas.min.js), puts it on A4 pages in a small PDF made
  here, and hands the file to the phone's share sheet (WhatsApp, email ...), or downloads it. Nothing is sent to us.

The doctor's work is not changed: what the doctor typed is shown as typed (only the name part is put in capitals).
"""
import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta

import ak_app as A
from ak_app import app, esc
from flask import request

# (key, label, unit shown in the writer, placeholder)
VITALS = (("bp", "BP", "mmHg", "120/80"), ("pulse", "Pulse", "/min", "78"), ("temp", "Temperature", "°F", "98.6"),
          ("spo2", "SpO₂", "%", "98"), ("sugar", "Sugar", "mg/dL", "110"), ("height", "Height", "cm", "160"))
SEXES = ("Male", "Female", "Other")
UNIT = {"weight": "kg", "height": "cm", "bp": "mmHg", "pulse": "/min", "spo2": "%", "sugar": "mg/dL"}
SLOT4 = (("morning", "Morning", "🌅"), ("afternoon", "Afternoon", "☀️"), ("evening", "Evening", "🌇"), ("night", "Night", "🌙"))


def from_form(f):
    """The details typed in the writer (each a short text; empty ones are left out)."""
    d = {}
    for k in ("age", "sex", "weight") + tuple(v[0] for v in VITALS):
        v = " ".join(str(f.get(f"d_{k}") or "").split())[:30]
        if v:
            d[k] = v
    a = " ".join(str(f.get("d_allergy") or "").split())[:160]
    if a:
        d["allergy"] = a
    return d


def age_hint(b):
    """A family member's age from the booking ("Riya Kapoor (7 years, child)"), to start the writer's Age box."""
    m = re.search(r"\((\d{1,3}\s+(?:years?|months?))", str(b.get("patient_name") or ""))
    return m.group(1) if m else ""


def val(k, v):
    """A typed value with its unit when the doctor typed only the number (HTML)."""
    v = str(v or "").strip()
    if k == "age" and re.fullmatch(r"\d{1,3}", v):
        return f'{esc(v)} <span>years</span>'
    if k == "temp" and re.fullmatch(r"\d{2,3}(?:\.\d)?", v):
        return esc(v) + (" °C" if float(v) < 45 else " °F")
    if k in UNIT and re.fullmatch(r"[\d./ ]+", v):
        return f"{esc(v)} {UNIT[k]}"
    return esc(v)


def age_sex(d):
    bits = [val("age", d["age"]) if d.get("age") else "", f'<span>{esc(d["sex"])}</span>' if d.get("sex") else ""]
    return " / ".join(b for b in bits if b)


def rx_no(bid):
    return f"RX-{int(bid):06d}"


def vitals_html(d):
    """'BP 130/80 mmHg · Pulse 78 /min ...' as chips (only those the doctor typed)."""
    chips = "".join(f'<span class="rxv"><span>{lab}</span> <b>{val(k, d[k])}</b></span>' for k, lab, _, _ in VITALS if d.get(k))
    return f'<div class="rx-sec rx-vits"><small>Vitals</small><div class="rxv-row">{chips}</div></div>' if chips else ""


def allergy_html(text):
    return (f'<div class="rx-alg"><span aria-hidden="true">⚠️</span> <span>Known allergies:</span> <b>{esc(text)}</b></div>'
            if text else "")


def tele_line(b):
    return ('<p class="rx-tele">This prescription was given after a video consultation (telemedicine).</p>'
            if b.get("kind") == "video" else "")


# ------------------------------------------------------------------ medicines
_DOSE = re.compile(r"^\s*(\d+(?:\.\d+)?|½|¼|¾|1½|1/2|1/4)\s*(ml|mL|tab|tabs|tablet|tablets|cap|caps|capsule|capsules|drops?|puffs?)?\b")


def code(m):
    """The Indian '1 - 0 - 1' code (morning - afternoon - night) when the dose is a simple count; else ''."""
    w = set(m.get("when") or [])
    if "sos" in w or "evening" in w or not w & {"morning", "afternoon", "night"}:
        return ""
    dose = str(m.get("dose") or "").strip()
    mm = _DOSE.match(dose) if dose else None
    if dose and not mm:
        return ""
    n = (mm.group(1) + (" ml" if (mm.group(2) or "").lower() == "ml" else "")) if mm else "1"
    return " - ".join(n if k in w else "0" for k in ("morning", "afternoon", "night"))


def start_day(n):
    try:
        return A.parse_ts(n["created_at"]).astimezone(A.TZ).date()
    except Exception:  # noqa: BLE001
        return A.now().date()


def till(m, start):
    try:
        days = int(m.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    return (start + timedelta(days=days - 1)) if days > 0 else None


def day_word(d):
    return d.strftime("%a %d %b").replace(" 0", " ")


def name_html(name):
    """PARACETAMOL 650 mg: the name in capitals, the strength as written."""
    m = re.match(r"^(.*?)(\s+\d.*)?$", str(name or "").strip())
    head, rest = (m.group(1), m.group(2) or "") if m else (name, "")
    return f'<b class="rxn">{esc(head.upper())}</b>{esc(rest)}'


def med_table(meds, start, slots, food):
    """The prescription's medicine table. slots/food are ak_visit.SLOTS and FOOD."""
    if not meds:
        return ""
    rows = ""
    for i, m in enumerate(meds, 1):
        w = m.get("when") or []
        words = " · ".join(f"<span>{lab}</span>" for k, lab, _ in slots if k in w)
        c = code(m)
        when = ((f'<b class="rxc">{c}</b> ' if c else "") + (f"<em>{words}</em>" if words else "")
                + (f' <em class="rxf"><span>{dict(food).get(m["food"], "")}</span></em>' if m.get("food") else ""))
        t = till(m, start)
        long_ = ((f'{int(m["days"])} <span>{"day" if int(m["days"]) == 1 else "days"}</span>'
                  + (f' <small><span>till</span> {day_word(t)}</small>' if t else "")) if m.get("days") else "")
        rows += (f'<li class="rxt-r"><span class="c1"><i>{i}.</i> {name_html(m["name"])}'
                 + (f'<small class="rxg">{esc(m["generic"])}</small>' if m.get("generic") else "")
                 + (f'<small class="rxnote">{esc(m["note"])}</small>' if m.get("note") else "") + "</span>"
                 + f'<span class="c2">{esc(m.get("dose") or "")}</span><span class="c3">{when}</span><span class="c4">{long_}</span></li>')
    return ('<div class="rx-sec rxm"><small><span class="rxsym">℞</span><span>Medicines</span></small>'
            '<ol class="rxt"><li class="rxt-h" aria-hidden="true"><span>Medicine</span><span>Dose</span><span>When</span><span>How long</span></li>'
            + rows + "</ol></div>")


# ------------------------------------------------------------------ the doctor's block and the QR check
def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sig(raw):
    from ak_calls import server_secret  # noqa: PLC0415
    return _b64(hmac.new((server_secret() or "ak").encode(), b"rxck:" + raw.encode(), hashlib.sha256).digest()[:12])


def initials(name):
    w = [x for x in re.split(r"\s+", str(name or "").split("(")[0].strip()) if x[:1].isalpha()]
    return " ".join(x[0].upper() + "." for x in w[:3]) or "—"


def token(n, b):
    data = {"b": int(b["id"]), "d": n["doctor"], "t": A.parse_ts(b["starts_at"]).astimezone(A.TZ).date().isoformat(),
            "u": str(n.get("updated_at") or "")[:10], "i": initials(b.get("patient_name")), "m": len(n.get("medicines") or []),
            "k": "v" if b.get("kind") == "video" else "c"}
    raw = _b64(json.dumps(data, separators=(",", ":")).encode())
    return f"{raw}.{_sig(raw)}"


def check_url(n, b):
    return "https://akhealthcare.site/rx/check/" + token(n, b)


def qr_svg(url):
    import segno  # noqa: PLC0415  (pure Python, requirements.txt)
    return segno.make(url, error="m").svg_inline(scale=1, border=2, dark="#22232E", omitsize=True, svgclass="rxqr-svg")


def sign_block(n, b, doc_name, quals, reg):
    issued = A.fmt_dt(n.get("updated_at") or n.get("created_at"))
    return ('<div class="rx-sign">'
            f'<div class="rx-qr"><a href="{esc(check_url(n, b))}" target="_blank" rel="noopener" aria-label="Check this prescription">'
            f'{qr_svg(check_url(n, b))}</a><small>Scan to check this prescription</small></div>'
            f'<div class="rx-sig"><b>{doc_name}</b>'
            + (f"<small>{esc(quals)}</small>" if quals else "") + (f'<small><span>Reg. No.</span> {esc(reg)}</small>' if reg else "")
            + f'<small><span>Issued on</span> {issued}</small><small class="rx-dig">Digitally issued through AK Healthcare</small></div></div>')


@app.get("/rx/check/<tok>")
def rx_check(tok):
    """Public: what the QR code on a prescription says, if the signature is ours (nothing is read from the database)."""
    import ak_doctors  # noqa: PLC0415
    ok, data = False, {}
    try:
        raw, sig = tok.split(".", 1)
        if hmac.compare_digest(sig, _sig(raw)):
            data, ok = json.loads(_unb64(raw)), True
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        body = ('<h2>Check a prescription</h2><div class="card"><p class="bad-line"><b>✗ This code is not from AK Healthcare.</b></p>'
                '<p class="muted">The paper may not be a real prescription from Kapoor Clinic. Please ask the clinic.</p></div>')
        return A.page(body, None, bool(request.cookies.get("at")))
    doc = ak_doctors.DOCS.get(data.get("d"), ("Doctor",))[0]
    p = ak_doctors.prof(data.get("d")) or {}
    d = lambda iso: (datetime.fromisoformat(iso).strftime("%a %d %b %Y").replace(" 0", " ") if iso else "")
    row = lambda lab, v: f'<div class="item"><span>{lab}</span><b>{v}</b></div>' if v else ""
    body = ('<h2>Check a prescription</h2><div class="card rcpt">'
            '<p class="good-line"><b>✓ This is a real prescription from Kapoor Clinic, sent through AK Healthcare.</b></p>'
            + row("Doctor", esc(doc)) + row("Registration", esc(p.get("registration") or ""))
            + row("Prescription No.", rx_no(data.get("b") or 0)) + row("Date", d(data.get("t")))
            + row("Last changed", d(data.get("u"))) + row("Patient", esc(data.get("i") or ""))
            + row("Consultation", "Video call" if data.get("k") == "v" else "Clinic visit")
            + row("Medicines", f'{int(data.get("m") or 0)}')
            + '<p class="muted sm">This page shows only what the code on the paper says. If the paper shows something different, '
            'for example more medicines, please ask the clinic before you give any medicine.</p></div>')
    return A.page(body, None, bool(request.cookies.get("at")))


# ------------------------------------------------------------------ "How to take your medicines"
def timetable(meds, start, food, mine):
    """The medicine timetable under the prescription (patients and the clinic)."""
    if not meds:
        return ""
    timed = [m for m in meds if set(m.get("when") or []) & {k for k, _, _ in SLOT4}]
    sos = [m for m in meds if "sos" in (m.get("when") or [])]
    rest = [m for m in meds if m not in timed and m not in sos]
    head = "".join(f'<th scope="col"><span aria-hidden="true">{ic}</span> <span>{lab}</span></th>' for _, lab, ic in SLOT4)
    rows = ""
    for m in timed:
        t = till(m, start)
        sub = [f'<span>{dict(food).get(m["food"], "")}</span>' if m.get("food") else "",
               (f'{int(m["days"])} <span>{"day" if int(m["days"]) == 1 else "days"}</span>' + (f', <span>till</span> {day_word(t)}' if t else "")) if m.get("days") else ""]
        cells = "".join(f'<td class="{"on" if k in m["when"] else "off"}">'
                        + (f'<b>✓</b> {esc(m.get("dose") or "")}' if k in m["when"] else "—") + "</td>" for k, _, _ in SLOT4)
        rows += (f'<tr><th scope="row">{name_html(m["name"])}'
                 + "".join(f"<small>{s}</small>" for s in sub if s) + f"</th>{cells}</tr>")
    extra = ""
    if sos:
        extra += ('<p class="tt-sos"><b>Only when needed:</b> ' + ", ".join(f'{name_html(m["name"])}' + (f' ({esc(m["dose"])})' if m.get("dose") else "") for m in sos) + "</p>")
    if rest:
        extra += ('<p class="tt-sos"><b>As your doctor said:</b> ' + ", ".join(name_html(m["name"]) for m in rest) + "</p>")
    btns = ('<div class="acts noprint"><button type="button" class="btn ghost sm" id="ttprint">🖨️ Print this timetable</button></div>')
    return ('<div class="card rxtt" id="rxtt"><h3>🕒 How to take your medicines</h3>'
            '<p class="muted sm">The same medicines as on the prescription, by time of day. Follow your doctor\'s prescription.</p>'
            + (f'<div class="tt-wrap"><table class="tt-t"><thead><tr><th scope="col"><span>Medicine</span></th>{head}</tr></thead><tbody>{rows}</tbody></table></div>' if rows else "")
            + extra + btns + "</div>")


TT_JS = """<script>(function(){var b=document.getElementById('ttprint');if(!b)return;b.onclick=function(){
document.body.classList.add('tt-print');print();setTimeout(function(){document.body.classList.remove('tt-print');},800);};})();</script>"""


# ------------------------------------------------------------------ the writer's boxes
def writer_fields(d, b, intake_allergy):
    """Age, sex, weight, allergies and the vitals in the prescription writer."""
    v = lambda k: esc(d.get(k) or "")
    age = d.get("age") or age_hint(b)
    sex = "".join(f'<option value="{s}"{" selected" if d.get("sex") == s else ""}>{s}</option>' for s in SEXES)
    if d.get("sex") and d["sex"] not in SEXES:
        sex += f'<option value="{esc(d["sex"])}" selected>{esc(d["sex"])}</option>'
    vit = "".join(f'<label><span>{lab}</span> <small>({u})</small><input name="d_{k}" maxlength="30" value="{v(k)}" placeholder="{ph}"'
                  + ("" if k == "bp" else ' inputmode="decimal"') + "></label>" for k, lab, u, ph in VITALS)
    has_vit = any(d.get(k) for k, *_ in VITALS)
    return ('<div class="rx-det">'
            f'<div class="three"><label>Age<input name="d_age" maxlength="30" value="{esc(age)}" placeholder="34 years"></label>'
            f'<label>Sex<select name="d_sex"><option value="">—</option>{sex}</select></label>'
            f'<label><span>Weight</span> <small>(kg)</small><input name="d_weight" maxlength="30" value="{v("weight")}" inputmode="decimal" placeholder="62"></label></div>'
            f'<label>Known allergies<input name="d_allergy" maxlength="160" value="{esc(d.get("allergy") or intake_allergy or "")}" placeholder="None known"></label>'
            f'<details class="rx-vit"{" open" if has_vit else ""}><summary>Vitals (optional)</summary><div class="three">{vit}</div></details>'
            "</div>")


# ------------------------------------------------------------------ Share as a PDF
RXPDF_JS = r"""<script>(function(){
var btn=document.getElementById('rxpdf'),sheet=document.getElementById('rxsheet');if(!btn||!sheet)return;
var fname=btn.getAttribute('data-file')||'Prescription.pdf',note=document.getElementById('rxpdfmsg'),ready=null,busy=null;
function say(t){if(note){note.textContent=t;note.hidden=!t;}}
function load(){return new Promise(function(ok,no){if(window.html2canvas)return ok();var s=document.createElement('script');s.src='/js/html2canvas.min.js?v=1';s.onload=ok;s.onerror=no;document.head.appendChild(s);});}
function jpg(c){return new Promise(function(ok){c.toBlob(function(b){b.arrayBuffer().then(function(a){ok(new Uint8Array(a));});},'image/jpeg',0.9);});}
/* a small PDF: A4 pages, each one JPEG picture of the sheet */
function pdf(pages){var W=595.28,H=841.89,enc=new TextEncoder(),parts=[],len=0,off=[];
function add(x){var b=typeof x==='string'?enc.encode(x):x;parts.push(b);len+=b.length;}
function obj(n,f){off[n]=len;add(n+' 0 obj\n');f();add('\nendobj\n');}
add(new Uint8Array([37,80,68,70,45,49,46,52,10,37,226,227,207,211,10]));
var kids=pages.map(function(_,i){return (3+i*3)+' 0 R';}).join(' ');
obj(1,function(){add('<< /Type /Catalog /Pages 2 0 R >>');});
obj(2,function(){add('<< /Type /Pages /Kids ['+kids+'] /Count '+pages.length+' >>');});
pages.forEach(function(p,i){var n=3+i*3,m=20,s=Math.min((W-2*m)/p.w,(H-2*m)/p.h),iw=p.w*s,ih=p.h*s,x=(W-iw)/2,y=H-m-ih;
var cs='q '+iw.toFixed(2)+' 0 0 '+ih.toFixed(2)+' '+x.toFixed(2)+' '+y.toFixed(2)+' cm /Im0 Do Q';
obj(n,function(){add('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+W+' '+H+'] /Resources << /XObject << /Im0 '+(n+1)+' 0 R >> >> /Contents '+(n+2)+' 0 R >>');});
obj(n+1,function(){add('<< /Type /XObject /Subtype /Image /Width '+p.w+' /Height '+p.h+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+p.jpg.length+' >>\nstream\n');add(p.jpg);add('\nendstream');});
obj(n+2,function(){add('<< /Length '+cs.length+' >>\nstream\n'+cs+'\nendstream');});});
var N=2+pages.length*3,x=len;add('xref\n0 '+(N+1)+'\n0000000000 65535 f \n');for(var i=1;i<=N;i++)add(('000000000'+off[i]).slice(-10)+' 00000 n \n');
add('trailer\n<< /Size '+(N+1)+' /Root 1 0 R >>\nstartxref\n'+x+'\n%%EOF\n');return new Blob(parts,{type:'application/pdf'});}
function make(){if(ready)return Promise.resolve(ready);if(busy)return busy;
busy=load().then(function(){return window.html2canvas(sheet,{scale:2,windowWidth:900,backgroundColor:'#ffffff',logging:false,useCORS:true,
onclone:function(d){d.documentElement.classList.remove('ts-l','ts-xl');d.documentElement.classList.add('pdfmode');}});}).then(function(c){
var W=c.width,pageH=Math.floor(W*841.89/595.28),slices=[];
if(c.height<=pageH*1.2){slices.push([0,c.height]);}else{for(var y=0;y<c.height;y+=pageH)slices.push([y,Math.min(pageH,c.height-y)]);}
return Promise.all(slices.map(function(s){var k=document.createElement('canvas');k.width=W;k.height=s[1];var g=k.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,W,s[1]);g.drawImage(c,0,s[0],W,s[1],0,0,W,s[1]);
return jpg(k).then(function(j){return {w:W,h:s[1],jpg:j};});}));}).then(function(p){ready=pdf(p);busy=null;return ready;},function(e){busy=null;throw e;});return busy;}
function save(b){var a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=fname;document.body.appendChild(a);a.click();
setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},5000);say('The PDF is saved on this phone. Open it from Downloads to send it.');}
function send(b){var f=new File([b],fname,{type:'application/pdf'});
if(navigator.canShare&&navigator.canShare({files:[f]})){return navigator.share({files:[f],title:fname.replace(/\.pdf$/,'')}).then(function(){say('');}).catch(function(e){
if(e&&e.name==='NotAllowedError'){say('The PDF is ready. Tap Share PDF again.');}else if(!(e&&e.name==='AbortError')){save(b);}});}
save(b);return Promise.resolve();}
btn.addEventListener('click',function(){if(ready){send(ready);return;}btn.disabled=true;say('Making the PDF…');
make().then(function(b){btn.disabled=false;say('');return send(b);}).catch(function(){btn.disabled=false;say('Could not make the PDF on this phone. Please use Print and choose Save as PDF.');});});
var sv=document.getElementById('rxsave');if(sv)sv.addEventListener('click',function(){sv.disabled=true;make().then(function(b){sv.disabled=false;save(b);}).catch(function(){sv.disabled=false;say('Could not make the PDF on this phone. Please use Print and choose Save as PDF.');});});
/* make it early, so Share opens at once (after the Hindi words, when the app is in Hindi) */
var go=function(){setTimeout(function(){make().catch(function(){});},window.AKL?2500:900);};
if(document.readyState==='complete')go();else window.addEventListener('load',go);
})();</script>"""



# ------------------------------------------------------------------ what the app added by itself (owner 2026-12-28)
FRAME_ON = '<script>document.documentElement.classList.add("rxframe")</script>'
READ_WORDS = (("bp", "BP"), ("pulse", "Pulse"), ("temp", "Temperature"), ("spo2", "SpO₂"), ("sugar", "Sugar"), ("weight", "Weight"))
_NONE = re.compile(r"^(none|nil|no|no known|none known|nkda|nka|not known|-|—|कोई नहीं|नहीं)[ .]*$", re.I)


def own_booking(b):
    """Readings and allergies go into the app only for the account holder's own booking, not a child's (same rule as SQL)."""
    return "(" not in str(b.get("patient_name") or "")


def alert_text(row, b, dw):
    """The notification text when the doctor sends a prescription (plain text, like every push)."""
    meds = row.get("medicines") or []
    d = row.get("details") or {}
    parts = []
    if meds:
        names = ", ".join(m["name"] for m in meds[:3]) + (f" and {len(meds) - 3} more" if len(meds) > 3 else "")
        parts.append(f"Added to your medicine reminders: {names}.")
    reads = [lab for k, lab in READ_WORDS if d.get(k)]
    if reads and own_booking(b):
        parts.append(", ".join(reads) + " saved in My readings.")
    if row.get("tests"):
        parts.append(f"Tests to do: {row['tests'][:80]}.")
    if row.get("follow_up"):
        parts.append(f"Follow-up: {dw(row['follow_up'])}.")
    return " ".join(parts) or "Your prescription is ready."


def added_card(n, b, meds_mine, dw):
    """On the patient's prescription: everything the app added by itself, with links."""
    bid = int(b["id"])
    d = n.get("details") or {}
    from_rx = [m for m in meds_mine if m.get("rx_booking") == bid]
    li = []
    if from_rx:
        ends = [m for m in from_rx if m.get("until")]
        li.append(("💊", '<span>Medicines added to</span> <a class="link" href="/meds">My medicines</a><span>, with reminders at the times on the prescription:</span> '
                   + "<b>" + ", ".join(esc(m["name"]) for m in from_rx) + "</b>"
                   + ('<small class="muted" style="display:block">Each course stops by itself after its last day.</small>' if ends else "")))
    reads = [lab for k, lab in READ_WORDS if d.get(k)]
    if reads and own_booking(b):
        li.append(("📈", '<span>Readings saved in</span> <a class="link" href="/vitals">My readings</a>: <b>'
                   + ", ".join(f"<span>{x}</span>" for x in reads) + "</b>"))
    if d.get("allergy") and own_booking(b) and not _NONE.match(d["allergy"].strip()):
        li.append(("⚠️", '<span>Allergy added to</span> <a class="link" href="/account#details">My details</a>: <b>' + esc(d["allergy"]) + "</b>"))
    if n.get("follow_up"):
        li.append(("📅", f'<span>Follow-up reminder on</span> <b>{dw(n["follow_up"])}</b>'))
    if not li:
        return ""
    return ('<div class="card rx-added noprint"><h3>✓ Added to your app</h3>'
            '<p class="muted sm">The app did this by itself when the doctor sent the prescription.</p><ul>'
            + "".join(f'<li><span aria-hidden="true">{ic}</span><span>{t}</span></li>' for ic, t in li) + "</ul></div>")


def readings_of(d):
    """[(kind, value, value2, unit)] from typed readings, with the same checks as the database (visit_notes_to_app)."""
    def num(x, lo, hi):
        m = re.search(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", str(x or ""))
        v = float(m.group()) if m else None
        return v if v is not None and lo <= v <= hi else None
    out = []
    m = re.search(r"([0-9]{2,3})\s*/\s*([0-9]{2,3})", str(d.get("bp") or ""))
    if m and 50 <= int(m[1]) <= 300 and 20 <= int(m[2]) <= 200:
        out.append(("blood_pressure", int(m[1]), int(m[2]), "mmHg"))
    v = num(d.get("pulse"), 20, 250)
    if v is not None:
        out.append(("heart_rate", v, None, "bpm"))
    v = num(d.get("temp"), 30, 115)
    if v is not None and v > 45:
        v = round((v - 32) * 5 / 9, 1)
    if v is not None and 30 <= v <= 45:
        out.append(("temperature", v, None, "°C"))
    for k, kind, lo, hi, unit in (("spo2", "spo2", 50, 100, "%"), ("sugar", "glucose", 20, 800, "mg/dL"), ("weight", "weight", 1, 300, "kg")):
        v = num(d.get(k), lo, hi)
        if v is not None:
            out.append((kind, v, None, unit))
    return out

RX_CSS = """
.rx-pt .rx-no b{font-variant-numeric:tabular-nums}
.rx-alg{background:#FFF4E5;border:1px solid #F2C27B;border-radius:10px;padding:6px 10px;font-size:14px}.rx-alg b{color:#8A4B00}
.rxv-row{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}.rxv{border:1px solid #D9DCEA;border-radius:999px;padding:3px 10px;font-size:13px;background:#F7F8FC}
.rxv b{font-weight:700}
.rxt{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-direction:column;border-top:1px solid #E3E5EF}
.rxt-r{display:flex;flex-wrap:wrap;gap:2px 10px;padding:8px 0;border-bottom:1px solid #E3E5EF}
.rxt-r .c1{flex:1 1 100%;min-width:0}.rxt-r .c1 i{font-style:normal;color:#6B6E7C;margin-right:2px}
.rxt-r .c2:not(:empty),.rxt-r .c3,.rxt-r .c4:not(:empty){font-size:14px}
.rxt-r .c2:not(:empty)::after,.rxt-r .c3:not(:last-child):not(:empty)::after{content:"";}
.rxn{letter-spacing:.02em}.rxt small,.rx-sec .rxt small{display:block;font-size:12.5px;color:#5E6170;text-transform:none;letter-spacing:normal;font-weight:400}
.rxg,.rxnote{display:block;font-size:12.5px;color:#5E6170}.rxt-r .c4 small{display:inline}.rxg::before{content:"( ";}.rxg::after{content:" )"}
.rxc{display:inline-block;font-variant-numeric:tabular-nums;border:1.5px solid #3D3F7E;color:#3D3F7E;border-radius:6px;padding:0 6px;margin-right:4px;font-size:13.5px}
.rxt-r em{font-style:normal}.rxt-r .rxf{color:#5E6170}.rxt-r .c4 small{color:#5E6170}
.rxt-h{display:none}
@media (min-width:700px),print{.rxt-r .c4 small{display:block}.rxt-h,.rxt-r{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1fr) minmax(0,1.7fr) minmax(0,1.1fr);gap:8px;align-items:start}
.rxt-h{padding:6px 0;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6B6E7C;font-weight:700;border-bottom:1px solid #E3E5EF}
.rxt-r .c4 small{display:block}}
html.pdfmode .rxt-h,html.pdfmode .rxt-r{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1fr) minmax(0,1.7fr) minmax(0,1.1fr);gap:8px;align-items:start}
html.pdfmode .rxt-h{padding:6px 0;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:#6B6E7C;font-weight:700;border-bottom:1px solid #E3E5EF}
html.pdfmode .noprint{display:none!important}
.rx-sign{display:flex;justify-content:space-between;align-items:flex-end;gap:14px;border-top:1px dashed #C9CCE0;padding-top:10px}
.rx-sign .rx-sig{border:0;padding:0;text-align:right}.rx-sign .rx-sig small{display:block;color:#5E6170;font-size:12.5px}
.rx-qr{flex:none;width:96px;text-align:center}.rx-qr svg{width:96px;height:96px;display:block}.rx-qr small{display:block;font-size:10.5px;color:#5E6170;line-height:1.25;margin-top:2px}
.rx-dig{font-style:italic}
.rx-tele{margin:0;font-size:13px;color:#3D3F7E;font-weight:600}
.rx-det .three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.rx-det label small{color:var(--muted);font-weight:600}
.rx-vit{border:1px solid var(--line);border-radius:12px;padding:8px 10px;margin-top:8px}.rx-vit summary{font-weight:700;cursor:pointer}
.rx-vit .three{margin-top:8px}
@media (max-width:420px){.rx-det .three{grid-template-columns:repeat(2,minmax(0,1fr))}}
.rxtt{min-width:0;max-width:100%;overflow:hidden}.tt-wrap{overflow-x:auto;max-width:100%}
.tt-t{width:100%;border-collapse:collapse;font-size:13.5px;table-layout:fixed}.tt-t thead th:first-child{width:31%}
.tt-t th,.tt-t td{border:1px solid var(--line);padding:5px 3px;text-align:center;vertical-align:middle;overflow-wrap:break-word}.tt-t td{font-size:12.5px}
.tt-t thead th{background:var(--brand-50);font-size:11.5px;font-weight:700}.tt-t tbody th{text-align:left;font-weight:400;padding-left:6px}
.tt-t thead th span[aria-hidden]{display:block;font-size:16px}
.tt-t tbody th small{display:block;color:var(--muted);font-size:12px}.tt-t td.on{background:#EAF7EE;font-weight:600}.tt-t td.off{color:#B8B0B3}
.tt-t td.on b{color:#1E7A3C}.tt-sos{margin:8px 0 0}
.rx-pdfnote{margin:6px 2px 0}
.good-line{color:#1E7A3C}.bad-line{color:#B42318}
@media print{body.tt-print main>*:not(#rxtt){display:none!important}body.tt-print #rxtt{display:block!important;box-shadow:none;border:0}
body:not(.tt-print) #rxtt{display:none!important}}
html.rxframe header.bar,html.rxframe nav.tabs,html.rxframe footer.foot,html.rxframe .phead,html.rxframe .akback,html.rxframe .rx-backrow{display:none!important}
html.rxframe body{padding-bottom:0}html.rxframe main{padding-top:8px}
.rx-added{border-left:4px solid #1E7A3C}.rx-added ul{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-direction:column;gap:8px}
.rx-added li{display:flex;gap:8px;align-items:flex-start}.rx-added li>span:first-child{flex:none;width:22px;text-align:center}
.rx-added a{font-weight:700}
.rr-add{border-left:4px solid #1E7A3C}.rr-addm{border:1px solid var(--line);border-radius:12px;padding:10px;margin:8px 0;display:flex;flex-direction:column;gap:6px}
.rr-tick{display:flex;gap:8px;align-items:flex-start;font-weight:400}.rr-tick input{width:auto;margin-top:3px}
.rx-det label small,.medrow label small.muted{display:inline}.rxtt .muted.sm{font-weight:400}
"""
A.CSS_PARTS.append(RX_CSS)

HI_PAIRS = (
    ("Age", "आयु"), ("Sex", "लिंग"), ("Weight", "वज़न"), ("Height", "लंबाई"), ("Temperature", "बुखार (तापमान)"),
    ("Pulse", "नब्ज़"), ("Sugar", "शुगर"), ("Vitals", "जाँच (वाइटल्स)"), ("Vitals (optional)", "जाँच (वाइटल्स, चाहें तो)"),
    ("Male", "पुरुष"), ("Female", "महिला"), ("Other", "अन्य"), ("years", "साल"),
    ("Known allergies", "किन चीज़ों से एलर्जी है"), ("Known allergies:", "एलर्जी:"), ("None known", "कोई नहीं"),
    ("Rx No.", "पर्चा नंबर"), ("Medicine", "दवा"), ("Dose", "कितनी"), ("When", "कब"), ("How long", "कितने दिन"),
    ("till", "तक"), ("day", "दिन"), ("days", "दिन"),
    ("This prescription was given after a video consultation (telemedicine).", "यह पर्चा वीडियो कॉल पर डॉक्टर को दिखाने के बाद दिया गया।"),
    ("Scan to check this prescription", "पर्चा असली है या नहीं, स्कैन करके देखें"),
    ("Reg. No.", "रजि. नंबर"), ("Issued on", "दिया गया:"), ("Digitally issued through AK Healthcare", "एके हेल्थकेयर से डिजिटल रूप में दिया गया"),
    ("Check a prescription", "पर्चा जाँचें"),
    ("✓ This is a real prescription from Kapoor Clinic, sent through AK Healthcare.", "✓ यह कपूर क्लिनिक का असली पर्चा है, एके हेल्थकेयर से भेजा गया।"),
    ("✗ This code is not from AK Healthcare.", "✗ यह कोड एके हेल्थकेयर का नहीं है।"),
    ("The paper may not be a real prescription from Kapoor Clinic. Please ask the clinic.", "हो सकता है यह कपूर क्लिनिक का असली पर्चा न हो। कृपया क्लिनिक से पूछें।"),
    ("Prescription No.", "पर्चा नंबर"), ("Last changed", "आख़िरी बार बदला"), ("Medicines", "दवाइयाँ"),
    ("This page shows only what the code on the paper says. If the paper shows something different, for example more medicines, please ask the clinic before you give any medicine.",
     "यह पेज सिर्फ़ वही दिखाता है जो पर्चे के कोड में लिखा है। अगर पर्चे पर कुछ अलग लिखा है, जैसे ज़्यादा दवाइयाँ, तो कोई भी दवा देने से पहले क्लिनिक से पूछें।"),
    ("🕒 How to take your medicines", "🕒 दवा कब और कैसे लेनी है"),
    ("The same medicines as on the prescription, by time of day. Follow your doctor's prescription.",
     "वही दवाइयाँ जो पर्चे पर हैं, दिन के समय के हिसाब से। डॉक्टर के पर्चे के हिसाब से ही लें।"),
    ("Only when needed:", "सिर्फ़ ज़रूरत पड़ने पर:"), ("As your doctor said:", "जैसा डॉक्टर ने बताया:"),
    ("🖨️ Print this timetable", "🖨️ यह समय-सारणी प्रिंट करें"),
    ("📤 Share PDF", "📤 PDF भेजें"), ("⬇️ Save PDF", "⬇️ PDF सेव करें"),
    ("Making the PDF…", "PDF बन रही है…"), ("The PDF is ready. Tap Share PDF again.", "PDF तैयार है। फिर से PDF भेजें दबाएँ।"),
    ("The PDF is saved on this phone. Open it from Downloads to send it.", "PDF इस फ़ोन में सेव हो गई। भेजने के लिए Downloads से खोलें।"),
    ("Could not make the PDF on this phone. Please use Print and choose Save as PDF.", "इस फ़ोन पर PDF नहीं बन पाई। Print दबाएँ और Save as PDF चुनें।"),
    ("Share PDF sends the whole prescription as a PDF file, exactly as you see it. You choose WhatsApp, email or another app, and who gets it.",
     "PDF भेजें दबाने पर पूरा पर्चा PDF फ़ाइल बनकर जाता है, जैसा यहाँ दिख रहा है। WhatsApp, ईमेल या कोई और ऐप, और किसे भेजना है, आप चुनें।"),
    ("Clinic prescriptions", "क्लिनिक के पर्चे"), ("Every prescription the clinic sent. Open one to print it or share it as a PDF.",
                                                   "क्लिनिक के भेजे सारे पर्चे। प्रिंट करने या PDF भेजने के लिए कोई भी खोलें।"),
    ("All", "सभी"), ("📝 Prescription", "📝 पर्चा"), ("Prescription", "पर्चा"), ("Your prescription", "आपका पर्चा"),
    ("Generic name", "दवा का असली नाम (जेनेरिक)"), ("(optional)", "(चाहें तो)"), ("For example: Paracetamol", "जैसे: पैरासिटामोल"),
    ("✓ Added to your app", "✓ आपके ऐप में जुड़ गया"), ("The app did this by itself when the doctor sent the prescription.",
                                                      "डॉक्टर के पर्चा भेजते ही ऐप ने यह अपने आप कर दिया।"),
    ("Medicines added to", "दवाइयाँ जुड़ गईं:"), (", with reminders at the times on the prescription:", ", पर्चे में लिखे समय पर याद दिलाने के साथ:"),
    ("Each course stops by itself after its last day.", "हर दवा अपने आख़िरी दिन के बाद अपने आप बंद हो जाएगी।"),
    ("Readings saved in", "जाँच सेव हो गई:"), ("Allergy added to", "एलर्जी जुड़ गई:"), ("My details", "मेरी जानकारी"),
    ("Follow-up reminder on", "दोबारा दिखाने की याद:"), ("Tests to do:", "कौन सी जाँच करानी है:"),
    ("➕ Add to my app", "➕ मेरे ऐप में जोड़ें"),
    ("The AI filled these in from your paper. Check each line against the paper first: the AI can misread handwriting. Change anything that is wrong, and untick what you do not want.",
     "AI ने ये आपके पर्चे से भरे हैं। पहले हर लाइन पर्चे से मिला लें: AI हाथ की लिखावट गलत पढ़ सकता है। जो गलत हो उसे ठीक करें, और जो नहीं चाहिए उसका टिक हटा दें।"),
    ("Medicines, with reminders at these times", "दवाइयाँ, इन समय पर याद दिलाने के साथ"),
    ("Save these readings in My readings:", "ये जाँच मेरी रीडिंग में सेव करें:"), ("Add to my allergies:", "मेरी एलर्जी में जोड़ें:"),
    ("➕ Add the ticked ones to my app", "➕ टिक वाली चीज़ें मेरे ऐप में जोड़ें"),
    ("Nothing new to add. Those medicines are already in My medicines.", "जोड़ने को कुछ नया नहीं है। ये दवाइयाँ पहले से मेरी दवाइयाँ में हैं।"),
    ("See the prescription as the patient sees it", "पर्चा वैसे देखें जैसे मरीज़ देखता है"),
    ("Every prescription the clinic sent. Open one to print it or share it as a PDF.", "क्लिनिक के भेजे सारे पर्चे। प्रिंट करने या PDF भेजने के लिए कोई भी खोलें।"), ("📝 Your prescription is ready", "📝 आपका पर्चा तैयार है"),
    ("📝 Open your prescription", "📝 अपना पर्चा खोलें"), ("Close", "बंद करें"),
)


def _merge():
    import ak_home as H  # noqa: PLC0415
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
