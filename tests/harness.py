"""Local test server: the real app with Supabase replaced by an in-memory fake that mirrors the SQL rules."""
import base64, json, os, re, secrets, sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as entry  # noqa
import ak_app as A
import ak_calls as C
import ak_chat as CH
import ak_visit as V
# Test identities: generic addresses stand in for the two owner accounts, so the tests never use the real ones.
ANIL_EMAIL, SID_EMAIL = "owner1@example.com", "owner2@example.com"
SID2_EMAIL = "owner3@example.com"  # Dr. Siddharth's second account
OWNER4_EMAIL = "owner4@example.com"  # an owner who is not one of the two doctors (like the 2026-12-07 owners)
A.OWNER_EMAILS.clear(); A.OWNER_EMAILS.update({ANIL_EMAIL, SID_EMAIL, SID2_EMAIL, OWNER4_EMAIL})
CH.DOCS["anil"] = CH.DOCS["anil"][:2] + (ANIL_EMAIL,); CH.DOCS["sid"] = CH.DOCS["sid"][:2] + (SID_EMAIL,)
CH.DOC_EMAILS.clear(); CH.DOC_EMAILS.update({"anil": (ANIL_EMAIL,), "sid": (SID_EMAIL, SID2_EMAIL)})
CH.EMAIL_DOC.clear(); CH.EMAIL_DOC.update({e: k for k, es in CH.DOC_EMAILS.items() for e in es})
A.FEEDBACK_TO = OWNER4_EMAIL  # Chandni Kapoor gets every feedback message (owner 2026-12-07)
A.FEEDBACK_READERS.clear(); A.FEEDBACK_READERS.update({OWNER4_EMAIL, ANIL_EMAIL})  # ANIL_EMAIL stands in for Dr. Anant here
from flask import request, Response

PORT = 5056
CALL_SECS = int(os.environ.get("CALL_SECS", "600"))
A.SB_URL = f"http://localhost:{PORT}/fake"
USERS = {"tok-s1": {"id": "44444444-4444-4444-8444-444444444444", "email": "reception@example.com", "name": "Reception"}, "tok-p1": {"id": "11111111-1111-4111-8111-111111111111", "email": "patient@example.com", "name": "Test Patient"},
         "tok-o1": {"id": "22222222-2222-4222-8222-222222222222", "email": ANIL_EMAIL, "name": "Dr Anil"},
         "tok-o2": {"id": "33333333-3333-4333-8333-333333333333", "email": SID_EMAIL, "name": "Dr Sid"},
         "tok-o1b": {"id": "22222222-2222-4222-8222-222222222222", "email": ANIL_EMAIL, "name": "Dr Anil"},
         "tok-o3": {"id": "55555555-5555-4555-8555-555555555555", "email": SID2_EMAIL, "name": "Dr Sid (2nd)"},
         "tok-o4": {"id": "77777777-7777-4777-8777-777777777777", "email": OWNER4_EMAIL, "name": "Chandni Test"},
         "tok-p2": {"id": "66666666-6666-4666-8666-666666666666", "email": "newpatient@example.com", "name": "New Patient"},
         "tok-p3": {"id": "88888888-8888-4888-8888-888888888888", "email": "noplace@example.com", "name": "No Place Yet"},
         "tok-n1": {"id": "99999999-9999-4999-8999-999999999999", "email": "abroad@example.com", "name": "Anna Petrova"}}
NOW = lambda: datetime.now(timezone.utc)
BOOK = {"id": 1, "user_id": "11111111-1111-4111-8111-111111111111", "patient_name": "Test Patient", "kind": "video", "doctor": "Dr. Anil Kapoor",
        "starts_at": NOW().isoformat(), "amount": 1500, "status": "confirmed", "utr": None, "room": None, "pay_id": "cf_123",
        "contact_phone": "9999999999", "paid_at": NOW().isoformat(), "created_at": NOW().isoformat()}
B2 = dict(BOOK, id=2, kind="appointment", doctor="Dr. Siddharth Kapoor", starts_at=(NOW() + timedelta(days=1, hours=2)).isoformat(), amount=250, status="awaiting_payment", pay_id=None, paid_at=None)
B3 = dict(BOOK, id=3, kind="appointment", doctor="Dr. Anil Kapoor", starts_at=(NOW() + timedelta(days=2, hours=3)).isoformat(), amount=1000, status="confirmed", pay_id="cf_456")
B4 = dict(BOOK, id=4, kind="video", doctor="Dr. Anil Kapoor", starts_at=(NOW() + timedelta(hours=3, minutes=20)).isoformat(), amount=1500, status="confirmed", pay_id="cf_789")
B5 = dict(BOOK, id=5, kind="appointment", doctor="Dr. Siddharth Kapoor", starts_at=(NOW() - timedelta(hours=3)).isoformat(), amount=250, status="confirmed", pay_id="cf_999")
B6 = dict(BOOK, id=6, kind="appointment", doctor="Dr. Anil Kapoor", starts_at=(NOW() + timedelta(minutes=50)).isoformat(), amount=1000, status="confirmed", pay_id="cf_606")
EXTRA = {2: B2, 3: B3, 4: B4, 5: B5} if os.environ.get("EXTRA") else {}
if os.environ.get("NEWF"): EXTRA[6] = B6
REPORTS = [{"id": 1, "user_id": BOOK["user_id"], "patient_name": "Test Patient", "title": "Full blood count", "kind": "blood", "report_date": "2026-11-20",
            "shared": True, "doctor": None, "doctor_notes": None, "file_path": None, "created_at": NOW().isoformat()},
           {"id": 2, "user_id": BOOK["user_id"], "patient_name": "Test Patient", "title": "Private scan", "kind": "ultrasound", "report_date": None,
            "shared": False, "doctor": None, "doctor_notes": None, "file_path": None, "created_at": NOW().isoformat()}] if os.environ.get("NEWF") else []
S = {"reports": REPORTS, "checks": {}, "dental": {}, "chat": [], "reads": {}, "audio": {}, "bookings": {1: BOOK, **EXTRA}, "calls": {}, "storage": {}, "nid": 1, "guests": {}, "gid": 1, "links": {}, "lid": 1}
def lock_ok(u):
    """Mirrors SQL lock_ok(): no keys for this account, or this session (the token here) unlocked in the last 12 hours."""
    if not u or not any(r["user_id"] == u["id"] for r in S.setdefault("locks", [])): return True
    v = S.setdefault("lsess", {}).get(u.get("tok") or u.get("token"))
    return bool(v and v[0] == u["id"] and NOW() - v[1] < timedelta(hours=12))
OWN = lambda u: bool(u) and u["email"] in A.OWNER_EMAILS and lock_ok(u)


class R:
    def __init__(self, data, status=200):
        self.status_code, self._d, self.ok, self.text, self.headers = status, data, 200 <= status < 300, json.dumps(data), {}

    def json(self):
        return self._d


def cstart(bid):
    t = [c["answered_at"] for c in S["calls"].values() if c["booking_id"] == bid and c.get("answered_at")]
    return min(t) if t else None


def tidy():
    for c in S["calls"].values():
        if c["status"] == "ringing" and NOW() - c["created"] > timedelta(seconds=90):
            c.update(status="missed")
        cs = cstart(c["booking_id"])
        if c["status"] == "active" and cs and NOW() - cs >= timedelta(seconds=CALL_SECS):
            c.update(status="ended", final=True)
    for g in S["guests"].values():
        if g["status"] in ("invited", "joined") and S["calls"][g["call"]]["status"] != "active":
            g["status"] = "left"
    for k in [k for k, l in S["links"].items() if S["guests"][l["from"]]["status"] != "joined" or S["guests"][l["to"]]["status"] != "joined"]:
        del S["links"][k]


def view(c, uid, gid):
    me = S["guests"].get(gid) if gid else None
    role = "guest" if gid else "patient" if c["patient_id"] == uid else "doctor" if c["answered_by"] == uid else "owner"
    joined = [g for g in sorted(S["guests"].values(), key=lambda g: g["id"]) if g["call"] == c["id"] and g["status"] == "joined"]
    if role == "patient":
        guests = [dict(id=g["id"], ver=g["ver_p"], offer=g["offer_p"], answer=g["answer_p"]) for g in joined]
    elif role == "doctor":
        guests = [dict(id=g["id"], name=g["name"], ver=g["ver_d"], offer=g["offer_d"], answer=g["answer_d"]) for g in joined]
    else:
        guests = []
    out = dict(id=c["id"], status=c["status"], final=c["final"], ver=c["ver"], role=role, guests=guests,
               offer=c["offer"] if role in ("patient", "doctor") else None, answer=c["answer"] if role in ("patient", "doctor") else None,
               patient=None if role == "patient" else c["patient_name"], doctor=c["doctor"])
    if me:
        out["me"] = dict(id=me["id"], status=me["status"], ver_p=me["ver_p"], answer_p=me["answer_p"], ver_d=me["ver_d"], answer_d=me["answer_d"])
        out["peers"] = [dict(id=g["id"]) for g in joined if g["id"] != me["id"]]
        out["links_out"] = [dict(to=l["to"], ver=l["ver"], answer=l["answer"]) for l in S["links"].values() if l["from"] == me["id"]]
        out["links_in"] = [dict(id=l["id"], ver=l["ver"], offer=l["offer"], **{"from": l["from"]}) for l in S["links"].values() if l["to"] == me["id"]]
    cs = cstart(c["booking_id"])
    out["left"] = None if not cs else max(0, int((cs + timedelta(seconds=CALL_SECS) - NOW()).total_seconds() + 0.999))
    return out


def gid_by_user(call, uid):
    return next((g["id"] for g in S["guests"].values() if g["call"] == call and g.get("user") == uid), None)


def gid_by_token(t):
    g = next((g for g in S["guests"].values() if g.get("token") == t), None)
    return g["id"] if g and g["status"] in ("invited", "joined") and S["calls"][g["call"]]["status"] == "active" else None


def guest_offer(gid, to, sdp):
    g = S["guests"].get(gid)
    if not g or g["status"] != "joined": return None
    g["offer_" + to], g["answer_" + to] = sdp, None; g["ver_" + to] += 1; return g["ver_" + to]


def link_offer(gid, to, sdp):
    me = S["guests"].get(gid)
    if not me or me["status"] != "joined" or to >= gid or S["guests"].get(to, {}).get("status") != "joined": return None
    l = next((l for l in S["links"].values() if l["from"] == gid and l["to"] == to), None)
    if not l:
        l = S["links"][S["lid"]] = dict(id=S["lid"], **{"from": gid}, to=to, ver=0, offer=None, answer=None); S["lid"] += 1
    l.update(offer=sdp, answer=None, ver=l["ver"] + 1); return l["ver"]


def link_answer(gid, lid, sdp, ver):
    l = S["links"].get(lid)
    if l and l["to"] == gid and l["ver"] == ver and l["offer"]:
        l["answer"] = sdp; return True
    return False


def leave(gid):
    g = S["guests"].get(gid)
    if g: g["status"] = "left"
    tidy(); return bool(g)


def lock_rpc(fn, a, u):
    L, SS = S.setdefault("locks", []), S.setdefault("lsess", {})
    if not u: return {"_err": "permission denied"}
    sid, owner = u.get("tok"), u["email"] in A.OWNER_EMAILS
    def secret():
        if a.get("p_secret") != A.PAY_SECRET: raise PermissionError
    try:
        if fn == "lock_state":
            v = SS.get(sid)
            return {"on": any(r["user_id"] == u["id"] for r in L), "until": (v[1] + timedelta(hours=12)).isoformat() if v and v[0] == u["id"] else None}
        if fn == "lock_add":
            secret()
            if not owner: return "not_owner"
            if not lock_ok(u): return "locked"
            if sum(1 for r in L if r["user_id"] == u["id"]) >= 5: return "full"
            if any(r["cred_id"] == a["p_cred"] for r in L): return "exists"
            L.append({"id": len(L) + 1 + S.setdefault("lock_n", 0), "user_id": u["id"], "cred_id": a["p_cred"], "public_key": a["p_key"], "alg": a["p_alg"], "sign_count": 0,
                      "label": (a.get("p_label") or "Phone")[:60], "created_at": NOW().isoformat(), "last_used_at": None})
            S["lock_n"] += 1
            SS[sid] = (u["id"], NOW()); return "ok"
        if fn == "lock_verified":
            secret()
            r = next((r for r in L if r["cred_id"] == a["p_cred"] and r["user_id"] == u["id"]), None)
            if not r: return "unknown"
            if r["sign_count"] > 0 and (a.get("p_count") or 0) <= r["sign_count"]: return "replay"
            r.update(sign_count=max(r["sign_count"], a.get("p_count") or 0), last_used_at=NOW().isoformat())
            SS[sid] = (u["id"], NOW()); return "ok"
        if fn == "lock_remove":
            if not lock_ok(u): return "locked"
            r = next((r for r in L if r["id"] == a["p_id"] and r["user_id"] == u["id"]), None)
            if not r: return "missing"
            L.remove(r)
            if not any(x["user_id"] == u["id"] for x in L):
                for k in [k for k, v in SS.items() if v[0] == u["id"]]: SS.pop(k)
            return "ok"
        if fn == "lock_others":
            if not OWN(u): return []
            out = []
            for t, x in USERS.items():
                if x["id"] != u["id"] and x["email"] in A.OWNER_EMAILS and any(r["user_id"] == x["id"] for r in L) and x["id"] not in [o["user"] for o in out]:
                    out.append({"user": x["id"], "name": x["name"], "keys": sum(1 for r in L if r["user_id"] == x["id"])})
            return out
        if fn == "lock_reset":
            if not OWN(u): return "not_allowed"
            if a["p_user"] == u["id"]: return "self"
            if not any(x["id"] == a["p_user"] and x["email"] in A.OWNER_EMAILS for x in USERS.values()): return "not_allowed"
            L[:] = [r for r in L if r["user_id"] != a["p_user"]]
            for k in [k for k, v in SS.items() if v[0] == a["p_user"]]: SS.pop(k)
            return "ok"
    except PermissionError:
        return {"_err": "not allowed"}
    return {"_err": "unknown function"}


@A.app.post("/fake/lock-age")
def fake_lock_age():
    """Tests: pretend this session was unlocked `hours` ago."""
    d = request.get_json(force=True)
    v = S.setdefault("lsess", {}).get(d["sid"])
    if v: S["lsess"][d["sid"]] = (v[0], NOW() - timedelta(hours=d["hours"]))
    return {"ok": bool(v)}


A_SECRET = lambda: __import__("ak_calls").server_secret()
import ak_place as _AP
_AP.fetch_rates = lambda: {"USD": 0.0108, "RUB": 0.897, "NPR": 1.6, "AED": 0.0396, "EUR": 0.0099, "GBP": 0.0083, "JPY": 1.7,
                           "BRL": 0.06, "NGN": 17.5, "SAR": 0.0405, "AUD": 0.0166, "CAD": 0.015}  # no network in tests
def _holds(b, n_):
    """mirrors busy_times/bookings_no_clash: an unpaid booking holds its time for 30 minutes"""
    return b["status"] != "cancelled" and (b["status"] != "awaiting_payment" or datetime.fromisoformat(b["created_at"]) > n_ - timedelta(minutes=30))
