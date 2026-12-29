"""🧪 Write lab report (owner 2026-12-29: "लैब रिपोर्ट्स के लिए जैसे वाइट प्रिस्क्रिप्शन है ना, वैसे ये राइट लैब रिपोर्ट्स भी
डाल दो उधर ही उसी बटन के साथ। 3 बटन डाल दो, लैब रिपोर्ट्स, पेमेंट रिसीव्ड, वाइट प्रिस्क्रिप्शन").

* /manage: on a confirmed booking, owner accounts get "🧪 Write lab report" next to "💵 Payment received" and
  "✍️ Write prescription" (one row of buttons). Reports already sent show as "🧪 <title> ✓" links.
* /labs/<booking>/write (owners): kind of test, name, date, a results table (test, result, unit, normal range), what
  the report says, a note for the patient, and the lab's paper as a photo or PDF (optional). "📤 Send lab report to
  the patient" puts it straight into the patient's My reports (RPC clinic_lab_put, migration 20261229120000), shared
  with the clinic's doctors, and the patient gets "🧪 Your lab report is ready". ?id=<report> changes one already sent.
* The patient's /reports/<id> for such a report is the clinic's sheet (Kapoor Clinic, patient, date, the table, the
  findings, the note, clinic address), with Print, Share PDF and "Ask AI about this report". Nobody can change what the
  clinic sent (the database refuses), and the app never reads the photo again (read_at is set).
"""
import re
import secrets

import ak_app as A
import ak_home as H
from ak_app import app, esc
from flask import g, request

KINDS = (("blood", "Blood test"), ("urine", "Urine test"), ("xray", "X-ray"), ("ultrasound", "Ultrasound"),
         ("ecg", "ECG"), ("other", "Other test"))
ROWS = 8          # result rows shown at first; "+ Add a row" adds more, up to MAX_ROWS
MAX_ROWS = 30
BTN = "🧪 Write lab report"
SENT_MSG = "Lab report sent. It is in the patient's My reports, and they got a notification."
NOT_ML = "This lab report copy is not valid for medico-legal purposes."


def _V():
    return __import__("ak_visit")


A.PAGE_ICONS.setdefault("/labs/", A.PAGE_ICONS.get("/reports"))  # the writer's header: the report icon, not the AI guide
A.PAGE_SUBS.setdefault("/labs/", "Type the results. They go straight into the patient's My reports.")


def lab_no(rid):
    return f"LAB-{int(rid):06d}"


def owner():
    return bool(g.user) and (g.user.get("email") or "").lower() in A.OWNER_EMAILS


# ---- /manage: the row of buttons on a booking (owners) -----------------------------------------------------------
def sent_for(bookings):
    """Lab reports already sent for these bookings: {booking id: [rows]} (one query)."""
    ids = ",".join(str(int(b["id"])) for b in bookings)
    if not ids:
        return {}
    try:
        rows = A.db_get("reports", lab_booking=f"in.({ids})", select="id,lab_booking,title", order="id.asc")
    except A.Fail:
        return {}
    out = {}
    for r in rows:
        out.setdefault(r["lab_booking"], []).append(r)
    return out


def staff_btns(b, sent):
    """'🧪 Write lab report' + the ones sent, for a confirmed booking (owner accounts only)."""
    if b.get("status") != "confirmed":
        return ""
    done = "".join(f'<a class="btn ghost sm" href="/reports/{int(r["id"])}">🧪 {esc(r["title"])} ✓</a>' for r in sent or [])
    return f'<a class="btn sm" href="/labs/{int(b["id"])}/write">{BTN}</a>' + done


# ---- the writer (owners) -------------------------------------------------------------------------------------------
def _booking(bid):
    rows = A.db_get("bookings", id=f"eq.{int(bid)}")
    return rows[0] if rows else None


def _kind_key(r):
    if not r:
        return "blood"
    if r["kind"] == "other":
        return "urine" if (r.get("kind_other") or "") == "Urine test" else "other"
    return r["kind"]


