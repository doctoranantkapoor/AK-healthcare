"""Second round of features from the comparisons (2026-12-03). Tables and rules:
supabase/migrations/20261203140000_abha_insurance_articles_mind_food.sql (patient rows private to their owner; RLS).

- /abha: the patient's ABHA number (Ayushman Bharat Health Account, 14 digits) and ABHA address (name@abdm), shown on
  the emergency card and the report for the doctor. Full ABDM linking (sharing records through the national network)
  needs the clinic's registration with the National Health Authority; until then the app keeps and shows the ID.
- /insurance: the patient's policies (insurer, policy number, TPA, helpline, valid until); the app sells nothing
  (that needs an IRDAI licence). /insurance/claim makes printable claim papers: paid consultations with receipt numbers,
  and the doctors' diagnoses and prescriptions for a period.
- /articles: health articles written by the clinic's doctors. Published ones are public (no sign-in). Only owner
  accounts write (the database stamps the doctor); a doctor can start from an AI first draft (NO_MED_RULE + safe_obj)
  that they must check, edit and publish under their own name.
- /mind: PHQ-9 (low mood) and GAD-7 (worry) questionnaires, free to use. Scores and plain next steps; Tele-MANAS
  14416 and 108 shown first when the self-harm question is answered above "not at all". Never names a medicine.
- /food: what the patient ate, by meal, today and the last 7 days.
"""
import re
from datetime import date, timedelta
from functools import wraps
from urllib.parse import quote

from flask import abort, g, make_response, request

import ak_app as A
import ak_doctors
import ak_home
from ak_app import app, esc

PLUS_CSS = """<style>
.abha{background:linear-gradient(135deg,#8E1C42,#5C1029);color:#fff;border-radius:18px;padding:18px;display:flex;flex-direction:column;gap:6px}
.abha small{opacity:.85;font-size:12px;letter-spacing:.08em;text-transform:uppercase;font-weight:700}.abha b{font-size:24px;letter-spacing:.06em}
.pol{border-left:4px solid var(--brand)}.pol .item{padding:7px 0}
.art-body h3{margin:14px 0 4px}.art-body p{margin:0 0 10px;line-height:1.65}.art-body ul{margin:0 0 10px;padding-left:22px;line-height:1.6}
.art-meta{display:flex;align-items:center;gap:10px}.art-card h3{margin:0}.art-card .sm{margin-top:4px}
.q{border-top:1px solid var(--line);padding:12px 0}.q:first-of-type{border-top:0}.q p{font-weight:700;margin:0 0 8px}
.q .opts4{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
.q .opts4 label{flex-direction:row;align-items:center;gap:8px;border:1.5px solid var(--line);border-radius:12px;padding:9px 10px;font-weight:600;color:var(--ink);cursor:pointer;background:#fff}
.q .opts4 label:has(input:checked){border-color:var(--brand);background:var(--brand-50)}
.q .opts4 input{width:auto}
.urgent{border:2px solid #B42318;background:#FFF5F5}.urgent .btn{align-self:flex-start}
.scorebig{font-size:44px;font-weight:800;color:var(--brand);line-height:1}
.meal{border-top:1px solid var(--line);padding:10px 0}.meal:first-of-type{border-top:0}
.claim td,.claim th{text-align:left;padding:8px 6px;border-top:1px solid var(--line);font-size:14px;vertical-align:top}.claim{width:100%;border-collapse:collapse}
@media print{header.bar,nav.tabs,.foot,.noprint,.toast{display:none!important}body{background:#fff!important}.card{box-shadow:none}}
</style>"""

I_ID, I_UMBRELLA, I_BOOK, I_MIND, I_FOOD = ak_home.I_ID, ak_home.I_UMBRELLA, ak_home.I_BOOK, ak_home.I_MIND, ak_home.I_FOOD


def uid():
    return g.user["id"]


def _day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def day_word(d):
    return d.strftime("%a %-d %b") + (d.strftime(" %Y") if d.year != A.now().year else "")


def _one(v, n):
    return " ".join(str(v or "").split())[:n]