def _seed(b):
    """the fake's starting bookings (ids 1-6) sit at times counted from when the fake started (now + 2 hours ...), so at
    some hours of the day they fell within 15 minutes of one of the 10 booking times and the booking tests failed
    (28 Dec, 9 AM). They don't take a time from the booking tests; bookings the tests make still do."""
    return b["id"] < 7
def _clash(doctor, at, me_id=None):
    n_, t = NOW(), datetime.fromisoformat(at)
    return any(b["doctor"] == doctor and b["id"] != me_id and _holds(b, n_) and not _seed(b)
               and abs(datetime.fromisoformat(b["starts_at"]) - t) < timedelta(minutes=15) for b in S["bookings"].values())
CLASH = "That time is already booked. Please pick another time."
FAR = "You can book only today, tomorrow or the day after."
OFFSLOT = "Please tap one of the times shown: today, tomorrow or the day after, 11 AM to 1 PM or 3 to 5 PM."
SLOT_TIMES = {"11:00", "11:30", "12:00", "12:30", "13:00", "15:00", "15:30", "16:00", "16:30", "17:00"}
SUNDAY = "The clinic is closed on Sunday. Please pick another day."
import ak_slots as _SL
# The clinic is closed on Sunday (owner 2026-12-27). The tests run on any day of the week, so the fake closes a day
# the booking tests never use: 4 days from now (outside today, tomorrow and the day after). CLOSED=0/1/2 closes
# today / tomorrow / the day after instead (test_sunday.py). The words still say Sunday.
_SL.CLOSED = {(datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
               + timedelta(days=int(os.environ.get("CLOSED") or 4))).weekday()}
def _far(at):  # mirrors bookings_no_clash: later than the day after tomorrow (India dates), Sunday, or not one of the 10 times
    ist = timezone(timedelta(hours=5, minutes=30)); t = datetime.fromisoformat(at).astimezone(ist)
    if t.date() > NOW().astimezone(ist).date() + timedelta(days=2): return FAR
    if t.date().weekday() in _SL.CLOSED: return SUNDAY
    if t.strftime("%H:%M") not in SLOT_TIMES: return OFFSLOT
SCAN_TAKEN = "That time is already taken. Please pick another time."
def fake_scans(method, params, body, u):
    """mirrors scan_bookings: own rows or clinic staff; scan_bookings_guard (days, the 10 times, one per time and kind,
    3 waiting at most, a patient may only cancel); column grants"""
    rows = S.setdefault("scans", [])
    if not u: return R({"message": "permission denied"}, 401)
    staff = OWN(u) or u["email"] == "reception@example.com"
    live = lambda r: r["status"] in ("requested", "confirmed")
    if method == "GET":
        return R(_match([dict(r) for r in rows if r["user_id"] == u["id"] or staff], params))
    if method == "POST":
        if set(body) - {"patient_name", "kind", "part", "pregnancy", "asked_by", "note", "contact_phone", "starts_at"}:
            return R({"message": "permission denied for table scan_bookings"}, 403)
        if body.get("kind") not in ("xray", "ultrasound"): return R({"message": "violates check constraint"}, 400)
        msg = _far(body["starts_at"])
        if msg or datetime.fromisoformat(body["starts_at"]) < NOW() + timedelta(minutes=10): return R({"message": msg or OFFSLOT}, 400)
        if any(live(r) and r["kind"] == body["kind"] and datetime.fromisoformat(r["starts_at"]) == datetime.fromisoformat(body["starts_at"]) for r in rows):
            return R({"message": SCAN_TAKEN}, 400)
        if sum(1 for r in rows if r["user_id"] == u["id"] and r["status"] == "requested" and datetime.fromisoformat(r["starts_at"]) > NOW()) >= 3:
            return R({"message": "You already have 3 times waiting for the clinic. Please wait until the clinic confirms them."}, 400)
        r = dict({"part": None, "pregnancy": False, "asked_by": "none", "note": None, "contact_phone": None}, **body)
        r.update(id=len(rows) + 1, user_id=u["id"], status="requested", clinic_note=None, created_at=NOW().isoformat())
        if r["kind"] != "ultrasound": r["pregnancy"] = False
        rows.append(r); return R([dict(r)], 201)
    if method == "PATCH":
        if set(body) - {"status", "clinic_note", "starts_at"}: return R({"message": "permission denied for table scan_bookings"}, 403)
        out = []
        for r in _match([r for r in rows if r["user_id"] == u["id"] or staff], params):
            if not staff:
                if body.get("status") != "cancelled" or not live(r) or set(body) - {"status"}: return R({"message": "Only the clinic can change this."}, 400)
            new = dict(r, **body)
            if live(new) and any(x is not r and live(x) and x["kind"] == new["kind"] and datetime.fromisoformat(x["starts_at"]) == datetime.fromisoformat(new["starts_at"]) for x in rows):
                return R({"message": SCAN_TAKEN}, 400)
            r.update(body); out.append(dict(r))
        return R(out)
    return R({"message": "permission denied"}, 403)


def rpc(fn, a, u):
    tidy()
    if fn == "scan_busy":  # only the kind and the time, never who (like the SQL)
        n_ = NOW()
        return [{"kind": r["kind"], "starts_at": r["starts_at"]} for r in sorted(S.setdefault("scans", []), key=lambda r: r["starts_at"])
                if r["status"] in ("requested", "confirmed") and n_ - timedelta(minutes=15) < datetime.fromisoformat(r["starts_at"]) < n_ + timedelta(days=4)]
    if fn == "busy_times":  # only the doctor and the time, like the SQL
        n_ = NOW()
        S.setdefault("busy_calls", []).append(a.get("p_except"))
        return [{"doctor": b["doctor"], "starts_at": b["starts_at"]} for b in sorted(S["bookings"].values(), key=lambda b: b["starts_at"])
                if _holds(b, n_) and b["id"] != a.get("p_except") and not _seed(b)
                and n_ - timedelta(minutes=15) < datetime.fromisoformat(b["starts_at"]) < n_ + timedelta(days=92)]
    if fn == "doctor_stars":  # like the SQL: only each doctor's average and number of ratings, never who or what
        agg = {}
        for r in S.setdefault("tbl", {}).get("visit_ratings", []):
            bk = S["bookings"].get(r["booking_id"])
            if bk and bk["doctor"] in ("Dr. Anil Kapoor", "Dr. Siddharth Kapoor"): agg.setdefault(bk["doctor"], []).append(int(r["stars"]))
        return [{"doctor": d, "ratings": len(v), "average": round(sum(v) / len(v) + 1e-9, 1)} for d, v in agg.items()]
    if fn == "report_rx_put":  # like the SQL: the server secret, and only the signed-in patient's own report
        if a.get("p_secret") != A_SECRET(): return {"_err": "not allowed"}
        if a.get("p_pad") not in ("anil", "sid", "ak") or not isinstance(a.get("p_data"), dict): return {"_err": "bad input"}
        hit = [r for r in S["reports"] if r["id"] == a.get("p_report") and r["user_id"] == (u or {}).get("id")]
        for r in hit: r.update(rx_data=a["p_data"], pad=a["p_pad"])
        S.setdefault("rx_puts", []).append(a.get("p_report")); return bool(hit)
    if fn == "notif_add":  # like the SQL (20261230090000): the server secret; a user id or a family member's email; same tag replaces
        if a.get("p_secret") != A_SECRET(): return {"_err": "not allowed"}
        who = str(a.get("p_who") or "")
        tgt = next((x for x in USERS.values() if x["id"] == who or ("@" in who and x["email"].lower() == who.lower())), None)
        if not tgt: return False
        rows = S.setdefault("tbl", {}).setdefault("notifications", [])
        url = a.get("p_url") or "/"
        url = url if url.startswith("/") and not url.startswith("//") else "/"
        for r in [r for r in rows if r["user_id"] == tgt["id"] and r["tag"] == a.get("p_tag")]: rows.remove(r)
        S["nid"] = S.get("nid", 0) + 1
        rows.append({"id": 9000 + S["nid"], "user_id": tgt["id"], "tag": a["p_tag"][:80], "kind": a.get("p_kind") or "remind",
                     "title": a["p_title"][:200], "body": (a.get("p_body") or "")[:600], "url": url[:300],
                     "created_at": NOW().isoformat(), "read_at": None})  # ties: the newest id first
        return True
    if fn == "clinic_lab_put":  # like the SQL (migration 20261229120000): owners only, a confirmed booking, checked input
        if not OWN(u): return {"_err": "Only the clinic can send a lab report"}
        bk = S["bookings"].get(a.get("p_booking"))
        if not bk or bk.get("status") != "confirmed" or not bk.get("user_id"): return {"_err": "That booking was not found"}
        if a.get("p_kind") not in ("xray", "ultrasound", "blood", "ecg", "other"): return {"_err": "Choose the kind of report"}
        if not 1 <= len((a.get("p_title") or "").strip()) <= 120: return {"_err": "Give the report a name"}
        d_ = a.get("p_data") or {}
        if set(d_) - {"results", "findings", "note"} or len(d_.get("results") or []) > 30: return {"_err": "That lab report is not right"}
        fp = a.get("p_file_path")
        if fp and not re.fullmatch(r"clinic/[0-9a-f]{24}\.(jpg|png|webp|pdf)", fp): return {"_err": "That file is not right"}
        if not d_.get("results") and not (d_.get("findings") or "").strip() and not fp and not a.get("p_id"):
            return {"_err": "Write a result, the findings, or add the report paper"}
        res = "\n".join(f"{x['name']}: {x.get('result', '')} {x.get('unit', '')}".strip() for x in d_.get("results") or [])
        row = {"kind": a["p_kind"], "kind_other": a.get("p_kind_other") if a["p_kind"] == "other" else None, "title": a["p_title"].strip(),
               "report_date": a.get("p_date"), "lab_data": d_, "patient_name": bk.get("patient_name"),
               "notes": "Lab report from Kapoor Clinic, sent through AK Healthcare.\n" + res, "lab_writer": u["email"]}
        if a.get("p_id"):
            hit = [r for r in S["reports"] if r["id"] == a["p_id"] and r.get("lab_booking") == bk["id"]]
            if not hit: return {"_err": "That lab report was not found"}
            hit[0].update(row, file_path=fp or hit[0].get("file_path"), file_type=a.get("p_file_type") if fp else hit[0].get("file_type"))
            S.setdefault("lab_puts", []).append(hit[0]["id"]); return hit[0]["id"]
        rid = max([r["id"] for r in S["reports"]] + [0]) + 1
        S["reports"].append(dict(row, id=rid, user_id=bk["user_id"], doctor="Kapoor Clinic", shared=True, file_path=fp,
                                 file_type=a.get("p_file_type") if fp else None, read_at=NOW().isoformat(), lab_booking=bk["id"],
                                 created_at=NOW().isoformat(), doctor_notes=None))
        S.setdefault("lab_puts", []).append(rid); return rid
    if fn == "i18n_get": return dict(S.setdefault("i18n", {}).get(a.get("p_lang"), {}))
    if fn == "i18n_put":
        if a.get("p_secret") != A_SECRET(): return {"_err": "not allowed"}
        S.setdefault("i18n", {}).setdefault(a["p_lang"], {}).update(a["p_rows"]); S.setdefault("i18n_puts", []).append(a["p_lang"]); return len(a["p_rows"])
    if fn == "doctor_reviews":  # like the SQL: only shown comments the patient agreed to share, with initials and month
        out = []
        for r in sorted(S.setdefault("tbl", {}).get("visit_ratings", []), key=lambda r: r["created_at"], reverse=True):
            bk = S["bookings"].get(r["booking_id"])
            if not (bk and r.get("shown") and r.get("public_ok") and r.get("comment")): continue
            w = (bk.get("patient_name") or "").split("(")[0].split()
            ini = None if not w else (w[0][0].upper() + "." if len(w) == 1 else w[0][0].upper() + ". " + w[-1][0].upper() + ".")
            out.append({"doctor": bk["doctor"], "stars": r["stars"], "comment": r["comment"], "name": (r.get("public_name") or "").strip() or ini,
                        "month": datetime.fromisoformat(r["created_at"]).strftime("%b %Y")})
        return out
    if fn in ("due_refills", "due_missed", "due_visit_reminders", "due_followups", "due_rate_asks"):
        return S.get("fake_" + fn, [])
    uid = u["id"] if u else None
    if fn == "alarm_new":  # like the SQL: signed-in patient only; a 64-hex key, only its hash kept; the newest 5 phones
        if not u: return {"_err": "Please sign in first."}
        import secrets as _s, hashlib as _h
        tok = _s.token_hex(32); D = S.setdefault("tbl", {}).setdefault("alarm_devices", [])
        D.append({"id": max([r["id"] for r in D] or [0]) + 1, "user_id": uid, "token_hash": _h.sha256(tok.encode()).hexdigest(),
                  "label": (a.get("p_label") or "").strip()[:60] or None, "made_at": NOW().isoformat(), "seen_at": None})
        for r in sorted([r for r in D if r["user_id"] == uid], key=lambda r: (r["made_at"], r["id"]), reverse=True)[5:]: D.remove(r)
        S.setdefault("alarm_tokens", []).append(tok)
        return tok
    if fn == "alarm_live":  # like the SQL: the server secret only; patients whose phone checked in lately
        if a.get("p_secret") != A_SECRET(): return {"_err": "not allowed"}
        return sorted({r["user_id"] for r in S.setdefault("tbl", {}).get("alarm_devices", []) if r.get("seen_at")})
    if fn == "delete_my_account":  # like the SQL: owners refused; the sign-in stops working
        if not u or u["email"] in A.OWNER_EMAILS: return {"_err": "owner accounts cannot be deleted here"}
        S.setdefault("deleted", []).append(uid)
        for t in [t for t, x in USERS.items() if x["id"] == uid]: USERS.pop(t)
        return None
    if fn == "call_start":
        b = S["bookings"].get(a["p_booking"])
        if not b or b["user_id"] != uid: return {"error": "notfound"}
        if any(c["final"] for c in S["calls"].values() if c["booking_id"] == b["id"]): return {"error": "done"}
        cs = cstart(b["id"])
        if cs and NOW() - cs >= timedelta(seconds=CALL_SECS): return {"error": "done"}
        for c in sorted(S["calls"].values(), key=lambda c: -c["id"]):
            if c["booking_id"] == b["id"] and c["status"] in ("ringing", "active"): return {"id": c["id"], "status": c["status"]}
        i = S["nid"]; S["nid"] += 1
        S["calls"][i] = dict(id=i, booking_id=b["id"], patient_id=uid, patient_name=b["patient_name"], doctor="anil", status="ringing", final=False,
                             created=NOW(), answered_by=None, answered_at=None, ver=0, offer=None, answer=None, rec_mime=None, rec_chunks=0, rec_bytes=0, rec_secs=None)
        return {"id": i, "status": "ringing", "new": True}
    if fn == "push_save": return True
    if fn == "choose_cash":  # mirrors the SQL: own unpaid clinic visit, still in the future, time not taken -> confirmed, pay later
        b = S["bookings"].get(a["p_booking"])
        if not b or b["user_id"] != uid or b["kind"] != "appointment": return "no"
        if b["status"] == "confirmed" and b.get("pay_later"): return "ok"
        if b["status"] != "awaiting_payment": return "no"
        if datetime.fromisoformat(b["starts_at"]) <= NOW(): return "past"
        if _clash(b["doctor"], b["starts_at"], b["id"]): return "taken"
        b.update(status="confirmed", pay_later=True); return "ok"
    if fn in ("chat_unlocked", "chat_open"):
        ok = [b for b in S["bookings"].values() if b["user_id"] == a["p"] and b["status"] != "cancelled"
              and (b.get("paid_at") or (b["status"] == "confirmed" and not b.get("pay_later")))
              and (("siddharth" in b["doctor"].lower()) if a["d"] == "sid" else ("anil" in b["doctor"].lower()))]
        if fn == "chat_open":
            md = max([m["chat_days"] for m in S.get("members", []) if m["user_id"] == a["p"] and m["status"] == "active"
                      and datetime.fromisoformat(m["starts_at"]) <= NOW() < datetime.fromisoformat(m["ends_at"])] or [0])
            ok = [b for b in ok if datetime.fromisoformat(b["starts_at"]).date() >= NOW().date()
                  or (md and NOW() - datetime.fromisoformat(b["starts_at"]) <= timedelta(days=md))]
        return bool(ok)
    if fn == "call_invites":
        return [dict(id=g["call"], patient="Test Patient", doctor="anil") for g in S["guests"].values()
                if g.get("user") == uid and g["status"] == "invited" and S["calls"][g["call"]]["status"] == "active"]
    if fn == "member_start":
        st = S.setdefault("msettings", {"on": False, "price": 1999, "discount": 15, "chat_days": 30})
        if not uid: raise Exception("sign in")
        if not st["on"]: return {"_err": "Membership is not available."}
        M = S.setdefault("members", [])
        mid = len(M) + 1
        M.append({"id": mid, "user_id": uid, "amount": st["price"], "discount": st["discount"], "chat_days": st["chat_days"], "status": "awaiting_payment",
                  "starts_at": None, "ends_at": None, "pay_id": None, "paid_at": None, "created_at": NOW().isoformat()})
        return {"id": mid, "amount": st["price"]}
    if fn == "member_confirm":
        if a.get("p_secret") != A.PAY_SECRET: raise Exception("not allowed")
        m = next((m for m in S.get("members", []) if m["id"] == a["p_id"]), None)
        if not m: return "missing"
        if m["status"] == "active": return "ok" if m["pay_id"] == a["p_pay_id"] else "already_paid"
        if round(a["p_amount"]) != m["amount"]: return "bad_amount"
        st = max([NOW()] + [datetime.fromisoformat(x["ends_at"]) for x in S["members"] if x["user_id"] == m["user_id"] and x["status"] == "active" and datetime.fromisoformat(x["ends_at"]) > NOW()])
        m.update(status="active", pay_id=a["p_pay_id"], paid_at=NOW().isoformat(), starts_at=st.isoformat(), ends_at=(st + timedelta(days=365)).isoformat())
        return "ok"
    if fn == "pay_confirm_amount":
        if a.get("p_secret") != A.PAY_SECRET: raise Exception("not allowed")
        b = S["bookings"].get(a["p_booking"])
        if not b: return "missing"
        if b["status"] == "cancelled": return "cancelled"
        if b["status"] == "confirmed": return "ok" if b.get("pay_id") == a["p_pay_id"] else "already_paid"
        if round(a["p_amount"]) != b["amount"]: return "bad_amount"
        b.update(status="confirmed", pay_id=a["p_pay_id"], pay_order_id=a["p_order"], paid_at=NOW().isoformat())
        return "ok"
    if fn.startswith("lock_"):
        return lock_rpc(fn, a, u)
    # link guests (no account)
    if fn == "call_tjoin":
        gid = gid_by_token(a["p_token"])
        if not gid: return {"error": "gone"}
        g = S["guests"][gid]; g["status"] = "joined"; return {"ok": True, "call": g["call"], "patient": "Test Patient"}
    if fn == "call_tpoll":
        g = next((g for g in S["guests"].values() if g.get("token") == a["p_token"]), None)
        return view(S["calls"][g["call"]], None, g["id"]) if g else {"error": "notfound"}
    if fn == "call_tguest_offer": return guest_offer(gid_by_token(a["p_token"]), a["p_to"], a["p_sdp"])
    if fn == "call_tlink_offer": return link_offer(gid_by_token(a["p_token"]), a["p_to"], a["p_sdp"])
    if fn == "call_tlink_answer": return link_answer(gid_by_token(a["p_token"]), a["p_link"], a["p_sdp"], a["p_ver"])
    if fn == "call_tleave": return leave(gid_by_token(a["p_token"]))
    c = S["calls"].get(a.get("p_call"))
    if not c: return {"error": "notfound"}
    mygid = gid_by_user(c["id"], uid)
    if fn == "call_poll":
        if not (c["patient_id"] == uid or OWN(u) or mygid): return {"error": "notfound"}
        return view(c, uid, mygid if mygid and c["answered_by"] != uid else None)
    if fn == "call_answer":
        if not OWN(u): return {"error": "notallowed"}
        if c["status"] == "active" and c["answered_by"] == uid: return {"ok": True}
        if c["status"] == "active": return {"error": "taken"}
        if c["status"] != "ringing": return {"error": "gone"}
        c.update(status="active", answered_by=uid, answered_at=NOW()); return {"ok": True}
    if fn == "call_offer":
        if c["status"] == "active" and c["answered_by"] == uid:
            c.update(offer=a["p_sdp"], answer=None, ver=c["ver"] + 1); return c["ver"]
        return None
    if fn == "call_answer_sdp":
        if c["status"] == "active" and c["patient_id"] == uid and c["ver"] == a["p_ver"] and c["offer"]:
            c["answer"] = a["p_sdp"]; return True
        return False
    if fn == "call_reset":
        if c["status"] == "active" and c["patient_id"] == uid:
            c.update(offer=None, answer=None, ver=c["ver"] + 1); return True
        return False
    if fn == "call_end":
        if c["patient_id"] == uid:
            if c["status"] == "ringing": c["status"] = "cancelled"
        elif OWN(u):
            if c["status"] in ("ringing", "active"): c.update(final=c["status"] == "active", status="declined" if c["status"] == "ringing" else "ended")
        return {"ok": True}
    if fn == "call_rec":
        if c["answered_by"] == uid:
            c.update(rec_mime=a["p_mime"], rec_chunks=max(c["rec_chunks"], a["p_chunks"]), rec_bytes=max(c["rec_bytes"], a["p_bytes"]), rec_secs=max(c["rec_secs"] or 0, a["p_secs"]))
            return True
        return False
    if fn == "call_ring_due":
        if c["patient_id"] == uid and c["status"] == "ringing" and NOW() - c.get("rang_at", c["created"]) > timedelta(seconds=6):
            c["rang_at"] = NOW(); S.setdefault("rings", []).append(c["id"]); return True
        return False
    if fn == "call_rec_deleted":
        c.update(rec_chunks=0, rec_bytes=0, rec_secs=None); return True
    if fn == "call_doctors":
        if c["answered_by"] != uid: return []
        return [dict(user=x["id"], name="Dr. Siddharth Kapoor" if x["id"] == "33333333-3333-4333-8333-333333333333" else "Dr. Anil Kapoor", email=x["email"],
                     status=next((g["status"] for g in S["guests"].values() if g["call"] == c["id"] and g.get("user") == x["id"]), None))
                for x in USERS.values() if OWN(x) and x["id"] != uid]
    if fn == "call_invite":
        if not (c["status"] == "active" and c["answered_by"] == uid): return {"error": "notallowed"}
        gid = gid_by_user(c["id"], a["p_user"])
        if not gid:
            gid = S["gid"]; S["gid"] += 1; S["guests"][gid] = dict(id=gid, call=c["id"], user=a["p_user"], name="Dr. Siddharth Kapoor", ver_p=0, ver_d=0)
        S["guests"][gid].update(status="invited", offer_p=None, answer_p=None, offer_d=None, answer_d=None)
        return {"ok": True, "user": a["p_user"], "name": "Dr. Siddharth Kapoor"}
    if fn == "call_invite_link":
        if not (c["status"] == "active" and c["answered_by"] == uid): return {"error": "notallowed"}
        gid = S["gid"]; S["gid"] += 1; t = secrets.token_hex(18)
        S["guests"][gid] = dict(id=gid, call=c["id"], user=None, token=t, name="Invited doctor", status="invited", ver_p=0, ver_d=0,
                                offer_p=None, answer_p=None, offer_d=None, answer_d=None)
        return {"ok": True, "token": t}
    if fn == "call_join":
        if not mygid or S["guests"][mygid]["status"] not in ("invited", "joined"): return {"error": "gone"}
        S["guests"][mygid]["status"] = "joined"; return {"ok": True}
    if fn == "call_guest_offer": return guest_offer(mygid, a["p_to"], a["p_sdp"])
    if fn == "call_link_offer": return link_offer(mygid, a["p_to"], a["p_sdp"])
    if fn == "call_link_answer": return link_answer(mygid, a["p_link"], a["p_sdp"], a["p_ver"])
    if fn == "call_guest_answer":
        g = S["guests"].get(a["p_guest"]); x = "p" if c["patient_id"] == uid else "d" if c["answered_by"] == uid else None
        if g and x and g["status"] == "joined" and g["ver_" + x] == a["p_ver"] and g["offer_" + x]:
            g["answer_" + x] = a["p_sdp"]; return True
        return False
    if fn == "call_leave": return leave(mygid)
    if fn == "call_guest_decline":
        if mygid: S["guests"][mygid]["status"] = "declined"
        return True
    if fn == "dc_open_count":
        return sum(1 for c in S["checks"].values() if c["user_id"] == u["id"] and c["status"] == "waiting")
    raise Exception("rpc " + fn)