def form_html(b, r=None):
    d = (r or {}).get("lab_data") or {}
    res = list(d.get("results") or [])
    n = max(ROWS, len(res) + 2)
    kk = _kind_key(r)
    opts = "".join(f'<option value="{k}"{" selected" if k == kk else ""}>{v}</option>' for k, v in KINDS)
    other = (r or {}).get("kind_other") or "" if kk == "other" else ""
    cell = lambda i, f, mx, ph="": (f'<input name="r_{f}" maxlength="{mx}" value="{esc((res[i] if i < len(res) else {}).get(f, ""))}"'
                                     + (f' placeholder="{ph}"' if ph else "") + f' aria-label="{f}">')
    rows = "".join(
        f'<tr><td>{cell(i, "name", 80, "Haemoglobin" if i == 0 else "")}</td><td>{cell(i, "result", 60, "12.5" if i == 0 else "")}</td>'
        f'<td>{cell(i, "unit", 30, "g/dL" if i == 0 else "")}</td><td>{cell(i, "range", 80, "12 to 15" if i == 0 else "")}</td></tr>'
        for i in range(min(n, MAX_ROWS)))
    when = A.fmt_dt(b["starts_at"])
    doc = esc(b.get("doctor") or "")
    return (
        LAB_CSS +
        f'<h2>{"Change lab report" if r else "Write lab report"}</h2>'
        f'<div class="card"><div class="lbl">Patient</div><b>{esc(b.get("patient_name") or "Patient")}</b>'
        f'<div class="muted sm">{doc} · {when}</div></div>'
        f'<form method="post" action="/labs/{int(b["id"])}/write" enctype="multipart/form-data" class="card form" id="labform">'
        + (f'<input type="hidden" name="id" value="{int(r["id"])}">' if r else "")
        + f'<label>Kind of test<select name="kind" id="labkind">{opts}</select></label>'
        f'<label id="labother"{"" if kk == "other" else " hidden"}>Which test?<input name="kind_other" maxlength="60" value="{esc(other)}" placeholder="For example: Stool test"></label>'
        f'<label>Name of the report<input name="title" maxlength="120" required value="{esc((r or {}).get("title") or "")}" placeholder="For example: CBC and Thyroid (TSH)"></label>'
        f'<label>Date of the test<input name="report_date" type="date" required max="{A.today()}" value="{esc((r or {}).get("report_date") or A.today())}"></label>'
        '<div class="lab-wrap"><table class="lab-in"><thead><tr><th>Test</th><th>Result</th><th>Unit</th><th>Normal range</th></tr></thead>'
        f'<tbody id="labrows">{rows}</tbody></table></div>'
        f'<button type="button" class="btn ghost sm" id="labadd" data-max="{MAX_ROWS}">+ Add a row</button>'
        f'<label>What the report says <small class="muted">(for an X-ray or ultrasound: the findings)</small>'
        f'<textarea name="findings" rows="3" maxlength="3000">{esc(d.get("findings") or "")}</textarea></label>'
        f'<label>Note for the patient <small class="muted">(optional)</small>'
        f'<textarea name="note" rows="2" maxlength="1000">{esc(d.get("note") or "")}</textarea></label>'
        '<label>Photo or PDF of the lab\'s paper <small class="muted">(optional)</small>'
        '<input name="file" type="file" accept="image/*,application/pdf" data-shrink></label>'
        + ('<p class="muted sm">A new file replaces the old one. Leave it empty to keep the old one.</p>' if r and r.get("file_path") else "")
        + '<p class="muted sm">It goes into the patient\'s My reports at once, and they get a notification. '
          'The clinic\'s doctors can see it too.</p>'
        f'<button class="btn">{"📤 Save and send again" if r else "📤 Send lab report to the patient"}</button></form>'
        '<a class="btn ghost" href="/manage">Back to Bookings</a>' + A.RPT_JS + FORM_JS
    )