def inr(n):
    """Indian grouping: 500000 -> '₹5,00,000'."""
    s = str(int(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = head + "," + tail
    return "₹" + s


def profile():
    rows = A.db_get("profiles", user_id=f"eq.{uid()}")
    return rows[0] if rows else {}


# ================================================================== ABHA
def abha_digits(v):
    d = re.sub(r"[\s-]", "", str(v or ""))
    return d if re.fullmatch(r"[0-9]{14}", d) else None


def abha_fmt(d):
    return f"{d[:2]}-{d[2:6]}-{d[6:10]}-{d[10:]}" if d and len(d) == 14 else ""


def abha_addr(v):
    a = str(v or "").strip().lower()
    if a and "@" not in a:
        a += "@abdm"
    return a if re.fullmatch(r"[a-z0-9._]{3,50}@[a-z]{2,10}", a) else None


@app.route("/abha", methods=["GET", "POST"])
@A.authed
def abha_page():
    if request.method == "POST":
        f = request.form
        if f.get("remove"):
            row = {"abha_number": None, "abha_address": None}
            msg = "Your ABHA details were removed from AK Healthcare."
        else:
            num_in, addr_in = (f.get("abha_number") or "").strip(), (f.get("abha_address") or "").strip()
            num, addr = abha_digits(num_in), abha_addr(addr_in)
            if num_in and not num:
                return A.go("/abha", "An ABHA number has 14 digits, like 91-1234-5678-9012.", True)
            if addr_in and not addr:
                return A.go("/abha", "An ABHA address looks like yourname@abdm.", True)
            if not num and not addr:
                return A.go("/abha", "Type your ABHA number or ABHA address first.", True)
            row = {"abha_number": num, "abha_address": addr}
            msg = "Saved. Your ABHA is on your emergency card and your report for the doctor."
        A.db("POST", "profiles", params={"on_conflict": "user_id"}, body={"user_id": uid(), **row},
             prefer="resolution=merge-duplicates,return=minimal")
        return A.go("/abha", msg)
    p = profile()
    num, addr = p.get("abha_number"), p.get("abha_address")
    saved = ""
    if num or addr:
        saved = ('<div class="abha"><small>ABHA · Ayushman Bharat Health Account</small>'
                 + (f'<b class="mono">{abha_fmt(num)}</b>' if num else "")
                 + (f'<span>{esc(addr)}</span>' if addr else "")
                 + f'<span class="sm" style="opacity:.9">{esc(g.user.get("name") or "")}</span></div>')
    form = ('<form method="post" class="card form"><h3>' + ("Change my ABHA" if saved else "Add my ABHA") + "</h3>"
            f'<label>ABHA number (14 digits)<input name="abha_number" inputmode="numeric" maxlength="20" value="{abha_fmt(num)}" placeholder="91-1234-5678-9012"></label>'
            f'<label>ABHA address (optional)<input name="abha_address" maxlength="60" value="{esc(addr or "")}" placeholder="yourname@abdm"></label>'
            '<button class="btn">Save</button>'
            + ('<button class="btn ghost" name="remove" value="1" formnovalidate>Remove my ABHA from the app</button>' if saved else "")
            + "</form>")
    body = (
        "<h2>ABHA health ID</h2>"
        '<p class="muted">Your free national health ID from the Government of India.</p>'
        + saved + form
        + '<details class="card"' + ("" if saved else " open") + '><summary><h3>What is ABHA?</h3></summary>'
        '<ul class="sm" style="margin:0;padding-left:18px;line-height:1.7">'
        '<li><b>ABHA</b> <span>means Ayushman Bharat Health Account. It is a free 14-digit health ID from the National Health Authority (NHA).</span></li>'
        "<li>With it, your records from hospitals, labs and clinics can be linked to one ID and shared with a doctor only when you agree.</li>"
        "<li>It is not insurance and it does not cost anything.</li>"
        "<li>You can make one with your Aadhaar or driving licence on the official ABHA website or the ABHA app.</li></ul>"
        '<a class="btn ghost sm" href="https://abha.abdm.gov.in/abha/v3/register" target="_blank" rel="noopener">Make my ABHA on the official website</a>'
        '<p class="muted sm">AK Healthcare is not yet connected to the national ABDM network, so records are not shared automatically. '
        "Show your ABHA number at hospitals and labs, and keep it here with your other details.</p></details>"
    )
    return A.page(PLUS_CSS + body, "/health", True)


def abha_cell():
    """For the emergency card: '' when there is no ABHA."""
    p = profile()
    if not p.get("abha_number") and not p.get("abha_address"):
        return ""
    v = esc(abha_fmt(p.get("abha_number"))) or esc(p.get("abha_address"))
    return f'<div class="cell wide"><small>ABHA health ID</small><b class="mono">{v}</b></div>'


# ================================================================== insurance
KINDS = (("private", "Health insurance"), ("employer", "From my employer"),
         ("government", "Government scheme (Ayushman Bharat PM-JAY, CGHS, ESIC, state)"), ("other", "Other"))
KIND_SHORT = {"private": "Health insurance", "employer": "From my employer", "government": "Government scheme", "other": "Other"}
KIND_WORDS = ("Group insurance", "Top-up policy", "Critical illness policy", "Bank account insurance", "Travel insurance",
              "International health insurance", "Company or office scheme", "Railway or defence scheme")


def kind_word(p):
    return (p.get("kind_other") if p.get("kind") == "other" else None) or KIND_SHORT.get(p.get("kind"), "")


def policies():
    return A.db_get("insurance_policies", user_id=f"eq.{uid()}", order="created_at")


def valid_chip(p):
    d = _day(p.get("valid_until"))
    if not d:
        return ""
    left = (d - A.now().date()).days
    if left < 0:
        return '<span class="chip bad">Ended</span>'
    if left <= 30:
        return f'<span class="chip warn"><span>Ends in</span> {left} <span>days</span></span>'
    return '<span class="chip">Active</span>'


@app.get("/insurance")
@A.authed
def insurance_page():
    ps = policies()
    cards = ""
    for p in ps:
        items = [("Policy number", f'<span class="mono">{esc(p["policy_no"])}</span>')]
        if p.get("member_id"):
            items.append(("Member ID", f'<span class="mono">{esc(p["member_id"])}</span>'))
        if p.get("tpa"):
            items.append(("TPA (claims helper)", esc(p["tpa"])))
        if p.get("helpline"):
            items.append(("Helpline", f'<a class="link" href="tel:{esc(re.sub(r"[^0-9+]", "", p["helpline"]))}">{esc(p["helpline"])}</a>'))
        if p.get("covers"):
            items.append(("Covers", esc(p["covers"])))
        if p.get("sum_insured"):
            items.append(("Sum insured", inr(p["sum_insured"])))
        if p.get("valid_until"):
            items.append(("Valid until", day_word(_day(p["valid_until"]))))
        cards += (f'<div class="card pol"><div class="between"><div><b style="font-size:17px">{esc(p["insurer"])}</b>'
                  f'<div class="muted sm">{esc(kind_word(p))}</div></div>{valid_chip(p)}</div>'
                  + "".join(f'<div class="item"><span class="muted sm">{k}</span><b>{v}</b></div>' for k, v in items)
                  + f'<form method="post" action="/insurance/{p["id"]}/delete" data-ask>{A.ask("Remove this policy from the app?", "Yes, remove", "The policy itself does not change. Only the app forgets it.")}'
                  '<button class="btn ghost sm">Remove</button></form></div>')
    kinds = "".join(f'<option value="{k}">{lab}</option>' for k, lab in KINDS)
    form = (f'<details class="card" id="add"{"" if ps else " open"}><summary><h3>Add a policy</h3></summary>'
            '<form method="post" action="/insurance/add" class="form" style="margin-top:8px">'
            f'<label>Type<select name="kind" data-other="kind_other">{kinds}</select></label>'
            + A.other_box("kind_other", "What kind of insurance?", sugg=KIND_WORDS, ph="For example: Group insurance") +
            '<label>Insurance company or scheme<input name="insurer" required maxlength="80" list="insurers" placeholder="For example Star Health, Ayushman Bharat"></label>'
            '<datalist id="insurers">' + "".join(f"<option>{n}</option>" for n in (
                "Star Health", "Niva Bupa", "Care Health", "HDFC ERGO", "ICICI Lombard", "Aditya Birla Health", "Tata AIG",
                "Bajaj Allianz", "New India Assurance", "United India Insurance", "National Insurance", "Oriental Insurance",
                "SBI General", "ManipalCigna", "Ayushman Bharat PM-JAY", "CGHS", "ESIC")) + "</datalist>"
            '<div class="two"><label>Policy number<input name="policy_no" required maxlength="40"></label>'
            '<label>Member ID (optional)<input name="member_id" maxlength="40"></label></div>'
            '<div class="two"><label>TPA (optional)<input name="tpa" maxlength="80" placeholder="For example Medi Assist"></label>'
            '<label>Helpline (optional)<input name="helpline" inputmode="tel" maxlength="20"></label></div>'
            '<label>Who it covers (optional)<input name="covers" maxlength="120" placeholder="For example me, my wife and two children"></label>'
            '<div class="two"><label>Sum insured in ₹ (optional)<input name="sum_insured" type="number" min="0" max="100000000"></label>'
            f'<label>Valid until (optional)<input name="valid_until" type="date" min="2000-01-01"></label></div>'
            '<button class="btn">Save policy</button></form></details>')
    claim = ('<div class="card"><h3>Claim papers</h3><p class="muted sm">Many policies pay back doctor fees (OPD cover). '
             'Make one page with your paid consultations, receipt numbers and the doctor\'s notes, ready to print or attach.</p>'
             '<a class="btn sm" href="/insurance/claim">Make claim papers</a></div>')
    body = ("<h2>My insurance</h2>"
            '<p class="muted">Keep your policy details ready for the hospital. AK Healthcare does not sell insurance.</p>'
            + cards + form + claim)
    return A.page(PLUS_CSS + body, "/health", True)


@app.post("/insurance/add")
@A.authed
def insurance_add():
    f = request.form
    kind = f.get("kind") if f.get("kind") in KIND_SHORT else "private"
    insurer, pno = _one(f.get("insurer"), 80), _one(f.get("policy_no"), 40)
    if not insurer or not pno:
        return A.go("/insurance#add", "Type the insurance company and the policy number.", True)
    kind_other = A.other_val(f, "kind", "kind_other")
    if kind == "other" and not kind_other:
        return A.go("/insurance#add", "Write what kind of insurance it is.", True)
    helpline = _one(f.get("helpline"), 20)
    if helpline and not re.fullmatch(r"[0-9+ -]{3,20}", helpline):
        return A.go("/insurance#add", "The helpline can have only numbers, spaces, + and -.", True)
    try:
        si = int(f.get("sum_insured") or 0) or None
    except ValueError:
        si = None
    if si is not None and not (0 <= si <= 100000000):
        si = None
    vu = _day(f.get("valid_until"))
    row = {"kind": kind, "insurer": insurer, "policy_no": pno, "member_id": _one(f.get("member_id"), 40) or None,
           "tpa": _one(f.get("tpa"), 80) or None, "helpline": helpline or None, "covers": _one(f.get("covers"), 120) or None,
           "sum_insured": si, "valid_until": vu.isoformat() if vu and vu.year >= 2000 else None}
    if kind_other:
        row["kind_other"] = kind_other
    try:
        A.db("POST", "insurance_policies", body=row, prefer="return=minimal")
    except A.Fail as e:
        return A.go("/insurance#add", "You can keep up to 10 policies." if "up to" in str(e) else "That policy could not be saved.", True)
    return A.go("/insurance", "Policy saved")


@app.post("/insurance/<int:pid>/delete")
@A.authed
def insurance_delete(pid):
    A.db("DELETE", "insurance_policies", {"id": f"eq.{pid}", "user_id": f"eq.{uid()}"}, prefer="return=minimal")
    return A.go("/insurance", "Policy removed")


def insurance_cell():
    """For the emergency card: the policies that have not ended."""
    ok = [p for p in policies() if not _day(p.get("valid_until")) or _day(p["valid_until"]) >= A.now().date()]
    if not ok:
        return ""
    txt = "<br>".join(esc(p["insurer"]) + f' · <span class="mono">{esc(p["policy_no"])}</span>'
                      + (f' · <a class="link" href="tel:{esc(re.sub(r"[^0-9+]", "", p["helpline"]))}">{esc(p["helpline"])}</a>' if p.get("helpline") else "")
                      for p in ok[:3])
    return f'<div class="cell wide"><small>Health insurance</small><b style="font-size:15px">{txt}</b></div>'


@app.get("/insurance/claim")
@A.authed
def insurance_claim():
    import ak_visit
    today = A.now().date()
    a = request.args
    start = _day(a.get("from")) or (today - timedelta(days=365))
    end = _day(a.get("to")) or today
    if start > end:
        start, end = end, start
    ps, bookings, notes, p = A.par(
        policies,
        lambda: A.db_get("bookings", user_id=f"eq.{uid()}", order="starts_at",
                         starts_at=f"gte.{start.isoformat()}", limit="200"),
        lambda: A.db_get("visit_notes", user_id=f"eq.{uid()}", select="booking_id,doctor,diagnosis,medicines,tests,created_at"),
        profile)
    paid = [b for b in bookings if ak_visit.paid(b) and _day(b["starts_at"]) <= end]
    nmap = {n["booking_id"]: n for n in notes}
    pid = a.get("p", "")
    pol = next((x for x in ps if str(x["id"]) == pid), ps[0] if ps else None)
    rows = ""
    for b in paid:
        n = nmap.get(b["id"])
        meds = ", ".join(m["name"] + (f' ({m["dose"]})' if m.get("dose") else "") for m in (n or {}).get("medicines") or [])
        extra = ""
        if n:
            extra = ((f'<div class="sm"><span class="muted">Diagnosis:</span> {esc(n["diagnosis"])}</div>' if n.get("diagnosis") else "")
                     + (f'<div class="sm"><span class="muted">Prescribed:</span> {esc(meds)}</div>' if meds else "")
                     + (f'<div class="sm"><span class="muted">Tests:</span> {esc(n["tests"])}</div>' if n.get("tests") else ""))
        rows += (f'<tr><td>{A.fmt_dt(b["starts_at"])}</td><td><b>{esc(A.svc_of(b)[2])}</b><div class="sm">{esc(b.get("patient_name") or "")}</div>{extra}'
                 f'<div class="noprint sm"><a class="link" href="/booking/{b["id"]}/receipt">Receipt</a>'
                 + (f' · <a class="link" href="/notes/{b["id"]}">Prescription</a>' if n else "") + "</div></td>"
                 f'<td class="mono">AK-{b["id"]:06d}</td><td>{A.rupees(b["amount"])}</td></tr>')
    total = sum(b["amount"] for b in paid)
    pol_line = ""
    if pol:
        pol_line = (f'<div class="item"><span class="muted sm">Insurance</span><b>{esc(pol["insurer"])} · <span class="mono">{esc(pol["policy_no"])}</span>'
                    + (f' · <span>Member ID</span> <span class="mono">{esc(pol["member_id"])}</span>' if pol.get("member_id") else "") + "</b></div>")
    pick = ""
    if len(ps) > 1:
        pick = ('<label>Policy<select name="p">' + "".join(
            f'<option value="{x["id"]}"{" selected" if pol and x["id"] == pol["id"] else ""}>{esc(x["insurer"])}</option>' for x in ps)
            + "</select></label>")
    abha = abha_fmt(p.get("abha_number"))
    body = (
        '<div class="row noprint" style="justify-content:space-between"><a class="btn ghost sm" href="/insurance">Back</a>'
        '<button class="btn sm" onclick="print()">Print or save as PDF</button></div>'
        "<h2>Claim papers</h2>"
        f'<form class="card form noprint" method="get"><div class="two"><label>From<input type="date" name="from" value="{start.isoformat()}"></label>'
        f'<label>To<input type="date" name="to" value="{end.isoformat()}" max="{today.isoformat()}"></label></div>{pick}'
        '<button class="btn ghost sm">Show</button></form>'
        f'<div class="card"><div class="rx-brand">{A.LOGO}<div><b>AK Healthcare</b><div class="muted sm">akhealthcare.site</div></div></div>'
        f'<div class="item"><span class="muted sm">Patient</span><b>{esc(g.user.get("name") or "")}</b></div>'
        + (f'<div class="item"><span class="muted sm">ABHA</span><b class="mono">{abha}</b></div>' if abha else "")
        + pol_line
        + f'<div class="item"><span class="muted sm">Period</span><b>{day_word(start)} – {day_word(end)}</b></div>'
        + (f'<div style="overflow-x:auto"><table class="claim"><tr><th>Date</th><th>Consultation</th><th>Receipt</th><th>Amount</th></tr>{rows}'
           f'<tr><td colspan="3"><b>Total paid</b></td><td><b>{A.rupees(total)}</b></td></tr></table></div>'
           if paid else '<p class="muted">No paid consultations in this period.</p>')
        + f'<p class="muted sm"><span>Fees received by</span> <b>{A.LEGAL_NAME}</b> <span>(operator of AK Healthcare).</span></p></div>'
        '<div class="card noprint"><h3>What insurers usually ask for</h3><ul class="sm" style="margin:0;padding-left:18px;line-height:1.7">'
        "<li>Their own claim form (on the insurer's website or app).</li><li>The receipt for each consultation.</li>"
        "<li>The doctor's prescription.</li><li>Test reports, if you had tests.</li></ul>"
        '<p class="muted sm">Open each receipt and prescription above to print it too. Check your policy for what it covers.</p></div>'
    )
    return A.page(PLUS_CSS + ak_visit.VCSS + body, "/health", True)


# ================================================================== articles by the clinic's doctors
TOPICS = ("General health", "Heart and blood pressure", "Diabetes", "Teeth and mouth", "Children", "Women's health",
          "Mind and sleep", "Food and exercise", "Seasonal illness", "Older people")


def maybe_user(fn):
    """Public page that also knows who is signed in (doctors see their drafts)."""
    @wraps(fn)
    def wrapper(*a, **k):
        try:
            u = A.session()  # None quickly when there are no sign-in cookies
        except Exception:
            u = None
        g.user = u
        resp = make_response(fn(*a, **k))
        if u and u.get("new"):
            A.set_session(resp, u["new"])
        return resp
    return wrapper


def viewer_doc():
    u = getattr(g, "user", None)
    if not u or (u.get("email") or "").lower() not in A.OWNER_EMAILS:
        return None
    import ak_chat
    return ak_chat.EMAIL_DOC.get((u.get("email") or "").lower())


def art_get(**params):
    u = getattr(g, "user", None)
    params.setdefault("select", "*")
    r = A.http("GET", "/rest/v1/articles", (u or {}).get("token"), params=params)
    return r.json() if r.ok and isinstance(r.json(), list) else []


def doc_name(key):
    return ak_doctors.DOCS.get(key, ("Doctor",))[0]


def render_body(text):
    """Plain text the doctor wrote -> safe HTML: blank lines split paragraphs, '## ' makes a heading, '- ' a list."""
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for block in re.split(r"\n\s*\n", (text or "").replace("\r", "").strip()):
        for line in block.split("\n"):
            s = line.strip()
            if not s:
                continue
            if s.startswith(("- ", "* ", "• ")):
                items.append(s[2:].strip())
                continue
            flush()
            if s.startswith("#"):
                out.append(f"<h3>{esc(s.lstrip('#').strip())}</h3>")
            else:
                out.append(f"<p>{esc(s)}</p>")
        flush()
    return "".join(out)


def art_card(a, mine=False):
    status = "" if a["status"] == "published" else '<span class="chip warn">Draft</span>'
    when = A.fmt_dt(a.get("published_at") or a["updated_at"]).split(",")[0]
    return (f'<a class="card art-card rowlink" href="/articles/{a["id"]}"><div class="between"><h3>{esc(a["title"])}</h3>{status}</div>'
            + (f'<div class="sm">{esc(a["summary"])}</div>' if a.get("summary") else "")
            + f'<div class="muted sm">{esc(doc_name(a["doctor"]))} · {when}'
            + (f' · <span>{esc(a["topic"])}</span>' if a.get("topic") else "") + "</div></a>")


@app.get("/articles")
@maybe_user
def articles_page():
    topic = request.args.get("topic", "")
    params = {"order": "published_at.desc.nullslast,updated_at.desc", "limit": "100"}
    arts = art_get(**params)
    doc = viewer_doc()
    pub = [a for a in arts if a["status"] == "published" and (not topic or a.get("topic") == topic)]
    drafts = [a for a in arts if a["status"] != "published" and a["doctor"] == doc] if doc else []
    topics_have = sorted({a["topic"] for a in arts if a["status"] == "published" and a.get("topic")})
    chips = ""
    if len(topics_have) > 1:
        chips = ('<div class="seg">' + f'<a class="chip{"" if topic else " bad"}" href="/articles">All</a>'
                 + "".join(f'<a class="chip{" bad" if t == topic else ""}" href="/articles?topic={quote(t)}">{esc(t)}</a>' for t in topics_have) + "</div>")
    write = ""
    if doc:
        write = ('<div class="card"><b>Write for your patients</b><p class="muted sm">Short, clear articles help patients between visits. '
                 'Start from a blank page or an AI first draft that you check and edit.</p>'
                 '<a class="btn sm" href="/articles/new">Write an article</a></div>'
                 + (ak_home.sec("Your drafts") + "".join(art_card(a) for a in drafts) if drafts else ""))
    listing = "".join(art_card(a) for a in pub) or '<div class="card"><p class="muted">Our doctors have not published any articles yet. Please check again soon.</p></div>'
    body = ("<h2>Health articles</h2>"
            '<p class="muted">Written by our doctors, in simple words.</p>'
            + write + chips + (ak_home.sec("Published") if doc else "") + listing
            + __import__("ak_refs").patient_card())
    return A.page(PLUS_CSS + body, "/doctor", bool(getattr(g, "user", None)))


@app.get("/articles/<int:aid>")
@maybe_user
def article_view(aid):
    rows = art_get(id=f"eq.{aid}")
    if not rows:
        abort(404)
    a = rows[0]
    doc = viewer_doc()
    mine = doc and a["doctor"] == doc
    p = ak_doctors.prof(a["doctor"])
    quals = f'<span>{esc(p["qualifications"])}</span>' if p.get("qualifications") else ""
    when = A.fmt_dt(a.get("published_at") or a["updated_at"]).split(",")[0]
    tools = ""
    if mine:
        tools = (f'<div class="card noprint"><div class="row"><a class="btn sm" href="/articles/{aid}/edit">Edit</a>'
                 + ("" if a["status"] == "published" else '<span class="chip warn">Draft: only the clinic\'s doctors can see it</span>')
                 + "</div></div>")
    share_url = request.host_url.rstrip("/") + f"/articles/{aid}"
    share = ('<div class="row noprint"><a class="btn ghost sm" target="_blank" rel="noopener" '
             f'href="https://wa.me/?text={quote(a["title"] + " — " + share_url)}">Share on WhatsApp</a>'
             '<button class="btn ghost sm" onclick="print()">Print</button></div>')
    body = (
        tools
        + f'<article class="card"><div class="lbl">{esc(a.get("topic") or "Health article")}</div><h1 style="font-size:26px">{esc(a["title"])}</h1>'
        + (f'<p class="muted">{esc(a["summary"])}</p>' if a.get("summary") else "")
        + f'<a class="art-meta rowlink" href="/doctors/{a["doctor"]}">{ak_doctors.avatar(a["doctor"])}<div><b>{esc(doc_name(a["doctor"]))}</b>'
        f'<div class="muted sm">{quals}{" · " if quals else ""}{when}</div></div></a>'
        f'<div class="art-body">{render_body(a["body"])}</div>'
        '<p class="muted sm">This is general health information, not advice for you personally. '
        "Do not start, stop or change a medicine because of an article. For your own health, book a consultation. In an emergency, call 108.</p>"
        "</article>"
        + share
        + '<div class="card noprint"><b>Have a question about your own health?</b><div class="row" style="margin-top:8px">'
        '<a class="btn sm" href="/doctor">See a doctor</a><a class="btn ghost sm" href="/articles">More articles</a></div></div>'
    )
    return A.page(PLUS_CSS + body, "/doctor", bool(getattr(g, "user", None)))


def art_form(a, aid=None, err=""):
    topics = "".join(f"<option>{esc(t)}</option>" for t in TOPICS)
    action = f"/articles/{aid}/edit" if aid else "/articles/new"
    ai = (a or {}).get("ai_draft")
    return (
        (f'<div class="card" role="alert"><b>{esc(err)}</b></div>' if err else "")
        + ('' if aid else
           '<form method="post" action="/articles/ai-draft" class="card form" id="aidraft"><h3>Start from an AI first draft</h3>'
           '<p class="muted sm">Type a topic. The AI writes a simple first draft without medicine names or doses. '
           'You must read it, correct it and add your own advice before you publish it under your name.</p>'
           '<label>Topic<input name="topic_text" maxlength="120" required placeholder="For example: How to check your blood pressure at home"></label>'
           f'<label>Area<select name="topic">{topics}</select></label>'
           '<button class="btn ghost" id="aibtn">Write a first draft</button></form>')
        + f'<form method="post" action="{action}" class="card form"><h3>{"Edit article" if aid else "Your article"}</h3>'
        + ('<p class="sm" style="background:var(--brand-50);border-radius:12px;padding:10px"><b>AI first draft.</b> '
           'Read every line and change anything that is not right before you publish.</p>' if ai else "")
        + f'<input type="hidden" name="ai_draft" value="{"1" if ai else ""}">'
        f'<label>Title<input name="title" required minlength="5" maxlength="120" value="{esc((a or {}).get("title") or "")}"></label>'
        f'<label>Area<input name="topic" list="topics" maxlength="40" value="{esc((a or {}).get("topic") or "")}"></label>'
        f'<datalist id="topics">{topics}</datalist>'
        f'<label>One-line summary<input name="summary" maxlength="240" value="{esc((a or {}).get("summary") or "")}"></label>'
        f'<label>Article<textarea name="body" rows="16" required minlength="50" maxlength="20000">{esc((a or {}).get("body") or "")}</textarea></label>'
        '<p class="muted sm">Tips: leave an empty line between paragraphs. Start a line with ## for a heading and with - for a list.</p>'
        '<div class="row"><button class="btn" name="status" value="published">Publish</button>'
        '<button class="btn ghost" name="status" value="draft">Save as draft</button></div></form>'
        + (f'<form method="post" action="/articles/{aid}/delete" class="card" data-ask>{A.ask("Delete this article?")}'
           '<button class="btn ghost sm">Delete this article</button></form>' if aid else "")
    )


AI_JS = """<script>(function(){var f=document.getElementById('aidraft');if(!f)return;f.addEventListener('submit',function(){
var b=document.getElementById('aibtn');b.disabled=true;b.textContent='Writing… about 20 seconds';});})();</script>"""


def need_doc():
    import ak_chat
    if (g.user.get("email") or "").lower() not in A.OWNER_EMAILS or not ak_chat.my_doctor():
        return None
    return ak_chat.my_doctor()


def art_row(f):
    row = {"title": _one(f.get("title"), 120), "topic": _one(f.get("topic"), 40) or None,
           "summary": _one(f.get("summary"), 240) or None,
           "body": (f.get("body") or "").replace("\r", "").strip()[:20000],
           "status": "published" if f.get("status") == "published" else "draft"}
    if len(row["title"]) < 5:
        return None, "The title needs at least 5 letters."
    if len(row["body"]) < 50:
        return None, "The article needs at least a few sentences."
    return row, ""


@app.route("/articles/new", methods=["GET", "POST"])
@A.authed
def article_new():
    if not need_doc():
        return A.go("/articles", "Only the clinic's doctors can write articles.", True)
    if request.method == "POST":
        row, err = art_row(request.form)
        if not row:
            return A.page(PLUS_CSS + "<h2>Write an article</h2>" + art_form(dict(request.form), err=err), "/doctor", True)
        row["ai_draft"] = bool(request.form.get("ai_draft"))
        out = A.db("POST", "articles", body=row, prefer="return=representation")
        aid = out[0]["id"] if out else None
        return A.go(f"/articles/{aid}" if aid else "/articles", "Published. Patients can read it now." if row["status"] == "published" else "Saved as a draft.")
    return A.page(PLUS_CSS + "<h2>Write an article</h2>" + art_form({}), "/doctor", True, AI_JS)


@app.post("/articles/ai-draft")
@A.authed
def article_ai_draft():
    doc = need_doc()
    if not doc:
        return A.go("/articles", "Only the clinic's doctors can write articles.", True)
    import ak_ai
    topic_text = _one(request.form.get("topic_text"), 120)
    area = _one(request.form.get("topic"), 40)
    if not topic_text:
        return A.go("/articles/new", "Type a topic first.", True)
    role = "a family doctor (general physician)" if doc == "anil" else "a dentist"
    system = ("You write the FIRST DRAFT of a short health article for patients of a small clinic in India. "
              f"The author is {role}, who will check and edit it before publishing. Plain, warm, simple English for people "
              "with little medical knowledge; short sentences; no jargon (explain any medical word). 350 to 550 words. "
              "Structure: two or three short opening sentences, then 3 to 5 sections, each starting with a line '## Heading', "
              "using '- ' bullet lines where helpful. Include a section on when to see a doctor soon, and when to call 108 in an "
              "emergency. Indian context (food, climate, habits) where it helps. Do not invent statistics or studies. "
              "Return JSON only: {\"title\": \"...\", \"summary\": \"one sentence\", \"body\": \"...\"}." + ak_ai.NO_MED_RULE)
    out, err = ak_ai.gemini_parts(system, [{"text": f"Topic: {topic_text}\nArea: {area}"}], json_mode=True, max_tokens=4000)
    if err or not isinstance(out, dict):
        return A.go("/articles/new", err or "The AI could not write a draft. Please try again.", True)
    out = ak_ai.safe_obj(out)
    draft = {"title": _one(out.get("title"), 120) or topic_text, "summary": _one(out.get("summary"), 240),
             "body": str(out.get("body") or "")[:20000], "topic": area, "ai_draft": True}
    return A.page(PLUS_CSS + "<h2>Write an article</h2>" + art_form(draft), "/doctor", True)


@app.route("/articles/<int:aid>/edit", methods=["GET", "POST"])
@A.authed
def article_edit(aid):
    doc = need_doc()
    rows = A.db_get("articles", id=f"eq.{aid}") if doc else []
    if not rows or rows[0]["doctor"] != doc:
        return A.go("/articles", "Only the doctor who wrote this article can change it.", True)
    if request.method == "POST":
        row, err = art_row(request.form)
        if not row:
            return A.page(PLUS_CSS + "<h2>Edit article</h2>" + art_form({**rows[0], **request.form}, aid, err), "/doctor", True)
        A.db("PATCH", "articles", {"id": f"eq.{aid}"}, row, "return=minimal")
        return A.go(f"/articles/{aid}", "Published. Patients can read it now." if row["status"] == "published" else "Saved as a draft.")
    return A.page(PLUS_CSS + "<h2>Edit article</h2>" + art_form(rows[0], aid), "/doctor", True)


@app.post("/articles/<int:aid>/delete")
@A.authed
def article_delete(aid):
    if not need_doc():
        return A.go("/articles", "Only the clinic's doctors can delete articles.", True)
    A.db("DELETE", "articles", {"id": f"eq.{aid}"}, prefer="return=minimal")
    return A.go("/articles", "Article deleted")


# ================================================================== mental-health check (PHQ-9, GAD-7)
ANS = (("0", "Not at all"), ("1", "Several days"), ("2", "More than half the days"), ("3", "Nearly every day"))
PHQ9 = ("Little interest or pleasure in doing things",
        "Feeling down, depressed or hopeless",
        "Trouble falling or staying asleep, or sleeping too much",
        "Feeling tired or having little energy",
        "Poor appetite or overeating",
        "Feeling bad about yourself, or that you are a failure or have let yourself or your family down",
        "Trouble concentrating on things, such as reading the newspaper or watching television",
        "Moving or speaking so slowly that other people could have noticed, or being so fidgety or restless that you have been moving around a lot more than usual",
        "Thoughts that you would be better off dead, or of hurting yourself in some way")
GAD7 = ("Feeling nervous, anxious or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it is hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid, as if something awful might happen")
CHECKS = {"phq9": ("Low mood check", "PHQ-9", PHQ9), "gad7": ("Worry and stress check", "GAD-7", GAD7)}


def band(kind, s):
    if kind == "phq9":
        return ("Very few signs", "good") if s <= 4 else ("Mild", "warn") if s <= 9 else ("Moderate", "bad") if s <= 14 else (
            "Moderately severe", "bad") if s <= 19 else ("Severe", "bad")
    return ("Very few signs", "good") if s <= 4 else ("Mild", "warn") if s <= 9 else ("Moderate", "bad") if s <= 14 else ("Severe", "bad")


HELP_CARD = ('<div class="card urgent" role="alert"><h3>Please talk to someone today</h3>'
             '<p>You said you have had thoughts of being better off dead or of hurting yourself. You are not alone, and help works.</p>'
             '<p><b>Tele-MANAS</b> <span>is free, open 24 hours, and you can talk in your own language.</span></p>'
             '<a class="btn" href="tel:14416">Call Tele-MANAS 14416</a>'
             '<p class="sm"><span>Or call</span> <a class="link" href="tel:18008914416">1-800-891-4416</a>. '
             '<span>If you might act on these thoughts now, call</span> <a class="link" href="tel:108">108</a> '
             '<span>or go to the nearest hospital. Tell someone you trust.</span></p></div>')


@app.route("/mind", methods=["GET", "POST"])
@A.authed
def mind_page():
    kind = request.values.get("t", "phq9")
    kind = kind if kind in CHECKS else "phq9"
    title, short, qs = CHECKS[kind]
    if request.method == "POST":
        f = request.form
        vals = [f.get(f"q{i}") for i in range(len(qs))]
        if any(v not in ("0", "1", "2", "3") for v in vals):
            return A.go(f"/mind?t={kind}", "Answer every question, then tap See my result.", True)
        score = sum(int(v) for v in vals)
        harm = kind == "phq9" and vals[8] != "0"
        saved = ""
        if f.get("save"):
            try:
                A.db("POST", "mind_checks", body={"kind": kind, "score": score}, prefer="return=minimal")
                saved = '<p class="muted sm">Saved in your history. Only you can see it.</p>'
            except A.Fail:
                saved = ""
        word, cls = band(kind, score)
        top = 27 if kind == "phq9" else 21
        if score <= 4:
            advice = "Your answers do not show many signs right now. Keep doing what helps you: sleep, movement, time with people you like."
        elif score <= 9:
            advice = ("Some signs. Talk to someone you trust, keep a regular routine, and do this check again in two weeks. "
                      "If it does not get better, or it gets in the way of your day, see your doctor.")
        else:
            advice = ("These feelings are common and they can be treated. Please talk to your doctor soon. "
                      "A doctor can talk it through with you and decide what help is right for you.")
        body = ("<h2>Your result</h2>"
                + (HELP_CARD if harm else "")
                + f'<div class="card"><div class="lbl">{esc(title)} · {short}</div>'
                f'<div class="row" style="align-items:baseline;gap:8px"><span class="scorebig">{score}</span><span class="muted">/ {top}</span>'
                f'<span class="chip {cls}">{word}</span></div><p>{advice}</p>{saved}'
                '<div class="row"><a class="btn sm" href="/doctor">See a doctor</a>'
                f'<a class="btn ghost sm" href="/mind?t={"gad7" if kind == "phq9" else "phq9"}">'
                f'{"Do the worry and stress check" if kind == "phq9" else "Do the low mood check"}</a></div></div>'
                + ("" if harm else '<p class="muted sm"><span>Feeling very low? Tele-MANAS is free and open 24 hours:</span> <a class="link" href="tel:14416">14416</a>.</p>')
                + '<p class="muted sm">This is a screening check, not a diagnosis. Only a doctor can diagnose depression or anxiety.</p>')
        return A.page(PLUS_CSS + body, "/health", True)
    hist = A.db_get("mind_checks", user_id=f"eq.{uid()}", order="created_at.desc", limit="12")
    tabs = ('<div class="seg">' + "".join(
        f'<a class="chip{" bad" if k == kind else ""}" href="/mind?t={k}" aria-current="{"page" if k == kind else "false"}">{esc(v[0])}</a>'
        for k, v in CHECKS.items()) + "</div>")
    qhtml = "".join(
        f'<fieldset class="q" style="border:0;margin:0"><legend><p><span>{i + 1}.</span> {esc(q)}</p></legend><div class="opts4">'
        + "".join(f'<label><input type="radio" name="q{i}" value="{v}" required>{lab}</label>' for v, lab in ANS)
        + "</div></fieldset>" for i, q in enumerate(qs))
    hist_html = ""
    if hist:
        hist_html = ('<details class="card"><summary><h3>My earlier results</h3></summary>'
                     + "".join(f'<div class="item"><div><b>{esc(CHECKS[h["kind"]][0])}</b><div class="muted sm">{A.fmt_dt(h["created_at"])}</div></div>'
                               f'<div class="row"><span class="chip {band(h["kind"], h["score"])[1]}">{h["score"]} · <span>{band(h["kind"], h["score"])[0]}</span></span>'
                               f'<form class="inline" method="post" action="/mind/{h["id"]}/delete" data-ask>{A.ask("Delete this result?")}<button class="btn ghost sm" aria-label="Delete">✕</button></form></div></div>'
                               for h in hist) + "</details>")
    body = ("<h2>Mood and stress check</h2>"
            '<p class="muted">A few questions doctors use. Private, and takes 2 minutes.</p>'
            + tabs
            + f'<form method="post" class="card form"><input type="hidden" name="t" value="{kind}">'
            f'<h3>{esc(title)}</h3><p class="muted sm">Over the last 2 weeks, how often have you been bothered by these?</p>'
            + qhtml
            + '<label style="flex-direction:row;align-items:center;gap:8px"><input type="checkbox" name="save" value="1" checked><span>Save my result in my history (only I can see it)</span></label>'
            '<button class="btn">See my result</button></form>'
            + hist_html
            + '<div class="card"><b>Need to talk to someone now?</b><p class="sm"><span>Tele-MANAS is free, open 24 hours, in your language:</span> '
            '<a class="link" href="tel:14416">14416</a>. <span>In an emergency, call</span> <a class="link" href="tel:108">108</a>.</p></div>')
    return A.page(PLUS_CSS + body, "/health", True)


@app.post("/mind/<int:mid>/delete")
@A.authed
def mind_delete(mid):
    A.db("DELETE", "mind_checks", {"id": f"eq.{mid}", "user_id": f"eq.{uid()}"}, prefer="return=minimal")
    return A.go("/mind", "Deleted")


# ================================================================== food log
MEALS = (("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snack", "Snack"))


def meal_now():
    h = A.now().hour
    return "breakfast" if h < 11 else "lunch" if h < 16 else "snack" if h < 19 else "dinner"


@app.get("/food")
@A.authed
def food_page():
    today = A.now().date()
    rows = A.db_get("food_logs", user_id=f"eq.{uid()}", day=f"gte.{(today - timedelta(days=6)).isoformat()}",
                    order="day.desc,created_at")
    by_day = {}
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    todays = by_day.get(today.isoformat(), [])
    lab = dict(MEALS)

    def meals_html(items, delete=True):
        out = ""
        for k, name in MEALS:
            its = [r for r in items if r["meal"] == k]
            if not its:
                continue
            out += (f'<div class="meal"><div class="lbl">{name}</div>' + "".join(
                f'<div class="between"><span>{esc(r["what"])}</span>'
                + (f'<form class="inline" method="post" action="/food/{r["id"]}/delete" data-ask>{A.ask("Delete this meal?")}<button class="btn ghost sm" aria-label="Delete">✕</button></form>' if delete else "")
                + "</div>" for r in its) + "</div>")
        return out
    opts = "".join(f'<option value="{k}"{" selected" if k == meal_now() else ""}>{n}</option>' for k, n in MEALS)
    past = ""
    for d in sorted((k for k in by_day if k != today.isoformat()), reverse=True):
        past += f'<details class="card"><summary><h3>{day_word(_day(d))}</h3></summary>{meals_html(by_day[d], False)}</details>'
    missing = [lab[k] for k in ("breakfast", "lunch", "dinner") if not any(r["meal"] == k for r in todays)]
    body = ("<h2>Food log</h2>"
            '<p class="muted">Write what you eat. It helps you and your doctor see your habits.</p>'
            '<form method="post" action="/food/add" class="card form"><h3>Add what you ate</h3>'
            f'<div class="two"><label>Meal<select name="meal">{opts}</select></label>'
            f'<label>Day<input type="date" name="day" value="{today.isoformat()}" max="{today.isoformat()}" min="{(today - timedelta(days=30)).isoformat()}"></label></div>'
            '<label>What you ate<input name="what" required maxlength="300" placeholder="For example 2 roti, dal, sabzi, curd"></label>'
            '<button class="btn">Save</button></form>'
            + f'<div class="card"><h3>Today</h3>{meals_html(todays) or "<p class=muted>Nothing written yet today.</p>"}'
            + (f'<p class="muted sm"><span>Not written yet:</span> {", ".join(f"<span>{m}</span>" for m in missing)}</p>' if todays and missing else "") + "</div>"
            + past
            + '<details class="card"><summary><h3>A simple healthy plate</h3></summary><ul class="sm" style="margin:0;padding-left:18px;line-height:1.7">'
            "<li>Half the plate: vegetables and some fruit.</li><li>A quarter: dal, beans, eggs, fish, chicken or paneer.</li>"
            "<li>A quarter: roti, rice or millets, better if whole grain.</li><li>Less sugar, salt, fried food and sweet drinks.</li></ul>"
            '<p class="muted sm">If you have diabetes, kidney or heart disease, or are pregnant, ask your doctor what is right for you.</p></details>')
    return A.page(PLUS_CSS + body, "/health", True)


@app.post("/food/add")
@A.authed
def food_add():
    f = request.form
    meal = f.get("meal") if f.get("meal") in dict(MEALS) else meal_now()
    what = _one(f.get("what"), 300)
    today = A.now().date()
    d = _day(f.get("day")) or today
    if not what:
        return A.go("/food", "Write what you ate first.", True)
    if not (today - timedelta(days=30) <= d <= today):
        return A.go("/food", "Choose a day in the last 30 days.", True)
    try:
        A.db("POST", "food_logs", body={"day": d.isoformat(), "meal": meal, "what": what}, prefer="return=minimal")
    except A.Fail:
        return A.go("/food", "That could not be saved. Please try again.", True)
    return A.go("/food", "Saved")


@app.post("/food/<int:fid>/delete")
@A.authed
def food_delete(fid):
    A.db("DELETE", "food_logs", {"id": f"eq.{fid}", "user_id": f"eq.{uid()}"}, prefer="return=minimal")
    return A.go("/food", "Deleted")


# ================================================================== registration
ICONS = {"/abha": I_ID, "/insurance": I_UMBRELLA, "/insurance/": I_UMBRELLA, "/articles": I_BOOK, "/articles/": I_BOOK,
         "/mind": I_MIND, "/food": I_FOOD, "/rx-pairs": ak_home.I_PILL}
SUBS = {"/abha": "Your free national health ID from the Government of India.",
        "/insurance/claim": "Your paid consultations and the doctor's notes on one page.",
        "/articles/new": "Write for your patients. You publish it under your name.",
        "/rx-pairs": "The interaction alerts patients and doctors see."}
for k, v in ICONS.items():
    A.PAGE_ICONS.setdefault(k, v)
for k, v in SUBS.items():
    A.PAGE_SUBS.setdefault(k, v)
A.TAB_GROUPS["/health"] = tuple(A.TAB_GROUPS.get("/health", ())) + ("abha", "insurance", "mind", "food")
A.TAB_GROUPS["/doctor"] = tuple(A.TAB_GROUPS.get("/doctor", ())) + ("articles",)
A.EXPORT_TABLES += [("insurance", "insurance_policies", "created_at"), ("mood_checks", "mind_checks", "created_at.desc"),
                    ("food", "food_logs", "day.desc")]