def _match(rows, params):
    for k, v in params.items():
        if k in ("select", "order", "limit", "on_conflict"): continue
        v = str(v)
        if v.startswith("eq."): rows = [r for r in rows if str(r.get(k)).lower() == v[3:].lower()]
        elif v.startswith("neq."): rows = [r for r in rows if str(r.get(k)) != v[4:]]
        elif v.startswith("in.("): vals = v[4:-1].split(","); rows = [r for r in rows if str(r.get(k)) in vals]
        elif v == "is.true": rows = [r for r in rows if r.get(k) is True]
        elif v.startswith("gte."): rows = [r for r in rows if str(r.get(k) or "") >= v[4:]]
    o = params.get("order", "")
    if o:
        f, _, d = o.partition(".")
        rows = sorted(rows, key=lambda r: str(r.get(f) or ""), reverse=d == "desc")
    return rows[:int(params.get("limit", 1000))]



# ---- mirrors visit_notes.details (rx_details_ok) and the trigger visit_notes_to_app (migration 20261228130000)
_RX_KEYS = {"age", "sex", "weight", "height", "bp", "pulse", "temp", "spo2", "sugar", "allergy"}
_RX_SLOTS = (("morning", "08:00"), ("afternoon", "14:00"), ("evening", "20:00"), ("night", "22:00"))
_RX_NONE = re.compile(r"^(none|nil|no|no known|none known|nkda|nka|not known|-|—|कोई नहीं|नहीं)[ .]*$")


def _rx_details_ok(d):
    return isinstance(d, dict) and all(k in _RX_KEYS and isinstance(v, str) and len(v) <= (160 if k == "allergy" else 30) for k, v in d.items())