FORM_JS = """<script>(function(){var k=document.getElementById('labkind'),o=document.getElementById('labother');
function upd(){if(o)o.hidden=k.value!=='other';}if(k){k.addEventListener('change',upd);upd();}
var add=document.getElementById('labadd'),tb=document.getElementById('labrows');if(!add||!tb)return;
add.addEventListener('click',function(){var max=+add.dataset.max||30;if(tb.rows.length>=max){add.hidden=true;return;}
var tr=tb.rows[tb.rows.length-1].cloneNode(true);tr.querySelectorAll('input').forEach(function(i){i.value='';i.removeAttribute('placeholder');});
tb.appendChild(tr);tr.querySelector('input').focus();if(tb.rows.length>=max)add.hidden=true;});})();</script>"""


def parse_results(f):
    cols = [f.getlist(f"r_{k}") for k in ("name", "result", "unit", "range")]
    out = []
    for name, val, unit, rng in zip(*cols):
        name, val, unit, rng = (" ".join(x.split()) for x in (name, val, unit, rng))
        if not name and not val:
            continue
        if not name:
            raise A.Fail("Each result needs the name of the test.")
        out.append({"name": name[:80], "result": val[:60], "unit": unit[:30], "range": rng[:80]})
    if len(out) > MAX_ROWS:
        raise A.Fail(f"Up to {MAX_ROWS} results in one report.")
    return out


@app.route("/labs/<int:bid>/write", methods=["GET", "POST"])
@A.authed
def lab_write(bid):
    if not owner():
        return A.go("/", "Only the clinic can write lab reports.", True)
    b = _booking(bid)
    if not b or b.get("status") != "confirmed" or not b.get("user_id"):
        return A.go("/manage", "That booking was not found.", True)
    rid = request.values.get("id", type=int)
    cur = None
    if rid:
        got = A.db_get("reports", id=f"eq.{rid}", lab_booking=f"eq.{bid}")
        cur = got[0] if got else None
        if not cur:
            return A.go("/manage", "That lab report was not found.", True)
    if request.method == "GET":
        return A.page(form_html(b, cur), "/", True)
    f = request.form
    back = f"/labs/{bid}/write" + (f"?id={rid}" if rid else "")
    kind = f.get("kind", "")
    if kind not in dict(KINDS):
        return A.go(back, "Choose the kind of test.", True)
    db_kind, other = (("other", "Urine test") if kind == "urine" else
                      ("other", " ".join(f.get("kind_other", "").split())[:60] or None) if kind == "other" else (kind, None))
    title = " ".join(f.get("title", "").split())[:120] or dict(KINDS)[kind]
    d = (f.get("report_date") or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) or d > A.today():
        return A.go(back, "Pick the date of the test.", True)
    try:
        results = parse_results(f)
        data, mime = A.read_upload("file")
    except A.Fail as e:
        return A.go(back, e.msg, True)
    findings = (f.get("findings") or "").strip()[:3000]
    note = (f.get("note") or "").strip()[:1000]
    if not results and not findings and not data and not (cur and cur.get("file_path")):
        return A.go(back, "Write a result, what the report says, or add the lab's paper.", True)
    path = None
    if data:
        path = f"clinic/{secrets.token_hex(12)}.{A.RTYPES[mime]}"
        up = A.http("POST", f"/storage/v1/object/reports/{path}", g.user["token"], data=data, headers={"Content-Type": mime})
        if not up.ok:
            return A.go(back, "The file could not be saved. Try a smaller file.", True)
    lab = {k: v for k, v in (("results", results), ("findings", findings), ("note", note)) if v}
    r = A.http("POST", "/rest/v1/rpc/clinic_lab_put", g.user["token"], data=A.json.dumps({
        "p_booking": bid, "p_id": rid, "p_kind": db_kind, "p_kind_other": other, "p_title": title, "p_date": d,
        "p_data": lab, "p_file_path": path, "p_file_type": mime if path else None}))
    if not r.ok:
        if path:
            A.drop_file(path)
        return A.go(back, A.err_msg(r), True)
    new_id = int(r.json())
    if path and cur and cur.get("file_path") and cur["file_path"] != path:
        A.drop_file(cur["file_path"])  # the old paper (owners may delete the clinic's files)
    try:
        A.push_to(b["user_id"], {"t": "lab", "tag": f"lab-{new_id}", "title": "🧪 Your lab report is ready",
                                 "body": f"{title} from {A.CLINIC_NAME}. Tap to see it.", "url": f"/reports/{new_id}"}, ttl=86400)
    except Exception:
        pass
    return A.go("/manage", SENT_MSG)