def _rx_num(x, lo, hi):
    m = re.search(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", str(x or ""))
    v = float(m.group()) if m else None
    return v if v is not None and lo <= v <= hi else None


def _rx_to_app(n, old=None):
    b = S["bookings"].get(n["booking_id"]) or {}
    who = b.get("patient_name") if "(" in str(b.get("patient_name") or "") else None
    doc = V.DOC_NAMES.get(n["doctor"], "your doctor")
    start = A.parse_ts(n["created_at"]).astimezone(A.TZ).date()
    uid, now = n["user_id"], NOW().isoformat()
    if not who and (old is None or n.get("details") != old.get("details")):
        d = n.get("details") or {}
        tag = f"Prescription RX-{int(n['booking_id']):06d}"
        S["rxvitals"] = [v for v in S.get("rxvitals", []) if not (v["user_id"] == uid and v["source"].startswith(tag + " · "))]
        tag += " · " + doc
        add = lambda k, v, unit, v2=None: S["rxvitals"].append(dict(id=5000 + len(S["rxvitals"]), user_id=uid, kind=k, value=v, value2=v2, unit=unit,
                                                                   source=tag, measured_at=now, created_at=now))
        m = re.search(r"([0-9]{2,3})\s*/\s*([0-9]{2,3})", d.get("bp") or "")
        if m and 50 <= int(m[1]) <= 300 and 20 <= int(m[2]) <= 200: add("blood_pressure", int(m[1]), "mmHg", int(m[2]))
        v = _rx_num(d.get("pulse"), 20, 250)
        if v is not None: add("heart_rate", v, "bpm")
        v = _rx_num(d.get("temp"), 30, 115)
        if v is not None and v > 45: v = round((v - 32) * 5 / 9, 1)
        if v is not None and 30 <= v <= 45: add("temperature", v, "°C")
        for k, kind, lo, hi, unit in (("spo2", "spo2", 50, 100, "%"), ("sugar", "glucose", 20, 800, "mg/dL"), ("weight", "weight", 1, 300, "kg")):
            v = _rx_num(d.get(k), lo, hi)
            if v is not None: add(kind, v, unit)
        alg = (d.get("allergy") or "").strip()
        if alg and not _RX_NONE.match(alg.lower()):
            user = next((x for x in USERS.values() if x["id"] == uid), None)
            if "prof" not in S and user: fake_table("profiles", "GET", {}, None, user)
            P = S.setdefault("prof", {}).setdefault(uid, {"user_id": uid})
            had = (P.get("allergies") or "").strip()
            if not had: P["allergies"] = alg[:500]
            elif alg.lower() not in had.lower(): P["allergies"] = (had + "; " + alg)[:500]
    if old is not None and n.get("medicines") == old.get("medicines"): return
    meds, names = S.setdefault("meds", []), []
    for m in n.get("medicines") or []:
        nm = str(m.get("name") or "").strip()[:80]
        if not nm: continue
        names.append(nm.lower()); w = m.get("when") or []
        times = [t for k, t in _RX_SLOTS if k in w]
        days = int(m["days"]) if re.fullmatch(r"[0-9]{1,3}", str(m.get("days") or "")) else None
        ends = (start + timedelta(days=days - 1)).isoformat() if days else None
        extra = ", ".join(x for x in ((f"For {who}" if who else ""), f"Prescribed by {doc} on {start.day} {start:%b %Y}",
                                      {"after": "after food", "before": "before food", "empty": "empty stomach"}.get(m.get("food"), ""),
                                      (f"for {days} day" + ("" if days == 1 else "s")) if days else "", "only when needed" if "sos" in w else "",
                                      str(m.get("note") or "").strip()[:120]) if x)
        same = sorted([x for x in meds if x["user_id"] == uid and x["name"].strip().lower() == nm.lower() and (x.get("rx_booking") == n["booking_id"] or x.get("active"))],
                      key=lambda x: (x.get("rx_booking") == n["booking_id"], x["id"]), reverse=True)
        row = dict(name=nm, dose=(str(m.get("dose") or "").strip()[:60] or None), times=times, notes=extra[:300], rx_booking=n["booking_id"], until=ends)
        if not same:
            meds.append(dict(row, id=len(meds) + 1, user_id=uid, active=True, created_at=now))
        elif same[0].get("rx_booking") is not None:
            same[0].update(row)
            if not ends or ends >= A.now().date().isoformat(): same[0]["active"] = True
    for x in meds:
        if x["user_id"] == uid and x.get("rx_booking") == n["booking_id"] and x.get("active") and x["name"].strip().lower() not in names: x["active"] = False


def _rx_report(n):
    """Mirrors rx_report_sync: the clinic's prescription in the patient's My reports, one row per prescription."""
    b = S["bookings"].get(n["booking_id"]) or {}
    doc = V.DOC_NAMES.get(n["doctor"], "Kapoor Clinic")
    about = " ".join(str(n.get("diagnosis") or n.get("complaint") or f"Visit with {doc}").split())[:100]
    meds = ", ".join(str(m.get("name")).strip() for m in n.get("medicines") or [] if str(m.get("name") or "").strip())
    notes = "\n".join(x for x in (f"Prescription RX-{int(n['booking_id']):06d} from {doc}, Kapoor Clinic, sent through AK Healthcare.",
                                    n.get("complaint") and "Problem: " + n["complaint"], n.get("diagnosis") and "Diagnosis: " + n["diagnosis"],
                                    meds and "Medicines: " + meds, n.get("tests") and "Tests: " + n["tests"], n.get("advice") and "Advice: " + n["advice"]) if x)
    row = dict(title=("Prescription: " + about)[:120], kind="prescription", kind_other=None, notes=notes[:3000], doctor=doc,
               report_date=A.parse_ts(b["starts_at"]).astimezone(A.TZ).date().isoformat() if b.get("starts_at") else None,
               patient_name=b.get("patient_name"))
    have = next((r for r in S["reports"] if r.get("rx_booking") == n["booking_id"] and r["user_id"] == n["user_id"]), None)
    if have: have.update(row)
    else: S["reports"].append(dict(row, id=max([r["id"] for r in S["reports"]] + [0]) + 1, user_id=n["user_id"], shared=False,
                                   rx_booking=n["booking_id"], file_path=None, file_type=None, doctor_notes=None, created_at=NOW().isoformat()))

def fake_table(T, method, params, body, u):
    """The new tables, with the same rules as the SQL policies and triggers."""
    D = S.setdefault("tbl", {})
    rows = D.setdefault(T, [])
    uid = u["id"]; own = OWN(u); docme = CH.EMAIL_DOC.get(u["email"])
    now = NOW().isoformat()
    if T == "medicines":  # PATCH
        ms = [m for m in _match(S.get("meds", []), params) if m["user_id"] == uid]
        for m in ms: m.update(body)
        return R([])
    if T == "profiles":
        P = S.setdefault("prof", {"11111111-1111-4111-8111-111111111111": {"user_id": "11111111-1111-4111-8111-111111111111", "blood_group": "B+", "allergies": "Penicillin", "emergency_name": "Asha", "emergency_phone": "9876543210", "birth_date": "1980-05-01", "phone": "9999999999",
                                                  "country": "IN", "region": "Uttar Pradesh", "city": "Palia Kalan", "address": "Test street 1, Palia Kalan 262902"},
                                 "66666666-6666-4666-8666-666666666666": {"user_id": "66666666-6666-4666-8666-666666666666", "country": "IN", "region": "Uttar Pradesh", "city": "Lakhimpur", "address": "Test road 2, Lakhimpur"},
                                 "44444444-4444-4444-8444-444444444444": {"user_id": "44444444-4444-4444-8444-444444444444", "country": "IN", "region": "Uttar Pradesh", "city": "Palia Kalan", "address": "Clinic road, Palia Kalan"}})
        if method == "GET": return R(_match([p for p in P.values() if p["user_id"] == uid], params))
        if method == "POST": P[uid] = {**(P.get(uid) or {}), **body, "user_id": uid}; return R([])
    if T == "medicine_logs":
        if method == "GET": return R(_match([r for r in rows if r["user_id"] == uid], params))
        if method == "POST":
            body = dict(body, id=len(rows) + 1, user_id=uid); body.setdefault("taken_at", datetime.now(timezone.utc).isoformat()); rows.append(body)
            for m in S.get("meds", []):
                if m["id"] == body["medicine_id"] and m["user_id"] == uid and m.get("stock") is not None: m["stock"] = max(m["stock"] - 1, 0)
            return R([], 201)
        if method == "DELETE":
            for r in _match([r for r in rows if r["user_id"] == uid], params):
                rows.remove(r)
                for m in S.get("meds", []):
                    if m["id"] == r["medicine_id"] and m["user_id"] == uid and m.get("stock") is not None: m["stock"] = min(m["stock"] + 1, 10000)
            return R([])
    deny = R({"message": "new row violates row-level security policy"}, 403)
    if T == "alarm_devices":  # mirrors the SQL: own rows only; the hash and owner columns are not granted; no insert/update
        sel = (params.get("select") or "*").split(",")
        if method == "GET":
            if "*" in sel or set(sel) - {"id", "label", "made_at", "seen_at"}: return R({"message": "permission denied for table alarm_devices"}, 403)
            return R([{k: r.get(k) for k in sel} for r in _match([r for r in rows if r["user_id"] == uid], params)])
        if method == "DELETE":
            for r in _match([r for r in rows if r["user_id"] == uid], params): rows.remove(r)
            return R([])
        return R({"message": "permission denied for table alarm_devices"}, 403)
    if T == "med_buddies":
        me = u["email"].lower()
        mine = [r for r in rows if r["user_id"] == uid or r["buddy_email"] == me]
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            if set(body) - {"buddy_email", "my_name"} or body["buddy_email"] == me: return deny
            if any(r["user_id"] == uid and r["buddy_email"] == body["buddy_email"] for r in rows): return R({"message": "duplicate key value violates unique constraint"}, 409)
            if sum(1 for r in rows if r["user_id"] == uid) >= 3: return R({"message": "You can keep up to 3 of these."}, 400)
            rows.append(dict(body, user_id=uid, created_at=now)); return R([], 201)
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
    if T == "visit_arrivals":
        staffish = own or u["email"] == "reception@example.com"
        if method == "GET": return R(_match([r for r in rows if r["user_id"] == uid or staffish], params))
        if method == "POST":
            b = S["bookings"].get(body.get("booking_id"))
            if set(body) - {"booking_id"} or not b or b["user_id"] != uid or b["kind"] != "appointment" or b["status"] != "confirmed": return deny
            st = datetime.fromisoformat(b["starts_at"])
            if not (st - timedelta(hours=3) <= NOW() <= st + timedelta(hours=2)): return deny
            if any(r["booking_id"] == b["id"] for r in rows): return R({"message": "duplicate key"}, 409)
            rows.append(dict(booking_id=b["id"], user_id=uid, arrived_at=now)); return R([], 201)
    if T == "visit_confirms":  # "Will you come?": like the SQL policies (own confirmed clinic visit in the next 48 hours)
        staffish = own or u["email"] == "reception@example.com"
        def ok_b(bid_):
            b = S["bookings"].get(int(bid_ or 0))
            if not b or b["user_id"] != uid or b["kind"] != "appointment" or b["status"] != "confirmed": return False
            st = datetime.fromisoformat(b["starts_at"])
            return st - timedelta(hours=48) <= NOW() <= st
        if method == "GET": return R(_match([r for r in rows if r["user_id"] == uid or staffish], params))
        if method == "POST":
            if set(body) - {"booking_id", "coming"} or not ok_b(body.get("booking_id")): return deny
            if any(r["booking_id"] == body["booking_id"] for r in rows): return R({"message": "duplicate key"}, 409)
            rows.append(dict(booking_id=body["booking_id"], user_id=uid, coming=bool(body["coming"]), answered_at=now)); return R([], 201)
        if method == "PATCH":
            if set(body) - {"coming"}: return deny
            hit = [r for r in _match(rows, params) if r["user_id"] == uid]
            if any(not ok_b(r["booking_id"]) for r in hit): return deny
            for r in hit: r.update(coming=bool(body["coming"]), answered_at=now)
            return R([])
    if T in ("water_logs", "cycle_logs", "vaccinations"):
        mine = [r for r in rows if r["user_id"] == uid]
        cols = {"water_logs": {"day", "glasses"}, "cycle_logs": {"start_date", "end_date"}, "vaccinations": {"person", "vaccine", "dose", "given_on", "note"}}[T]
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            if set(body) - cols: return deny
            if T == "water_logs" and any(r["day"] == body["day"] for r in mine): return R({"message": "duplicate key"}, 409)
            if T == "cycle_logs" and any(r["start_date"] == body["start_date"] for r in mine): return R({"message": "duplicate key"}, 409)
            if T != "water_logs" and len(mine) >= 300: return R({"message": "You can keep up to 300 of these."}, 400)
            S["nid"] += 1
            rows.append(dict(body, user_id=uid, id=S["nid"] + 1000, created_at=now)); return R([], 201)
        if method == "PATCH":
            if set(body) - {"water_logs": {"glasses", "day"}, "cycle_logs": {"end_date"}, "vaccinations": {"person"}}[T]: return deny  # vaccinations: 20261228180000
            for r in _match(mine, params): r.update(body)
            return R([])
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
    if T in ("sleep_logs", "activity_logs"):  # mirrors the SQL: own rows, one per day, column grants, checks
        mine = [r for r in rows if r["user_id"] == uid]
        ins = {"sleep_logs": {"day", "hours", "quality"}, "activity_logs": {"day", "minutes", "steps"}}[T]
        def ok(b):
            if T == "sleep_logs":
                return 0 <= float(b.get("hours", 0)) <= 16 and b.get("quality") in (None, 1, 2, 3)
            return 0 <= int(b.get("minutes", 0)) <= 720 and (b.get("steps") is None or 0 <= int(b["steps"]) <= 100000)
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            if set(body) - ins or not ok(body): return deny
            if any(r["day"] == body["day"] for r in mine): return R({"message": "duplicate key"}, 409)
            rows.append(dict(body, user_id=uid, updated_at=now)); return R([], 201)
        if method == "PATCH":
            if set(body) - (ins - {"day"}) or not ok(body): return deny
            for r in _match(mine, params): r.update(body)
            return R([])
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
    if T == "health_checks":  # mirrors 20261228090000: own rows, insert-column grants, checks, no update, at most 300
        mine = [r for r in rows if r["user_id"] == uid]
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            if set(body) - {"for_who", "age", "sex", "symptom", "how_long", "how_bad", "other_symptoms", "conditions", "urgency", "result"}: return deny
            if not (1 <= len(body.get("for_who") or "") <= 120 and 1 <= len(body.get("symptom") or "") <= 300 and 1 <= len(body.get("result") or "") <= 12000) \
                    or (body.get("age") is not None and not 0 <= int(body["age"]) <= 120) or len(body.get("urgency") or "") > 40: return R({"message": "health_checks check"}, 400)
            if len(mine) >= 300: return R({"message": "You can keep up to 300 of these."}, 400)
            S["nid"] += 1
            row = dict(body, id=S["nid"] + 5000, user_id=uid, created_at=now); rows.append(row); return R([row], 201)
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
        return R({"message": "permission denied for table health_checks"}, 403)
    if T == "notifications":  # mirrors 20261230090000: own rows; read, mark as read (read_at only), remove; only notif_add inserts
        mine = [r for r in rows if r["user_id"] == uid]
        def pick(ps):
            out = mine
            for k, v in ps.items():
                v = str(v)
                if k in ("select", "order", "limit"): continue
                if v == "is.null": out = [r for r in out if r.get(k) is None]
                elif v.startswith("eq."): out = [r for r in out if str(r.get(k)) == v[3:]]
                elif v.startswith("gt."): out = [r for r in out if int(r.get(k) or 0) > int(v[3:])]
            return sorted(out, key=lambda r: (r["created_at"], r["id"]), reverse=True)[:int(ps.get("limit", 1000))]
        if method == "GET": return R(pick(params))
        if method == "PATCH":
            if set(body or {}) - {"read_at"}: return R({"message": "permission denied for table notifications"}, 403)
            hit = pick(params)
            for r in hit: r.update(body)
            return R([{"url": r["url"]} for r in hit])
        if method == "DELETE":
            for r in pick(params): rows.remove(r)
            return R([])
        return R({"message": "permission denied for table notifications"}, 403)
    if T == "pulse_logs":  # the daily check-in (own rows, one a day); seeded for past days by /fake/pulse
        mine = [r for r in rows if r["user_id"] == uid]
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            if set(body) - {"day", "answers", "score"}: return deny
            if any(r["day"] == body["day"] for r in mine): return R({"message": "duplicate key"}, 409)
            S["nid"] += 1; row = dict(body, id=S["nid"] + 5000, user_id=uid, created_at=now); rows.append(row); return R([row], 201)
        if method == "PATCH":
            if set(body) - {"answers", "score"}: return deny
            for r in _match(mine, params): r.update(body)
            return R([])
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
    if T in ("insurance_policies", "mind_checks", "food_logs"):
        mine = [r for r in rows if r["user_id"] == uid]
        if method == "GET": return R(_match(mine, params))
        if method == "POST":
            cols = {"insurance_policies": {"kind", "kind_other", "insurer", "policy_no", "member_id", "tpa", "helpline", "covers", "sum_insured", "valid_until"},
                    "mind_checks": {"kind", "score"}, "food_logs": {"day", "meal", "what"}}[T]
            if set(body) - cols: return deny
            lim = {"insurance_policies": 10, "mind_checks": 500, "food_logs": 5000}[T]
            if len(mine) >= lim: return R({"message": f"You can keep up to {lim} of these."}, 400)
            if T == "mind_checks" and not (0 <= body["score"] <= (27 if body["kind"] == "phq9" else 21)): return R({"message": "check"}, 400)
            rows.append(dict(body, id=len(rows) + 1, user_id=uid, created_at=now)); return R([], 201)
        if method == "DELETE":
            for r in _match(mine, params): rows.remove(r)
            return R([])
    if method == "GET" and T != "feedback":
        if T == "family_members": vis = [r for r in rows if r["user_id"] == uid]
        else: vis = [r for r in rows if r["user_id"] == uid or own]
        return R(_match(vis, params))
    if T == "visit_notes":
        if method == "POST":
            # mirrors visit_notes_stamp + policies (20261227120000): a doctor writes as themselves; an owner who is not a
            # doctor writes in the booked doctor's name; the database stamps who typed it (written_by, writer)
            if not own or set(body) - {"booking_id", "complaint", "diagnosis", "medicines", "tests", "advice", "follow_up", "care", "details"}: return deny
            if not _rx_details_ok(body.get("details", {})): return R({"message": "visit_notes_details_check"}, 400)
            if not set(body.get("care") or []) <= {"extraction", "rct", "filling", "scaling", "denture", "wound"} or len(body.get("care") or []) > 4: return R({"message": "visit_notes_care_check"}, 400)
            b = S["bookings"].get(body["booking_id"])
            if not b: return R({"message": "Booking not found"}, 400)
            bd = (b.get("doctor") or "").lower()
            doc = docme or ("sid" if "siddharth" in bd else "anil" if "anil" in bd else None)
            if not doc: return R({"message": "Only the clinic doctors can write visit notes"}, 400)
            if any(r["booking_id"] == b["id"] for r in rows): return R({"message": "duplicate key"}, 409)
            rows.append(dict({"details": {}}, **body, user_id=b["user_id"], doctor=doc, created_at=now, updated_at=now, follow_up_sent=False,
                             written_by=uid, writer=V.DOC_NAMES.get(docme) or u["name"]))
            _rx_to_app(rows[-1]); _rx_report(rows[-1]); return R([], 201)
        if method == "PATCH":
            for r in _match(rows, params):
                if not (r["doctor"] == docme or (own and not docme)) or set(body) - {"complaint", "diagnosis", "medicines", "tests", "advice", "follow_up", "care", "details"}: continue
                if not _rx_details_ok(body.get("details", {})): return R({"message": "visit_notes_details_check"}, 400)
                before = json.loads(json.dumps(r))
                r.update(body); r["updated_at"] = now; r["written_by"] = uid; r["writer"] = V.DOC_NAMES.get(docme) or u["name"]
                _rx_to_app(r, before); _rx_report(r)
            return R([])
    if T == "visit_intake":
        if method == "POST":
            b = S["bookings"].get(body.get("booking_id"))
            if not b or b["user_id"] != uid or b["status"] == "cancelled": return deny
            if any(r["booking_id"] == b["id"] for r in rows): return R({"message": "duplicate key"}, 409)
            rows.append(dict(body, user_id=uid, updated_at=now)); return R([], 201)
        if method == "PATCH":
            for r in _match([r for r in rows if r["user_id"] == uid], params): r.update(body); r["updated_at"] = now
            return R([])
    if T == "visit_ratings":
        if method == "POST":
            b = S["bookings"].get(body.get("booking_id"))
            ok = b and b["user_id"] == uid and b["status"] != "cancelled" and (b.get("paid_at") or (b["status"] == "confirmed" and not b.get("pay_later"))) and b["starts_at"] <= now
            if not ok: return deny
            if any(r["booking_id"] == b["id"] for r in rows): return R({"message": "duplicate key"}, 409)
            if set(body) - {"booking_id", "stars", "comment", "public_ok", "public_name"}: return deny  # column grants: never "shown"
            if body.get("public_name") is not None and not (1 <= len(body["public_name"].strip()) <= 60): return R({"message": "check"}, 400)
            rows.append(dict(body, user_id=uid, created_at=now, public_ok=bool(body.get("public_ok")), shown=False)); return R([], 201)
        if method == "PATCH":  # owners only, only "shown", and only a comment the patient agreed to share
            if not own or set(body) - {"shown"}: return R([]) if not own else deny
            for r in _match(rows, params):
                if body["shown"] and not (r.get("public_ok") and r.get("comment")): return R({"message": "visit_ratings_shown_needs_ok"}, 400)
                r.update(body)
            return R([])
    if T == "feedback":  # policies: insert own; read own or a feedback reader (Chandni, Dr. Anant); readers update
        fb_own = u["email"].lower() in A.FEEDBACK_READERS
        if method == "GET":
            vis = rows if fb_own else [r for r in rows if r["user_id"] == uid]
            return R(sorted(_match(vis, params), key=lambda r: r["created_at"], reverse=True))
        if method == "POST":
            rows.append(dict(body, id=len(rows) + 1, user_id=uid, status="new", created_at=now)); return R([], 201)
        if method == "PATCH":
            if not fb_own: return R([])
            for r in _match(rows, params): r.update(body)
            return R([])
    if T == "family_members":
        if method == "POST":
            if set(body) - {"name", "relation", "birth_date", "sex", "relation_other", "sex_other"}: return deny
            if any(k in body and body[k] is not None and not (1 <= len(body[k]) <= n) for k, n in (("relation_other", 60), ("sex_other", 30))):
                return R({"message": "check constraint"}, 400)
            if sum(1 for r in rows if r["user_id"] == uid) >= 10: return R({"message": "You can add up to 10 family members"}, 400)
            rows.append(dict(body, id=len(rows) + 100, user_id=uid, created_at=now)); return R([], 201)
        if method == "PATCH":  # update grant (name, relation, birth_date, sex, relation_other, sex_other), own rows only
            if set(body) - {"name", "relation", "birth_date", "sex", "relation_other", "sex_other"}: return deny
            if any(k in body and body[k] is not None and not (1 <= len(body[k]) <= n) for k, n in (("relation_other", 60), ("sex_other", 30), ("name", 80))):
                return R({"message": "check constraint"}, 400)
            for r in _match([r for r in rows if r["user_id"] == uid], params): r.update(body)
            return R([])
        if method == "DELETE":
            for r in _match([r for r in rows if r["user_id"] == uid], params): rows.remove(r)
            return R([])
    return R({"message": "permission denied"}, 403)


def fake_http(method, path, token=None, **kw):
    u = dict(USERS[token], tok=token) if token in USERS else None
    body = kw.get("data")
    if path.startswith("/rest/v1/") and method != "GET":  # every write is kept for /fake/writes (tests read it)
        try: _b = json.loads(body) if body else None
        except (TypeError, ValueError): _b = None
        S.setdefault("writes", []).append({"table": path.split("/rest/v1/")[1].split("?")[0], "method": method, "body": _b,
                                           "who": u["email"] if u else None})
    if path == "/auth/v1/signup":
        d = json.loads(body)
        S.setdefault("signups", []).append(d)
        if d["email"] == "taken@example.com":
            return R({"msg": "User already registered"}, 422)
        if d["email"] == "abroad@example.com":  # a project with "Confirm email" off: a session comes back at once (it is on in the real project since 10 Dec 2026)
            return R({"access_token": "tok-n1", "refresh_token": "rt-n1", "user": {"id": USERS["tok-n1"]["id"]}})
        return R({"id": "new"})
    if path == "/auth/v1/user" and method == "PUT" and "data" in json.loads(body or "{}"):  # ak_signin.keep_place: the place leaves the sign-up record
        S.setdefault("metaclears", []).append({"tok": token, "data": json.loads(body)["data"]}); return R({"id": "u-meta"})
    if path in ("/auth/v1/resend", "/auth/v1/recover"):  # ak_signin: send the confirmation / reset link again
        d = json.loads(body or "{}"); S.setdefault("resends" if path.endswith("resend") else "recovers", []).append(d)
        if d.get("email") == "slow@example.com": return R({"code": 429, "msg": "For security purposes, you can only request this after 52 seconds."}, 429)
        return R({})
    if path == "/auth/v1/logout":  # sign-out, and ak_account ending its background password check
        S.setdefault("logouts", []).append({"tok": token, "scope": (kw.get("params") or {}).get("scope")}); return R({}, 204)
    if path == "/auth/v1/user" and method == "PUT":  # /reset: choose a new password with the emailed link's token
        pw = json.loads(body or "{}").get("password", "")
        S.setdefault("resets", []).append(pw)
        S.setdefault("pwputs", []).append({"tok": token, "pw": pw})
        if token == "rt-old": return R({"msg": "Invalid JWT"}, 401)
        if pw == "same12": return R({"code": 422, "error_code": "same_password", "msg": "New password should be different from the old password."}, 422)
        return R({"id": "u-reset"})
    if path == "/auth/v1/token" and "password" in (body or ""):
        d = json.loads(body or "{}")
        if d.get("email") == "unconfirmed@example.com":
            return R({"error": "invalid_grant", "error_description": "Email not confirmed"}, 400)
        S.setdefault("pwchecks", []).append(d.get("email"))
        if d.get("email") == "patient@example.com" and d.get("password") == "oldpass1":  # ak_account: the current password is checked
            return R({"access_token": "tok-chk", "refresh_token": "rt-chk", "user": {"id": USERS["tok-p1"]["id"], "email": d["email"]}})
        if d.get("email") == "newbie@example.com" and d.get("password") == "secret1":  # ak_signin: first sign-in after confirming the email
            meta = S.get("n1meta") or ({"full_name": "New Patient", "place": {"country": "IN", "region": "Uttar Pradesh", "city": "Gola", "address": "Ward 5, Gola Gokarannath"}})
            return R({"access_token": "tok-n1", "refresh_token": "rt-n1", "user": {"id": USERS["tok-n1"]["id"], "email": d["email"], "user_metadata": meta}})
        return R({"error": "invalid_grant", "error_description": "Invalid login credentials"}, 400)
    if path.startswith("/rest/v1/rpc/"):
        out = rpc(path.rsplit("/", 1)[1], json.loads(body or "{}"), u)
        if isinstance(out, dict) and "_err" in out: return R({"message": out["_err"]}, 400)
        return R(out)
    if path.startswith("/rest/v1/owner_locks"):
        if method != "GET" or not u: return R({"message": "permission denied"}, 403)
        return R(_match([dict(r) for r in S.setdefault("locks", []) if r["user_id"] == u["id"]], kw.get("params") or {}))
    if path.startswith("/rest/v1/app_settings") and str((kw.get("params") or {}).get("key", "")) == "eq.clinic":
        cs = S.setdefault("csettings", {"xray": None, "ultrasound": None, "whatsapp": None})  # mirrors app_settings_check 'clinic'
        if method == "GET": return R([{"value": dict(cs)}])
        if method == "PATCH":
            if not OWN(u): return R([])
            v = json.loads(body)["value"]
            bad = any(v.get(k) is not None and not (isinstance(v[k], int) and 50 <= v[k] <= 50000) for k in ("xray", "ultrasound"))
            if bad or (v.get("whatsapp") is not None and not (str(v["whatsapp"]).isdigit() and 10 <= len(str(v["whatsapp"])) <= 15)):
                return R({"message": "Please check the clinic settings: prices 50 to 50000, WhatsApp number 10 to 15 digits."}, 400)
            cs.update({k: v.get(k) for k in ("xray", "ultrasound", "whatsapp")}); return R([{"key": "clinic", "value": dict(cs)}])
    if path.startswith("/rest/v1/scan_bookings"):
        return fake_scans(method, kw.get("params") or {}, json.loads(body) if body else None, u)
    if path.startswith("/rest/v1/app_settings"):
        st = S.setdefault("msettings", {"on": False, "price": 1999, "discount": 15, "chat_days": 30})
        if method == "GET": return R([{"value": dict(st)}])
        if method == "PATCH":
            if not OWN(u): return R([])
            v = json.loads(body)["value"]
            if not (99 <= v["price"] <= 99999 and 0 <= v["discount"] <= 50 and 7 <= v["chat_days"] <= 365): return R({"message": "Please check the membership settings."}, 400)
            st.update(v); return R([{"key": "membership", "value": dict(st)}])
    if path.startswith("/rest/v1/memberships") and method == "GET":
        rows = [m for m in S.setdefault("members", []) if m["user_id"] == u["id"] or OWN(u)]
        return R(_match(rows, kw.get("params") or {}))
    if path.startswith("/storage/v1/object/chat-audio/") and method == "POST":
        S["audio"][path.split("chat-audio/", 1)[1]] = body; return R({"Key": path})
    if path == "/storage/v1/object/sign/chat-audio":
        return R([{"path": p, "signedURL": f"/object/sign/chat-audio/{p}?token=t"} for p in json.loads(body)["paths"]])
    if path.startswith("/rest/v1/doctor_chat") and method == "POST":
        row = json.loads(body); uid = u["id"]
        doc_of_me = CH.EMAIL_DOC.get(u["email"])
        if row["sender"] == "patient":
            allowed = row["patient_id"] == uid and rpc("chat_open", {"p": uid, "d": row["doctor"]}, u)
        else:
            allowed = doc_of_me == row["doctor"] and rpc("chat_unlocked", {"p": row["patient_id"], "d": row["doctor"]}, u)
        if not allowed: return R({"message": "new row violates row-level security policy"}, 403)
        row.update(id=len(S["chat"]) + 1, sender_id=uid, created_at=NOW().isoformat()); S["chat"].append(row); return R([row], 201)
    if path.startswith("/rest/v1/ai_agreements"):  # mirrors the SQL: only the version is sent, the DB stamps who and when
        AG = S.setdefault("agree", {("11111111-1111-4111-8111-111111111111", 1): NOW().isoformat()})
        if method == "POST":
            row = json.loads(body)
            if set(row) - {"version"}: return R({"message": "permission denied for table ai_agreements"}, 403)
            if (u["id"], row["version"]) in AG: return R({"message": "duplicate key"}, 409)
            AG[(u["id"], row["version"])] = NOW().isoformat(); return R([], 201)
        want = (kw.get("params") or {}).get("version", "")
        return R([{"version": v, "agreed_at": t} for (uid, v), t in AG.items() if uid == u["id"] and (not want or want == f"eq.{v}")])
    DOCME = CH.EMAIL_DOC.get(u["email"]) if u else None
    if path.startswith("/rest/v1/doctor_checks") and method == "POST":
        row = json.loads(body)
        bad = set(row) - {"patient_name", "doctor", "kind", "question", "ai_answer", "photos"}
        waiting = sum(1 for c in S["checks"].values() if c["user_id"] == u["id"] and c["status"] == "waiting")
        if bad: return R({"message": "permission denied for table doctor_checks"}, 403)
        if waiting >= 3 or any(not p.startswith(u["id"] + "/") for p in row.get("photos", [])):
            return R({"message": "new row violates row-level security policy"}, 403)
        cid = len(S["checks"]) + 1
        row.update(id=cid, user_id=u["id"], status="waiting", verdict=None, reply=None, answered_by=None, answered_at=None,
                   created_at=NOW().isoformat(), photos=row.get("photos", []), kind=row.get("kind", "answer"))
        S["checks"][cid] = row; return R([row], 201)
    if path.startswith("/rest/v1/doctor_checks") and method == "PATCH":
        params = kw.get("params") or {}; patch = json.loads(body)
        c = S["checks"].get(int(params["id"][3:]))
        if not c or DOCME != c["doctor"] or set(patch) - {"status", "verdict", "reply"}: return R([])
        c.update(patch); c["answered_at"] = NOW().isoformat(); c["answered_by"] = u["email"]; return R([c])
    if path.startswith("/storage/v1/object/dental-photos/") and method == "POST":
        key = path.split("dental-photos/", 1)[1]
        if not key.startswith(u["id"] + "/"): return R({"error": "denied"}, 403)
        S["dental"][key] = body; return R({"Key": path})
    if path.startswith("/storage/v1/object/authenticated/dental-photos/"):
        key = path.split("dental-photos/", 1)[1]
        ok = key.startswith(u["id"] + "/") or any(key in c["photos"] and (c["doctor"] == DOCME or OWN(u)) for c in S["checks"].values())
        if not ok or key not in S["dental"]: return R({"error": "not found"}, 404)
        r = R({}); r.content = S["dental"][key]; r.headers = {"content-type": "image/jpeg"}; return r
    if path.startswith("/rest/v1/bookings") and method == "POST":
        import re as _re
        row = json.loads(body)
        # mirrors bookings_insert_guard + bookings_amount_check: the member discount is taken off by the database
        n_ = NOW()
        disc = max([m["discount"] for m in S.get("members", []) if m["user_id"] == u["id"] and m["status"] == "active"
                    and datetime.fromisoformat(m["starts_at"]) <= n_ < datetime.fromisoformat(m["ends_at"])] or [0])
        # mirrors the new-fee check in bookings_insert_guard (owner 2026-12-13): only today's fees on a new booking
        fee_ok = ((row["kind"] == "video" and row["doctor"] == "Dr. Anil Kapoor" and row["amount"] in (1500, 2500))
                  or (row["kind"] == "video" and row["doctor"] == "Dr. Siddharth Kapoor" and row["amount"] in (500, 2500))
                  or (row["kind"] == "appointment" and row["doctor"] == "Dr. Anil Kapoor" and row["amount"] == 1000)
                  or (row["kind"] == "appointment" and row["doctor"] == "Dr. Siddharth Kapoor" and row["amount"] == 250))
        if not fee_ok: return R({"message": "That fee is not right for this booking"}, 400)
        row["member_discount"] = disc
        if disc: row["amount"] = int(row["amount"] * (100 - disc) / 100 + 0.5)
        dd = lambda base: int(base * (100 - disc) / 100 + 0.5)
        ok_amt = ((row["kind"] == "video" and row["doctor"] == "Dr. Anil Kapoor" and row["amount"] in (dd(1500), dd(2500), dd(1200)))
                  or (row["kind"] == "video" and row["doctor"] == "Dr. Siddharth Kapoor" and row["amount"] in (dd(500), dd(2500)))
                  or (row["kind"] == "appointment" and row["doctor"] == "Dr. Anil Kapoor" and row["amount"] == dd(1000))
                  or (row["kind"] == "appointment" and row["doctor"] == "Dr. Siddharth Kapoor" and row["amount"] in (dd(250), dd(900))))
        ph = row.get("contact_phone")
        ok_ph = ph is None or _re.fullmatch(r"[0-9]{10}", ph) or _re.fullmatch(r"\+[1-9][0-9]{7,14}", ph)
        if not ok_amt or not ok_ph: return R({"message": "new row violates check constraint"}, 400)
        if row["kind"] == "video" and not OWN(u):  # mirrors bookings_day_hours: 9 AM to 7:59 PM India time
            hh = datetime.fromisoformat(row["starts_at"]).astimezone(timezone(timedelta(hours=5, minutes=30))).hour
            if hh < 9 or hh >= 20: return R({"message": "Video calls are from 9 AM to 8 PM India time"}, 400)
        if not (OWN(u) or u["email"] == "reception@example.com") and _far(row["starts_at"]):
            return R({"message": _far(row["starts_at"])}, 400)  # mirrors bookings_no_clash
        if not (OWN(u) or u["email"] == "reception@example.com") and _clash(row["doctor"], row["starts_at"]):
            return R({"message": CLASH}, 400)  # mirrors bookings_no_clash
        S.setdefault("booked_rows", []).append(dict(row))
        bid = max(S["bookings"]) + 1
        row.update(id=bid, user_id=u["id"], status="awaiting_payment", utr=None, pay_id=None, paid_at=None, pay_later=False, created_at=NOW().isoformat())
        S["bookings"][bid] = row; return R([row], 201)
    if path.startswith("/rest/v1/bookings") and method == "PATCH":  # move, cancel, confirm (staff) with the clash rule
        bid_ = int((kw.get("params") or {}).get("id", "eq.0")[3:]); b = S["bookings"].get(bid_); patch = json.loads(body)
        staff = OWN(u) or u["email"] == "reception@example.com"
        if not b or not (staff or b["user_id"] == u["id"]): return R([])
        prm = kw.get("params") or {}  # extra filters (Payment received: pay_later=is.true, paid_at=is.null)
        if prm.get("pay_later") == "is.true" and not b.get("pay_later"): return R([])
        if prm.get("paid_at") == "is.null" and b.get("paid_at"): return R([])
        if not staff:  # mirrors bookings_guard for patients
            if set(patch) & {"pay_later", "paid_at", "pay_id", "amount", "kind", "doctor", "user_id", "member_discount"}:
                return R({"message": "That change is not allowed"}, 400)
            if patch.get("status") == "confirmed" and b["status"] != "confirmed":
                return R({"message": "A booking is confirmed only after the payment is verified"}, 400)
            if b["status"] == "cancelled" and patch.get("status", "cancelled") != "cancelled":
                return R({"message": "This booking is cancelled"}, 400)
            if patch.get("status") == "awaiting_confirmation" and b["status"] not in ("awaiting_payment", "awaiting_confirmation"):
                return R({"message": "That change is not allowed"}, 400)
            if b["status"] == "confirmed" and "utr" in patch and patch["utr"] != b.get("utr"):
                return R({"message": "That change is not allowed"}, 400)
        if "starts_at" in patch and patch["starts_at"] != b["starts_at"] and b["status"] != "cancelled" and not staff \
                and _far(patch["starts_at"]):
            return R({"message": _far(patch["starts_at"])}, 400)
        if "starts_at" in patch and patch["starts_at"] != b["starts_at"] and b["status"] != "cancelled" and not staff \
                and _clash(b["doctor"], patch["starts_at"], b["id"]):
            return R({"message": CLASH}, 400)
        b.update({k: v for k, v in patch.items() if k in ("starts_at", "status", "patient_tz", "utr", "pay_later", "paid_at")}); return R([])
    if path.startswith("/rest/v1/doctor_profiles"):
        P = S.setdefault("profiles", {k: {"doctor": k, "qualifications": "MD (Medicine)" if k == "anil" and os.environ.get("DEMO_NAME") else "", "registration": "", "experience_years": None, "languages": "", "focus": "", "about": "", "updated_at": NOW().isoformat()} for k in ("anil", "sid")})
        if method == "GET": return R(list(P.values()))
        if method == "PATCH":
            if not OWN(u): return R([])
            key = (kw.get("params") or {})["doctor"][3:]; patch = json.loads(body)
            bad = [c for c in ("qualifications", "registration", "languages", "focus", "about") if len(patch.get(c, "")) > {"qualifications": 200, "registration": 120, "languages": 120, "focus": 300, "about": 1200}[c]]
            if bad or not (patch.get("experience_years") is None or 0 <= patch["experience_years"] <= 70): return R({"message": "check constraint"}, 400)
            P[key].update(patch); P[key]["updated_at"] = NOW().isoformat(); return R([P[key]])
        return R({"message": "permission denied"}, 403)
    if path.startswith("/rest/v1/articles"):
        AR = S.setdefault("articles", [])
        params = kw.get("params") or {}; nowi = NOW().isoformat()
        me_doc = CH.EMAIL_DOC.get(u["email"]) if u else None
        if method == "GET":
            vis = [a for a in AR if a["status"] == "published" or (u and OWN(u))]
            return R(_match(vis, params))
        if method == "POST":
            row = json.loads(body)
            if not (u and OWN(u) and me_doc) or set(row) - {"title", "summary", "body", "topic", "status", "ai_draft"}:
                return R({"message": "new row violates row-level security policy"}, 403)
            row.update(id=len(AR) + 1, doctor=me_doc, created_at=nowi, updated_at=nowi,
                       published_at=nowi if row.get("status") == "published" else None)
            row.setdefault("ai_draft", False); AR.append(row); return R([row], 201)
        if method == "PATCH":
            patch = json.loads(body)
            for a in _match(AR, params):
                if a["doctor"] != me_doc or set(patch) - {"title", "summary", "body", "topic", "status"}: continue
                was = a["status"]; a.update(patch); a["updated_at"] = nowi
                if a["status"] == "published" and was != "published": a["published_at"] = nowi
                if a["status"] == "draft": a["published_at"] = None
            return R([])
        if method == "DELETE":
            for a in _match(AR, params):
                if a["doctor"] == me_doc: AR.remove(a)
            return R([])
    T = path.split("/rest/v1/")[1].split("?")[0] if path.startswith("/rest/v1/") else ""
    if T in ("visit_notes", "visit_intake", "visit_ratings", "family_members", "medicine_logs", "profiles", "med_buddies", "visit_arrivals", "visit_confirms",
             "water_logs", "cycle_logs", "vaccinations", "feedback", "insurance_policies", "mind_checks", "food_logs", "sleep_logs", "activity_logs",
             "alarm_devices", "health_checks", "pulse_logs", "notifications") or (T == "medicines" and method == "PATCH"):
        res = fake_table(T, method, kw.get("params") or {}, json.loads(body) if body else None, u)
        return res
    if path.startswith("/rest/v1/medicines") and method == "POST":
        rows = json.loads(body); rows = rows if isinstance(rows, list) else [rows]
        for r in rows:
            r.setdefault("active", True); r.update(id=len(S.setdefault("meds", [])) + 1, user_id=u["id"], created_at=NOW().isoformat()); S["meds"].append(r); print("MED", r["name"], r.get("times"), flush=True)
        return R(rows, 201)
    if path.startswith("/rest/v1/vitals") and method == "POST" and u:  # a reading the patient saves (kept, so pages show it)
        rows = json.loads(body); rows = rows if isinstance(rows, list) else [rows]
        for r in rows:
            S.setdefault("rxvitals", []).append(dict(r, id=6000 + len(S.get("rxvitals", [])), user_id=u["id"], created_at=NOW().isoformat(),
                                                     measured_at=r.get("measured_at") or NOW().isoformat()))
        return R([], 201)
    if path.startswith("/rest/v1/medicines") and method == "GET":
        return R(_match([m for m in S.get("meds", []) if m["user_id"] == u["id"]], kw.get("params") or {}))
    if path.startswith("/rest/v1/chat_reads") and method == "POST":
        row = json.loads(body); S["reads"][(u["id"], row["patient_id"], row["doctor"])] = row["last_id"]; return R([], 201)
    if path.startswith("/storage/v1/object/reports/") and method == "POST":  # a patient's report or photo (test_photo)
        name_ = path.split("/object/reports/", 1)[1]
        if name_.startswith("clinic/") and not OWN(u): return R({"error": "new row violates row-level security policy"}, 403)
        S["storage"]["reports/" + name_] = body; return R({"Key": path})
    if path.startswith("/storage/v1/object/authenticated/reports/") and method == "GET":  # the file itself (ak_readrx, Ask AI)
        k = "reports/" + path.split("/authenticated/reports/", 1)[1]
        clinic_ok = k.startswith("reports/clinic/") and (OWN(u) or any(r.get("file_path") == k[8:] and r["user_id"] == (u or {}).get("id") for r in S["reports"]))
        if k not in S["storage"] or not (clinic_ok or k.startswith("reports/" + (u or {}).get("id", "-") + "/")): return R({"error": "not found"}, 404)
        r = R({}); v = S["storage"][k]; r.content = v if isinstance(v, bytes) else str(v).encode(); return r
    if path.startswith("/storage/v1/object/sign/reports/"):
        return R({"signedURL": "/object/sign/reports/" + path.split("/sign/reports/", 1)[1] + "?token=t"})
    if path.startswith("/rest/v1/reports") and method in ("PATCH", "DELETE") and u:  # own rows; staff only the doctor's note on shared ones
        prm = kw.get("params") or {}
        staff = OWN(u) or u["email"] == "reception@example.com"
        mine = _match([r for r in S["reports"] if r["user_id"] == u["id"] or (staff and r["shared"] and method == "PATCH" and set(json.loads(body or "{}")) == {"doctor_notes"})], prm)
        if method == "DELETE":
            S["reports"] = [r for r in S["reports"] if r not in mine]; return R([])
        b_ = json.loads(body or "{}")
        if set(b_) & {"rx_booking", "rx_data", "pad", "user_id", "lab_booking", "lab_data", "lab_by", "lab_writer"}: return R({"message": "That change is not allowed"}, 400)
        if any(r.get("lab_booking") for r in mine) and set(b_) - {"shared", "doctor_notes"}:
            return R({"message": "This report came from the clinic. It cannot be changed."}, 400)
        for r in mine: r.update(b_)
        return R([dict(r) for r in mine])
    if path.startswith("/rest/v1/reports") and method == "POST" and u:  # mirrors the insert policy: the row is the patient's own
        if set(json.loads(body)) & {"rx_booking", "rx_data", "pad", "lab_booking", "lab_data", "lab_by", "lab_writer"}: return R({"message": "That change is not allowed"}, 400)
        row = dict(json.loads(body), id=max([r["id"] for r in S["reports"]] + [0]) + 1, user_id=u["id"],
                   created_at=NOW().isoformat(), doctor_notes=None)
        S["reports"].append(row); return R([row], 201)
    if path.startswith("/storage/v1/object/list/"):
        pre = json.loads(body)["prefix"] + "/"
        return R([{"id": k, "name": k[len(pre):]} for k in sorted(S["storage"]) if k.startswith(pre)])
    if path.startswith("/storage/v1/object/sign/"):
        return R([{"path": p, "signedURL": f"/object/sign/call-recordings/{p}?token=t"} for p in json.loads(body)["paths"]])
    if path.startswith("/storage/v1/object/call-recordings/") and method == "POST":
        if not OWN(u): return R({"error": "denied"}, 403)
        S["storage"][path.split("call-recordings/", 1)[1]] = body
        return R({"Key": path})
    if path == "/storage/v1/object/call-recordings" and method == "DELETE":
        for p in json.loads(body)["prefixes"]: S["storage"].pop(p, None)
        return R([])
    if path.startswith("/rest/v1/"):
        table = path.split("/rest/v1/")[1].split("?")[0]
        params = kw.get("params") or {}
        if method != "GET": return R([])
        if table == "staff": return R([{"email": "reception@example.com"}] if u and u["email"] in ("reception@example.com", ANIL_EMAIL, SID_EMAIL) else [])  # the real staff list is empty; owners still get in
        if table == "doctor_chat":
            doc_of_me = CH.EMAIL_DOC.get(u["email"])
            rows = [m for m in S["chat"] if m["patient_id"] == u["id"] or m["doctor"] == doc_of_me or OWN(u)]  # every owner reads (2026-12-07)
            for k, v in params.items():
                if isinstance(v, str) and v.startswith("gt."): rows = [r for r in rows if int(r[k]) > int(v[3:])]
            rows = sorted(rows, key=lambda m: m["id"], reverse=params.get("order") == "id.desc")
            for k, v in params.items():
                if isinstance(v, str) and v.startswith("eq."): rows = [r for r in rows if str(r.get(k)) == v[3:]]
            return R(rows[:int(params.get("limit", 1000))])
        if table == "vitals" and S.get("rxvitals") and not os.environ.get("EXTRA"):
            return R(sorted(_match([v for v in S["rxvitals"] if v["user_id"] == u["id"]], params), key=lambda v: v["measured_at"], reverse=True))
        if table == "vitals" and os.environ.get("EXTRA"):
            n = NOW()
            mk = lambda k, v, v2, h: {"id": 900 + h, "kind": k, "value": v, "value2": v2, "unit": "", "source": "manual", "user_id": u["id"], "measured_at": (n - timedelta(hours=h)).isoformat(), "created_at": (n - timedelta(hours=h)).isoformat()}
            extra = [mk("glucose", 140 + (h % 5) * 10, None, 24 * d + 5) for d, h in zip(range(1, 17), range(16))] if os.environ.get("NEWF") else []
            extra += [mk("weight", 72.5, None, 200), mk("weight", 71.0, None, 6)] if os.environ.get("NEWF") else []
            allv = [mk("blood_pressure", 152, 96, 2, ), mk("glucose", 65, None, 3), mk("blood_pressure", 148, 92, 50), mk("blood_pressure", 146, 94, 98)] + extra
            allv += [v for v in S.get("rxvitals", []) if v["user_id"] == u["id"]]  # readings from a prescription (visit_notes_to_app)
            return R(sorted(allv, key=lambda v: v["measured_at"], reverse=True))
        if table == "calls" and u and "id" in params:  # owners read every call, a patient their own (the call screen finds the booking)
            rows = [{k: v for k, v in c.items() if isinstance(v, (str, int, float, bool, type(None), list, dict))}
                    for c in S["calls"].values() if OWN(u) or c.get("patient_id") == u["id"]]
            return R(json.loads(json.dumps(_match(rows, params)[:int(params.get("limit", 1000))], default=str)))
        if table == "doctor_checks":
            DOCME = CH.EMAIL_DOC.get(u["email"])
            rows = [c for c in S["checks"].values() if c["user_id"] == u["id"] or c["doctor"] == DOCME or OWN(u)]  # every owner reads (2026-12-07)
            for k, v in params.items():
                if isinstance(v, str) and v.startswith("eq."): rows = [r for r in rows if str(r.get(k)) == v[3:]]
                if isinstance(v, str) and v.startswith("gte."): rows = [r for r in rows if str(r.get(k) or "") >= v[4:]]
            rows = sorted(rows, key=lambda r: r["id"], reverse=True)
            return R(rows[:int(params.get("limit", 1000))])
        if table == "chat_reads":
            return R([{"patient_id": k[1], "doctor": k[2], "last_id": v} for k, v in S["reads"].items() if k[0] == u["id"]])
        if table == "bookings":
            rows = [r for r in S["bookings"].values() if OWN(u) or u["email"] == "reception@example.com" or r["user_id"] == u["id"]]
        elif table == "reports":  # mirrors RLS: own reports, plus shared ones for clinic staff
            staff = OWN(u) or u["email"] == "reception@example.com"
            return R(_match([r for r in S.get("reports", []) if r["user_id"] == u["id"] or (r["shared"] and staff)], params))
        elif table == "calls":
            rows = [dict(id=c["id"], booking_id=c["booking_id"], patient_name=c["patient_name"], doctor=c["doctor"], status=c["status"], final=c["final"],
                         created_at=c["created"].isoformat(), rec_chunks=c["rec_chunks"], rec_bytes=c["rec_bytes"], rec_secs=c["rec_secs"], rec_mime=c["rec_mime"],
                         answered_at=c["answered_at"].isoformat() if hasattr(c.get("answered_at"), "isoformat") else c.get("answered_at"))
                    for c in sorted(S["calls"].values(), key=lambda c: -c["id"]) if OWN(u) or c["patient_id"] == u["id"]]
        else:
            return R([])
        for k, v in params.items():
            if isinstance(v, str) and v.startswith("eq."):
                rows = [r for r in rows if str(r.get(k)).lower() == v[3:].lower()]
            elif v == "not.is.null":
                rows = [r for r in rows if r.get(k) is not None]
        return R(rows)
    return R({}, 404)


A.http = fake_http
A.PAY_SECRET = A.PAY_SECRET or "test-secret"  # the lock functions check it like the database does

# Cashfree stand-in (MEMB=1): orders are kept here and every order counts as PAID when asked.
if os.environ.get("MEMB"):
    A.CF_ON = True
    A.PAY_SECRET = A.PAY_SECRET or "test-secret"
    A.CF_SECRET = "cf-test-secret"
    ORDERS = {}
    def fake_cf(method, path, **kw):
        if method == "POST" and path == "/orders":
            o = json.loads(kw["data"]); ORDERS[o["order_id"]] = o
            return R({"payment_session_id": "sess_" + o["order_id"], "order_id": o["order_id"]})
        if method == "GET" and path.startswith("/orders/"):
            o = ORDERS.get(path.split("/")[-1])
            if not o: return R({"message": "order not found"}, 404)
            return R({"order_status": "PAID", "order_currency": "INR", "order_amount": o["order_amount"]})
        return R({}, 404)
    A.cf = fake_cf
    @A.app.get("/fake/orders")
    def fake_orders():
        return {"orders": list(ORDERS.values())}

import requests as _rq
_real_post = _rq.post
GEMINI_SEEN = []
SHOP_CALLS = []
def fake_post(url, *a, **kw):
    if "places.googleapis.com" in url or "routes.googleapis.com" in url:  # Google Places / Routes stand-in (ak_shops)
        body = kw.get("json") or {}
        SHOP_CALLS.append({"url": url, "body": body, "key": (kw.get("headers") or {}).get("X-Goog-Api-Key")})
        if "places" in url:
            c = (body.get("locationRestriction") or {}).get("circle", {}).get("center") or {"latitude": 28.4436, "longitude": 80.5872}
            la, lo = c["latitude"], c["longitude"]
            wk = ["Monday: 9:00 AM – 9:00 PM", "Tuesday: 9:00 AM – 9:00 PM", "Wednesday: 9:00 AM – 9:00 PM", "Thursday: 9:00 AM – 9:00 PM",
                  "Friday: 9:00 AM – 9:00 PM", "Saturday: 9:00 AM – 9:00 PM", "Sunday: Closed"]
            out = {"places": [
                {"id": "pB", "displayName": {"text": "Care Chemist"}, "shortFormattedAddress": "Station Road", "location": {"latitude": la + 0.02, "longitude": lo},
                 "currentOpeningHours": {"openNow": False, "weekdayDescriptions": wk}, "businessStatus": "OPERATIONAL"},
                {"id": "pA", "displayName": {"text": "City Medical Store"}, "shortFormattedAddress": "Opposite old hospital", "location": {"latitude": la + 0.005, "longitude": lo},
                 "currentOpeningHours": {"openNow": True, "weekdayDescriptions": wk}, "nationalPhoneNumber": "05871 000000", "businessStatus": "OPERATIONAL"},
                {"id": "pC", "displayName": {"text": "Old Closed Chemist"}, "location": {"latitude": la, "longitude": lo}, "businessStatus": "CLOSED_PERMANENTLY"},
                {"id": "pD", "displayName": {"text": "New Life Pharmacy"}, "location": {"latitude": la + 0.01, "longitude": lo}, "businessStatus": "OPERATIONAL"}]}
        else:
            per = {"DRIVE": 360, "TWO_WHEELER": 300, "WALK": 1020}[body["travelMode"]]
            out = [{"originIndex": 0, "destinationIndex": i, "duration": f"{per * (i + 1)}s", "distanceMeters": 1200 * (i + 1), "condition": "ROUTE_EXISTS"}
                   for i in range(len(body["destinations"]))]
        r = R(out); r.status_code = 200; r.ok = True
        return r
    if "generativelanguage" not in url:
        return _real_post(url, *a, **kw)
    body = kw.get("json") or {}
    if "AUDIO" in str((body.get("generationConfig") or {}).get("responseModalities")):  # ak_voice: a short tone instead of a voice
        import math, struct  # noqa: E401
        txt = body["contents"][-1]["parts"][0]["text"]
        S.setdefault("tts", []).append((url.split("/models/")[1].split(":")[0], txt))
        if "gemini-2.5-flash-preview-tts" in url and S.get("tts_busy"):
            r = R({"error": "busy"}); r.status_code = 503; r.ok = False; return r
        pcm = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * k / 24000))) for k in range(24000 // 4))
        r = R({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000",
                                                                     "data": base64.b64encode(pcm).decode()}}]}}]})
        r.status_code = 200; r.ok = True
        return r
    GEMINI_SEEN.append(body)
    parts = body["contents"][-1]["parts"]
    prompt = " ".join(p.get("text", "") for p in parts)
    sysx = str(body.get("systemInstruction", {}).get("parts", [{}])[0].get("text", ""))
    if sysx.startswith("You translate the words"):
        lang = sysx.split(" into ", 1)[1].split(".", 1)[0]
        src = json.loads(prompt)
        S.setdefault("ui_tr", []).append((lang, len(src)))
        # fake translation; a text with SLIP gets a dose added, which the app must refuse
        out = json.dumps({k: ("[" + lang[:2].upper() + "] " + v + (" 500 mg" if "SLIP" in v else "")) for k, v in src.items()}, ensure_ascii=False)
        r = R({"candidates": [{"content": {"parts": [{"text": out}]}}]}); r.status_code = 200; r.ok = True
        return r
    if sysx.startswith("PAPER CHECK"):  # ak_papers: the file's bytes say which paper it is (tests/test_papers.py)
        import base64 as _b64
        raw = b"".join(_b64.b64decode(p["inline_data"]["data"]) for p in parts if p.get("inline_data"))
        m = re.search(rb"PAPER:([a-z0-9]+)", raw); tag = m.group(1).decode() if m else "none"
        S.setdefault("paper_reads", []).append(tag)
        d0 = (A.now().date() - timedelta(days=2)).isoformat()
        me = USERS["tok-p1"]["name"]
        P = {
         "anil": {"medical": True, "kind": "prescription", "pad": "ak", "date": d0, "about": "Fever and cough", "doctor_name": "Dr. A.K. Kapoor",
                  "doctor_quals": "M.B.B.S., M.D. (Med.)", "place": "Kapoor Clinic", "place_address": "Opp. Kamal Cinema, Palia Kalan", "rx_no": "",
                  "patient": me, "age": "34 years", "sex": "Female", "details": {"bp": "140/90", "pulse": "88", "allergy": "Sulpha drugs"},
                  "complaint": "Fever and cough for 3 days", "diagnosis": "Viral fever",
                  "medicines": [{"name": "Tab Dolo 650", "dose": "1 tablet", "when": ["morning", "night"], "days": "5", "food": "after", "note": "", "unclear": False},
                                {"name": "Tab Azee 500", "dose": "1 tablet", "when": ["morning"], "days": "1", "food": "", "note": "", "unclear": False},
                                {"name": "Syp Gr(?)", "dose": "10 ml", "when": ["night"], "days": "5", "food": "", "note": "", "unclear": True}],
                  "tests": "CBC", "advice": "Drink plenty of water", "follow_up": "", "lines": [{"text": "Review after 5 days"}]},
         "sid": {"medical": True, "kind": "prescription", "pad": "ak", "date": d0, "about": "Tooth pain", "doctor_name": "Dr. Siddharth Kapoor",
                 "doctor_quals": "B.D.S, M.D.S", "place": "Kapoor Dental Clinic", "place_address": "", "rx_no": "", "patient": me, "age": "", "sex": "",
                 "details": {}, "complaint": "Pain in lower left tooth", "diagnosis": "Deep caries 36",
                 "medicines": [{"name": "Tab Ketorol DT", "dose": "1 tablet", "when": ["sos"], "days": "3", "food": "after", "note": "", "unclear": False}],
                 "tests": "", "advice": "Warm salt water rinse", "follow_up": "", "lines": []},
         "other": {"medical": True, "kind": "blood", "pad": "ak", "date": "2026-12-10", "about": "Thyroid test", "doctor_name": "Dr. R. Gupta",
                   "doctor_quals": "MD (Path.)", "place": "City Care Lab", "place_address": "Station Road, Lakhimpur", "rx_no": "", "patient": me,
                   "age": "", "sex": "", "details": {}, "complaint": "", "diagnosis": "", "medicines": [], "tests": "", "advice": "", "follow_up": "",
                   "lines": [{"text": "TSH 6.2 uIU/mL (normal 0.4 to 4.0)"}, {"text": "Referred by Dr. Anil Kapoor"}]},
         "otherrx": {"medical": True, "kind": "prescription", "pad": "ak", "date": d0, "about": "Cough", "doctor_name": "Dr. Meena Rao",
                     "doctor_quals": "MBBS", "place": "Rao Clinic", "place_address": "", "rx_no": "", "patient": "Ramesh", "age": "60 years", "sex": "Male",
                     "details": {"bp": "150/95", "allergy": "Latex"}, "complaint": "Dry cough", "diagnosis": "",
                     "medicines": [{"name": "Tab Montair LC", "dose": "1 tablet", "when": ["night"], "days": "10", "food": "", "note": "", "unclear": False}],
                     "tests": "", "advice": "", "follow_up": "", "lines": []},
         "rash": {"medical": False},
         "xray": {"medical": True, "kind": "xray", "pad": "ak", "date": "2026-11-02", "about": "Chest X-ray", "doctor_name": "Dr. P. Singh",
                  "doctor_quals": "MD (Radiology)", "place": "Lakhimpur Imaging Centre", "place_address": "", "rx_no": "", "patient": me,
                  "age": "", "sex": "", "details": {}, "complaint": "", "diagnosis": "", "medicines": [], "tests": "", "advice": "", "follow_up": "",
                  "lines": [{"text": "Lungs clear. Heart size normal."}]},
        }
        out = json.dumps(P.get(tag, {"medical": False}), ensure_ascii=False)
        r = R({"candidates": [{"content": {"parts": [{"text": out}]}}]}); r.status_code = 200; r.ok = True
        return r
    if sysx.startswith("REPORT READER"):  # ak_readrx: a reading of a prescription, with slips the app must remove
        S.setdefault("read_models", []).append(url.split("/models/", 1)[-1].split(":", 1)[0])
        if "CUTOFF" in prompt and "pro" in url:  # a strong model's answer cut off: the app must try the next model
            r = R({"candidates": [{"content": {"parts": [{"text": '{"kind": "prescription", "summary": "This is'}]}}]}); r.status_code = 200; r.ok = True
            return r
        out = json.dumps({"kind": "prescription", "summary": "This is a prescription from Dr. Anil Kapoor dated 20 Nov 2026. You can also take vitamin C tablets daily.",
                          "steps": ["Take Paracetamol 650 mg, 1 tablet three times a day after food, for 3 days.",
                                    "Also take vitamin C every day.", "Get the CBC blood test done at Shree Pathology.",
                                    "Come back after 1 week."],
                          "places": [{"name": "Gupta Medical Store", "address": "Main Road, Palia Kalan", "phone": "05871-234567", "kind": "medical store", "why": "Buy the medicines."},
                                     {"name": "Shree Pathology", "address": "Station Road, Palia Kalan", "phone": "", "kind": "lab", "why": "Get the CBC blood test done."},
                                     {"name": "Dr. Siddharth Kapoor", "address": "", "phone": "94152 32231", "kind": "clinic", "why": ""},
                                     {"name": "City Hospital", "address": "", "phone": "", "kind": "hospital", "why": "Go there if the fever does not go down."}],
                          "medicines": [{"name": "Paracetamol 650 mg", "how": "1 tablet three times a day after food for 3 days", "what": "A medicine for fever and body pain.", "unclear": False,
                                         "dose": "1 tablet", "times": ["morning", "afternoon", "night"], "days": 3, "food": "after"},
                                        {"name": "Azithromycin 500 mg", "how": "1 tablet once a day for 3 days", "what": "An antibiotic, a medicine against germs. You can stop Azithromycin when you feel better.", "unclear": False,
                                         "dose": "1 tablet", "times": ["morning"], "days": "3 days", "food": ""},
                                        {"name": "Tab Xyzol", "how": "", "what": "", "unclear": True, "dose": "", "times": [], "days": 0, "food": ""}],
                          "readings": {"bp": "140/90", "pulse": "88", "temp": "", "spo2": "", "sugar": "", "weight": "", "_": ""}, "allergy": "Sulpha drugs",
                          "lines": [{"text": "CBC", "meaning": "A blood test that counts your blood cells."}, {"text": "Review after 1 week", "meaning": "Come back to the doctor after one week."}],
                          "words": [{"word": "TDS", "meaning": "Three times a day."}, {"word": "OD", "meaning": "Once a day."}],
                          "ask": ["How long should I take these medicines?"]}, ensure_ascii=False)
        r = R({"candidates": [{"content": {"parts": [{"text": out}]}}]}); r.status_code = 200; r.ok = True
        return r
    if sysx.startswith("You are the Smart Health Check"):  # ak_symcheck: an urgency line first, like the real prompt asks
        lvl = "Emergency now" if "EMERG" in prompt else "Not urgent" if "MILD" in prompt else "See a doctor this week"
        out = f"Urgency: {lvl}\n**What this may be**\n- A common problem.\n**What to do now**\n- Rest and drink water.\n**Get help fast if**\n- It gets much worse."
        r = R({"candidates": [{"content": {"parts": [{"text": out}]}}]}); r.status_code = 200; r.ok = True
        return r
    if body.get("generationConfig", {}).get("responseMimeType") == "application/json":
        out = json.dumps({"quality": "good", "quality_tip": "", "summary": "Your front teeth look mostly healthy. There is some yellow build-up near the gums.",
                          "findings": [{"area": "Lower front teeth", "seen": "Yellow build-up along the gum line", "may_be": "plaque or tartar", "level": "soon"},
                                       {"area": "Upper left back tooth", "seen": "A small dark spot", "may_be": "a possible cavity", "level": "soon"}],
                          "care": ["Brush twice a day for two minutes", "Clean between your teeth once a day"],
                          "see_dentist": "Book a check-up and cleaning in the next few weeks.", "urgent": False})
    elif str(body.get("systemInstruction", {}).get("parts", [{}])[0].get("text", "")).startswith("Translate this answer"):
        # fake translation: Cyrillic prefix + the text; a translator that slips in a dose must still be filtered
        out = "ПЕРЕВОД: " + prompt + ("\nДайте парацетамол 500 mg." if "SLIP" in prompt else "")
    elif "EYEDROPS" in prompt:  # tests/test_paperfix.py: Ask AI reads out the medicines written on the patient's own paper
        out = ("This is a prescription from an eye hospital.\n"
               "- Written on the paper: Timolol 0.5% eye drops, 1 drop twice a day in both eyes - drops that lower the pressure in the eye.\n"
               "- Written on the paper: Cap Vitamin A 1 a day for 30 days - a vitamin for the eyes.\n"
               "- You can also take Crocin 500 mg for pain.\n"
               "Follow the paper and ask the doctor who wrote it about any doubt."
               + ("\nPAPERRULE" if "PAPER RULE" in sysx else "") + "\nNEXT: video\nLANG: English")
    elif os.environ.get("DEMO_NAME") and any("ऀ" <= ch <= "ॿ" for ch in prompt):  # a Hindi question gets a Hindi sample answer
        out = ("152/96 सामान्य से ज़्यादा है। सही रीडिंग 120/80 से कम होती है, और **इस हफ़्ते आपकी रीडिंग भी ज़्यादा रही हैं "
               "(औसत 149/94)**।\n\n**अभी क्या करें**\n- 5 मिनट शांत बैठें और फिर से जाँचें।\n- हर रीडिंग लिखें, ताकि डॉ. अनिल कपूर "
               "उन्हें देख सकें।\n\n**तुरंत 108 पर कॉल करें** अगर सीने में दर्द, बहुत तेज़ सिरदर्द या एक तरफ़ कमज़ोरी हो।"
               "\nNEXT: video, clinic, reading\nLANG: Hindi")
    elif os.environ.get("DEMO_NAME"):  # a clean sample answer for the app video and store pictures
        out = ("152/96 is higher than it should be. A healthy reading is below 120/80, and **your readings this week are also high "
               "(average 149/94)**.\n\n**What you can do now**\n- Sit quietly for 5 minutes and check again.\n- Write down each reading, "
               "so Dr. Anil Kapoor can see them.\n\n**Call 108 at once** if you have chest pain, a very bad headache or weakness on one side."
               "\nNEXT: video, clinic, reading\nLANG: English")
    else:
        used = "PATIENT RECORD" in prompt
        out = ("A reading of 150/95 is high. **What you can do**\n- Rest and check again.\n- Take paracetamol 500 mg. Give it every 6 hours.\n- Keep taking your metformin as prescribed.\n\nRecord used: " + ("yes" if used else "no")
               + "\nNEXT: video, shop=Metformin 500, reminder" + ("\nLANG: Russian" if any("\u0400" <= ch <= "\u04ff" for ch in prompt) else "\nLANG: English"))
    r = R({"candidates": [{"content": {"parts": [{"text": out}]}}]}); r.status_code = 200; r.ok = True
    return r
_rq.post = fake_post
os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("GOOGLE_MAPS_KEY", "test-maps-key")
if os.environ.get("DEMO_NAME"):  # sample patient name for store pictures and the app video
    USERS["tok-p1"]["name"] = os.environ["DEMO_NAME"]
    if any("\u0900" <= ch <= "\u097f" for ch in os.environ["DEMO_NAME"]):  # Hindi video: the sample profile in Hindi too
        S["prof"] = {"11111111-1111-4111-8111-111111111111": {"user_id": "11111111-1111-4111-8111-111111111111", "blood_group": "B+",
                     "allergies": "पेनिसिलिन", "emergency_name": "आशा (बहन)", "emergency_phone": "9876543210", "birth_date": "1980-05-01",
                     "phone": "9999999999", "country": "IN", "region": "Uttar Pradesh", "city": "पलिया कलाँ",
                     "address": "इंद्रा नगर, पलिया कलाँ 262902"},
                     "66666666-6666-4666-8666-666666666666": {"user_id": "66666666-6666-4666-8666-666666666666", "country": "IN", "region": "Uttar Pradesh", "city": "Lakhimpur", "address": "Test road 2, Lakhimpur"},
                     "44444444-4444-4444-8444-444444444444": {"user_id": "44444444-4444-4444-8444-444444444444", "country": "IN", "region": "Uttar Pradesh", "city": "Palia Kalan", "address": "Clinic road, Palia Kalan"}}
    for _r in list(S["bookings"].values()) + REPORTS:
        if _r.get("patient_name") == "Test Patient": _r["patient_name"] = os.environ["DEMO_NAME"]