# ---- the patient's (and the clinic's) view ---------------------------------------------------------------------------
def sheet_html(r):
    d = r.get("lab_data") or {}
    res = d.get("results") or []
    V = _V()
    kind = A.rkind(r)
    table = ""
    if res:
        table = ('<table class="lab-t"><thead><tr><th>Test</th><th>Result</th><th>Normal range</th></tr></thead><tbody>'
                 + "".join(f'<tr><td>{esc(x.get("name"))}</td><td><b>{esc(x.get("result"))}</b>'
                           + (f' <span>{esc(x["unit"])}</span>' if x.get("unit") else "") + '</td>'
                           f'<td>{esc(x.get("range") or "")}</td></tr>' for x in res)
                 + '</tbody></table>')
    sec = lambda lab, val: f'<div class="rx-sec"><small>{lab}</small><p>{esc(val)}</p></div>' if val else ""
    pt = (f'<div><small>Patient</small><b>{esc(r.get("patient_name") or "Patient")}</b></div>'
          f'<div><small>Date of the test</small><b>{V.date_word(r["report_date"]) if r.get("report_date") else ""}</b></div>'
          f'<div><small>Test</small><b>{esc(kind)}</b></div>'
          f'<div class="rx-no"><small>Report No.</small><b>{lab_no(r["id"])}</b></div>')
    return (
        f'<div class="rx lab" id="rxsheet">{V.RX_WM}<div class="rx-head"><div class="rx-brand">{V.RX_LOGO}'
        f'<div><b>{A.CLINIC_NAME}</b><small>akhealthcare.site</small></div></div>'
        '<div class="rx-doc"><b>Lab report</b></div></div>'
        f'<div class="rx-pt">{pt}</div>'
        f'<h3 class="lab-title">{esc(r["title"])}</h3>'
        + table + sec("What the report says", d.get("findings")) + sec("Note from the clinic", d.get("note"))
        + '<p class="muted sm">Sent by the clinic through AK Healthcare. Ask your doctor what these results mean for you. '
          'In an emergency, call 108.</p>'
        + V.RX_FOOT + f'<p class="rx-ml">{NOT_ML}</p></div>'
    )