@A.app.get("/fake/shop-calls")
def fake_shop_calls():
    return json.dumps(SHOP_CALLS)

@A.app.post("/fake/med-age")
def fake_med_age():
    """Make a user's medicines older: {"who": "tok-p1", "days": 1} (test_medtoday: a medicine added today never says
    "Not ticked yet" for a time before it was added, so the test ages them to check the chip)."""
    from flask import request as rq
    j = rq.get_json(force=True); u = USERS[j["who"]]
    for m in S.get("meds", []):
        if m.get("user_id") == u["id"]:
            m["created_at"] = (NOW() - timedelta(days=int(j.get("days", 1)))).isoformat()
    return {"ok": True}


@A.app.post("/fake/pulse")
def fake_pulse():
    """Seed past check-ins: {"who": "tok-p1", "days": [[days_ago, mood, score], ...]} (test_daily)."""
    from flask import request as rq
    j = rq.get_json(force=True); u = USERS[j["who"]]
    rows = S.setdefault("tbl", {}).setdefault("pulse_logs", [])
    for ago, mood, score in j["days"]:
        d = (A.now().date() - timedelta(days=ago)).isoformat()
        rows[:] = [r for r in rows if not (r["user_id"] == u["id"] and r["day"] == d)]
        S["nid"] += 1
        rows.append({"id": S["nid"] + 5000, "user_id": u["id"], "day": d, "score": score,
                     "answers": {"mood": str(mood), "sleep": "3", "water": "2", "body": "3"}})
    return "ok"

@A.app.get("/fake/read-models")
def fake_read_models():
    return json.dumps(S.get("read_models", []))

@A.app.get("/fake/gemini-last")
def fake_gemini_last():
    return json.dumps(GEMINI_SEEN[-1] if GEMINI_SEEN else {})


def fake_session():
    u = USERS.get(request.cookies.get("who"))
    return {**u, "token": request.cookies.get("who"), "new": None} if u else None


A.session = fake_session
import ak_lock as _L
_L.sid_of = lambda u: u["token"]  # the fake token stands for one sign-in session


@A.app.get("/fake/storage/v1/object/sign/call-recordings/<path:p>")
def fake_obj(p):
    return Response(S["storage"][p], mimetype="video/webm")


@A.app.get("/fake/storage/v1/object/sign/chat-audio/<path:p>")
def fake_audio(p):
    return Response(S["audio"][p], mimetype="audio/webm")


@A.app.post("/fake/alarm_seen")
def fake_alarm_seen():  # tests: the patient's alarm phones check in (as the Android app does every hour)
    for r in S.setdefault("tbl", {}).get("alarm_devices", []): r["seen_at"] = NOW().isoformat()
    return {"ok": True}


@A.app.get("/fake/alarm_tokens")
def fake_alarm_tokens():
    return json.dumps(S.get("alarm_tokens", []))