def page_html(r):
    """/reports/<id> for a lab report the clinic sent."""
    V = _V()
    mine = r["user_id"] == g.user["id"]
    url = A.file_url(r["file_path"]) if r.get("file_path") else None
    paper = ""
    if url and r.get("file_type") == "application/pdf":
        paper = f'<a class="btn ghost" href="{esc(url)}" target="_blank" rel="noopener">Open the lab\'s paper (PDF)</a>'
    elif url:
        paper = (f'<a href="{esc(url)}" target="_blank" rel="noopener"><img src="{esc(url)}" alt="{esc(r["title"])}" '
                 'style="width:100%;height:auto;border-radius:14px;border:1px solid var(--line)"></a>')
    fname = re.sub(r"[^A-Za-z0-9]+", "-", r.get("title") or "Lab report").strip("-")[:60] + ".pdf"
    btns = ('<div class="rx-btns noprint"><button type="button" class="btn" onclick="print()">🖨️ Print</button>'
            f'<button type="button" class="btn ghost" id="rxpdf" data-file="{esc(fname)}">📤 Share PDF</button></div>'
            '<p class="muted sm noprint rx-pdfnote" id="rxpdfmsg" role="status" hidden></p>' + __import__("ak_rxfmt").RXPDF_JS)
    body = (V.VCSS + LAB_CSS + "<style>@media print{main>:not(#rxsheet):not(.lab-paper){display:none!important}}</style>"
            '<p class="chip good noprint">From the clinic</p>' + sheet_html(r) + btns
            + (f'<div class="card lab-paper"><h3>The lab\'s paper</h3>{paper}</div>' if paper else ""))
    if mine:
        body += (f'<div class="row noprint"><a class="btn ghost" href="/helper?report={int(r["id"])}">Ask AI about this report</a>'
                 '<a class="btn ghost" href="/reports">Back to My reports</a></div>')
    else:
        body += (('<div class="row noprint">'
                  + (f'<a class="btn ghost" href="/labs/{int(r["lab_booking"])}/write?id={int(r["id"])}">Change this lab report</a>'
                     if owner() and r.get("lab_booking") else "")
                  + '<a class="btn ghost" href="/manage">Back to Bookings</a></div>')
                 + (f'<p class="muted sm noprint"><span>Typed by</span> {esc(r["lab_writer"])}. <span>Only the clinic sees this.</span></p>'
                    if r.get("lab_writer") else ""))
    return A.page(body, None, True)


def ai_text(r):
    """For Ask AI: what the clinic sent, as plain text."""
    d = r.get("lab_data") or {}
    lines = [f"Lab report {lab_no(r['id'])} from {A.CLINIC_NAME} (typed by the clinic, not by the patient)."]
    for x in d.get("results") or []:
        lines.append(f"{x.get('name')}: {x.get('result')} {x.get('unit') or ''}".strip()
                     + (f" (normal range on the report: {x['range']})" if x.get("range") else ""))
    if d.get("findings"):
        lines.append("What the report says: " + d["findings"])
    if d.get("note"):
        lines.append("Note from the clinic: " + d["note"])
    return "\n".join(lines)


LAB_CSS = """<style>
.lab-wrap{margin:2px 0}
.lab-in{width:100%;border-collapse:collapse;table-layout:fixed}
.lab-in th{font-size:12px;text-align:left;color:var(--muted);padding:4px 2px;font-weight:700;line-height:1.2}
.lab-in th:nth-child(1){width:33%}.lab-in th:nth-child(2){width:21%}.lab-in th:nth-child(3){width:18%}
.lab-in td{padding:2px 2px}.lab-in input{width:100%;min-width:0;padding:8px 6px;font-size:14.5px;box-sizing:border-box}
.lab .lab-title{margin:12px 0 6px;font-size:17px}
.lab-t{width:100%;border-collapse:collapse;margin:6px 0 10px;font-size:15px;position:relative}
.lab-t th{text-align:left;font-size:12.5px;color:var(--muted);border-bottom:2px solid #8E1C42;padding:6px 6px}
.lab-t td{border-bottom:1px solid var(--line);padding:7px 6px;vertical-align:top}
.lab-paper img{max-width:100%}
@media print{.lab-paper{break-before:page}.lab-paper .btn{display:none}}
</style>"""

HI_PAIRS = (
    (BTN, "🧪 लैब रिपोर्ट लिखें"),
    ("Write lab report", "लैब रिपोर्ट लिखें"),
    ("Change lab report", "लैब रिपोर्ट बदलें"),
    ("Lab report", "लैब रिपोर्ट"),
    ("Blood test", "खून की जाँच"),
    ("Urine test", "पेशाब की जाँच"),
    ("ECG", "ईसीजी"),
    ("Other test", "कोई और जाँच"),
    ("Kind of test", "किस तरह की जाँच"),
    ("Type the results. They go straight into the patient's My reports.", "नतीजे लिखें। ये सीधे मरीज़ की मेरी रिपोर्ट्स में जाएँगे।"),
    ("Which test?", "कौन सी जाँच?"),
    ("Name of the report", "रिपोर्ट का नाम"),
    ("Date of the test", "जाँच की तारीख़"),
    ("Test", "जाँच"),
    ("Result", "नतीजा"),
    ("Unit", "यूनिट"),
    ("+ Add a row", "+ एक लाइन और"),
    ("What the report says", "रिपोर्ट में क्या लिखा है"),
    ("(for an X-ray or ultrasound: the findings)", "(एक्स-रे या अल्ट्रासाउंड में: जो दिखा)"),
    ("Note for the patient", "मरीज़ के लिए नोट"),
    ("Photo or PDF of the lab's paper", "लैब के कागज़ की फ़ोटो या PDF"),
    ("A new file replaces the old one. Leave it empty to keep the old one.", "नई फ़ाइल पुरानी की जगह लेगी। पुरानी रखनी हो तो खाली छोड़ दें।"),
    ("It goes into the patient's My reports at once, and they get a notification. The clinic's doctors can see it too.",
     "यह तुरंत मरीज़ की मेरी रिपोर्ट्स में चली जाएगी, और उन्हें नोटिफ़िकेशन जाएगा। क्लिनिक के डॉक्टर भी इसे देख सकते हैं।"),
    ("📤 Send lab report to the patient", "📤 लैब रिपोर्ट मरीज़ को भेजें"),
    ("Back to Bookings", "बुकिंग्स पर वापस"),
    (SENT_MSG, "लैब रिपोर्ट भेज दी। यह मरीज़ की मेरी रिपोर्ट्स में है, और उन्हें नोटिफ़िकेशन चला गया।"),
    ("Only the clinic can write lab reports.", "लैब रिपोर्ट सिर्फ़ क्लिनिक लिख सकता है।"),
    ("That booking was not found.", "यह बुकिंग नहीं मिली।"),
    ("That lab report was not found.", "यह लैब रिपोर्ट नहीं मिली।"),
    ("Choose the kind of test.", "जाँच की तरह चुनें।"),
    ("Pick the date of the test.", "जाँच की तारीख़ चुनें।"),
    ("Each result needs the name of the test.", "हर नतीजे के साथ जाँच का नाम लिखें।"),
    ("Write a result, what the report says, or add the lab's paper.", "कोई नतीजा, रिपोर्ट में क्या लिखा है, या लैब का कागज़ डालें।"),
    ("From the clinic", "क्लिनिक से"),
    ("Report No.", "रिपोर्ट नं."),
    ("Note from the clinic", "क्लिनिक का नोट"),
    ("Sent by the clinic through AK Healthcare. Ask your doctor what these results mean for you. In an emergency, call 108.",
     "क्लिनिक ने एके हेल्थकेयर से भेजी है। इन नतीजों का आपके लिए क्या मतलब है, यह अपने डॉक्टर से पूछें। इमरजेंसी में 108 पर कॉल करें।"),
    (NOT_ML, "लैब रिपोर्ट की यह कॉपी मेडिको-लीगल (कानूनी) काम के लिए मान्य नहीं है।"),
    ("The lab's paper", "लैब का कागज़"),
    ("Open the lab's paper (PDF)", "लैब का कागज़ खोलें (PDF)"),
    ("Ask AI about this report", "इस रिपोर्ट के बारे में एआई से पूछें"),
    ("Back to My reports", "मेरी रिपोर्ट्स पर वापस"),
    ("Change this lab report", "यह लैब रिपोर्ट बदलें"),
    ("Only the clinic sees this.", "यह सिर्फ़ क्लिनिक देखता है।"),
    ("This report came from the clinic. It cannot be changed.", "यह रिपोर्ट क्लिनिक से आई है। इसे बदला नहीं जा सकता।"),
)


def _merge_hi():
    H.HI = A.json.dumps({**A.json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