@A.app.post("/fake/sign")
def fake_sign():
    """Tests only: the server's signature for an AI answer, so a test can send a real doctor check."""
    import ak_checks
    d = request.get_json(force=True)
    return {"sig": ak_checks.sign("answer", d["q"], d["a"])}


@A.app.get("/fake/writes")
def fake_writes():
    return json.dumps(S.get("writes", []), default=str)


@A.app.get("/fake/scans")
def fake_scans_list():
    return json.dumps(S.setdefault("scans", []), default=str)


@A.app.get("/fake/bookings")
def fake_bookings():
    return json.dumps(list(S["bookings"].values()), default=str)


@A.app.post("/fake/booking/<int:bid>")
def fake_booking_set(bid):  # tests age a booking (created_at) to check the 30-minute hold
    S["bookings"][bid].update(request.get_json(force=True)); return {"ok": True}


@A.app.post("/fake/call")
def fake_call_add():  # tests: a call for a booking that a doctor answered, but nobody pressed End (not final)
    d = request.get_json(force=True); b = S["bookings"][d["booking"]]
    i = S["nid"]; S["nid"] += 1
    S["calls"][i] = dict(id=i, booking_id=b["id"], patient_id=b["user_id"], patient_name=b["patient_name"], doctor="anil", status="ended", final=False,
                         created=NOW(), answered_by=None, answered_at=NOW() if d.get("answered", True) else None, ver=0, offer=None, answer=None,
                         rec_mime=None, rec_chunks=0, rec_bytes=0, rec_secs=None)
    return {"id": i}


@A.app.get("/fake/checks")
def fake_checks():
    return json.dumps({k: {x: y for x, y in v.items()} for k, v in S["checks"].items()}, default=str)


@A.app.get("/fake/state")
def fake_state():
    return {"calls": [{k: v for k, v in c.items() if k in ("id", "status", "final", "rec_chunks", "rec_bytes", "rec_secs", "ver")} for c in S["calls"].values()],
            "guests": [{k: v for k, v in g.items() if k in ("id", "user", "status", "ver_p", "ver_d")} for g in S["guests"].values()],
            "links": [{k: v for k, v in l.items() if k in ("id", "from", "to", "ver")} | {"answered": bool(l["answer"])} for l in S["links"].values()],
            "storage": {k: len(v) for k, v in S["storage"].items()}}


PUSHES = []
if os.environ.get("NEWF"):
    import ak_more as _M, ak_visit as _V, ak_checks as _K

    def _rec_push(who, data, ttl=60):
        PUSHES.append(dict(data, who=str(who)))
        if C.KEEP: C.KEEP(who, data)  # ak_notif keeps a copy, as the real push_to does
        return 1
    for _mod in (_M, _V, CH, _K, A):
        _mod.push_to = _rec_push

    @A.app.post("/fake/run")
    def fake_run():
        d = request.get_json(force=True)
        for k, v in d.items(): S["fake_" + k] = v
        PUSHES.clear()
        n = {"refills": _M.send_refills(), "missed": _M.send_missed(), "visits": _V.send_visit_reminders(), "rate": _V.send_rate_asks()}
        for k in d: S.pop("fake_" + k, None)
        return {"n": n, "pushes": list(PUSHES)}

    @A.app.route("/fake/signin", methods=["GET", "POST"])
    def fake_signin():  # test_signin: what the sign-in pages sent; POST drops the new patient's place and sets their sign-up record
        from flask import request as rq
        if rq.method == "POST":
            fake_table("profiles", "GET", {}, None, USERS["tok-n1"])  # loads the sample profiles first
            if not rq.args.get("keep"): S["prof"].pop(USERS["tok-n1"]["id"], None)
            S["n1meta"] = rq.get_json(silent=True)  # None: the default sign-up record (with a place)
            for k in ("signups", "resends", "recovers", "metaclears", "pwchecks", "logouts", "pwputs"): S[k] = []
        return {k: S.get(k, []) for k in ("signups", "resends", "recovers", "metaclears", "pwchecks", "logouts", "pwputs")} | {"n1place": (S.get("prof") or {}).get(USERS["tok-n1"]["id"])}

    @A.app.get("/fake/pushes")
    def fake_pushes():
        return {"pushes": PUSHES}

    @A.app.get("/fake/reports")
    def fake_reports():  # test_papers: every report row as stored
        return __import__("flask").jsonify(S["reports"])

    @A.app.route("/fake/tts", methods=["GET", "POST"])
    def fake_tts():  # the texts the loud voice was asked to read; POST {"busy": 1} makes the first voice model busy
        if request.method == "POST":
            S["tts_busy"] = bool((request.get_json(silent=True) or {}).get("busy"))
        return __import__("flask").jsonify([list(x) for x in S.get("tts", [])])

    @A.app.get("/fake/paper-reads")
    def fake_paper_reads():
        return __import__("flask").jsonify(S.get("paper_reads", []))

    @A.app.get("/fake/gemini")
    def fake_gemini():  # the last few AI requests (without the big inline files)
        out = []
        for b in GEMINI_SEEN[-6:]:
            c = json.loads(json.dumps(b))
            for m in c.get("contents", []):
                for p_ in m.get("parts", []):
                    if p_.get("inline_data"): p_["inline_data"] = {"mime_type": p_["inline_data"].get("mime_type"), "data": "…"}
            out.append(c)
        return __import__("flask").jsonify(out)


if __name__ == "__main__":
    A.app.run(port=PORT, threaded=True)
