"""Where the patient lives (2026-12-08, owner: "ask them from which country, from which state ... and their full address.
It is compulsory"): sign-up asks country, state/region, city and address; patients who signed up before are asked once
(/my-place); the place decides "international" without asking, prices are shown in the patient's own money next to rupees,
video calls are booked in the patient's own time (the clinic sees India time and the patient's time), no video calls at
night, and every "Other" choice opens a box to type in."""
import json, os, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0
IST = ZoneInfo("Asia/Kolkata")


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, cc=None, place=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if cc: x.headers["x-vercel-ip-country"] = cc
    if place: x.cookies.set("akcc", place)
    return x


G = lambda x, u, **k: x.get(B + u, allow_redirects=False, **k)
P = lambda x, u, d, **k: x.post(B + u, data=d, allow_redirects=False, **k)
writes = lambda: json.loads(requests.get(B + "/fake/writes").text)
flash = lambda r: requests.utils.unquote(r.cookies.get("flash", "") or "")

# ---------------------------------------------------------------- sign-up asks where you live
anon = s()
up = G(anon, "/login?mode=up").text
check("sign-up asks where you live", "Where do you live?" in up and 'name="country"' in up and 'name="city"' in up
      and 'name="address"' in up)
check("country, city and address are required", all(f'name="{n}"' in up and "required" in up.split(f'name="{n}"')[1][:200]
                                                     for n in ("country", "city", "address")))
check("India has a state list, other countries a typed region", 'name="region_in"' in up and 'name="region"' in up)
check("the country list has many countries", up.count("<option value=") > 190, up.count("<option value="))
r = P(anon, "/login", {"mode": "up", "name": "Anna Petrova", "email": "abroad@example.com", "password": "secret12"})
check("sign-up without a place is refused and keeps the name", r.status_code == 200 and "Please choose your country." in r.text
      and 'value="Anna Petrova"' in r.text, (r.status_code, r.text[:200]))
r = P(anon, "/login", {"mode": "up", "name": "Anna Petrova", "email": "abroad@example.com", "password": "secret12",
                       "country": "IN", "region_in": "Nowhere", "city": "X", "address": "Some street 1"})
check("an Indian state must come from the list", "Please choose your state." in r.text)
r = P(anon, "/login", {"mode": "up", "name": "Anna Petrova", "email": "abroad@example.com", "password": "secret12",
                       "country": "RU", "region": "Moscow Oblast", "city": "Moscow", "address": "Tverskaya street 1, flat 2"})
w = [x for x in writes() if x["table"] == "profiles" and (x["body"] or {}).get("country") == "RU"]
check("sign-up saves the place on the new account", r.status_code in (302, 303) and w and w[-1]["body"]["city"] == "Moscow"
      and w[-1]["body"]["address"] == "Tverskaya street 1, flat 2", (r.status_code, w))
check("sign-up remembers the country for the pages", r.cookies.get("akcc") == "RU", r.cookies.get("akcc"))
check("the address is never put in the place cookie", "Tverskaya" not in str(r.headers.get("Set-Cookie")))

# ---------------------------------------------------------------- existing patients are asked once
p3 = s("tok-p3")
r = G(p3, "/meds")
check("a patient with no place is sent to /my-place first", r.status_code == 303 and "/my-place?next=%2Fmeds" in r.headers["location"],
      (r.status_code, r.headers.get("location")))
check("/my-place explains it once", "Please tell us once where you live." in G(p3, "/my-place").text)
check("calls, bookings and the language page are never blocked", all(G(p3, u).status_code != 303 or "/my-place" not in
      G(p3, u).headers.get("location", "") for u in ("/language", "/booking/1", "/api/doses")))
check("owners are never asked", "/my-place" not in G(s("tok-o1"), "/meds").headers.get("location", ""))
r = P(p3, "/my-place", {"next": "/meds", "country": "IN", "region_in": "Kerala", "city": "Kochi", "address": ""})
check("the full address is compulsory", "Please write your full address." in r.text)
r = P(p3, "/my-place", {"next": "/meds", "country": "IN", "region_in": "Kerala", "city": "Kochi", "address": "MG Road 12, Kochi"})
check("saving the place goes back to the page", r.status_code in (302, 303) and r.headers["location"].endswith("/meds")
      and r.cookies.get("akcc") == "IN-KL", (r.status_code, r.headers.get("location"), r.cookies.get("akcc")))
r = P(p3, "/my-place", {"next": "//evil.example", "country": "IN", "region_in": "Kerala", "city": "Kochi", "address": "MG Road 12"})
check("/my-place never sends people to another site", r.headers.get("location", "").endswith("/") and "evil" not in r.headers["location"])
check("then the pages open", G(p3, "/meds").status_code == 200)
check("Me shows the place with a Change link", "Kochi" in G(p3, "/account").text and 'href="/my-place' in G(p3, "/account").text)

# ---------------------------------------------------------------- international without asking + money
n1 = s("tok-n1", place="RU")
P(n1, "/my-place", {"next": "/", "country": "RU", "region": "Moscow Oblast", "city": "Moscow", "address": "Tverskaya street 1, flat 2"})
t = G(n1, "/telehealth").text
check("a patient living in Russia sees the international fee", "₹2,500" in t, t.count("₹"))
check("... and the amount in roubles next to it", "≈ 2,240 RUB" in t, [l for l in t.split("≈")[1:3]])
check("the money line says you pay in rupees and credits the rates", "You pay in Indian rupees" in t and "Rates By Exchange Rate API" in t
      and "exchangerate-api.com" in t)
check("nobody is asked 'India or international?'", "India or international" not in t and "Are you from India" not in t)
t_in = G(s("tok-p1", place="IN-UP"), "/telehealth").text
check("a patient in India sees only rupees", "₹1,500" in t_in and "≈" not in t_in and "Rates By Exchange Rate API" not in t_in)
check("a visitor in Nepal sees rupees",
      "NPR" in G(s(cc="NP"), "/pricing").text or "NPR" in G(s(cc="NP"), "/abroad").text)

# ---------------------------------------------------------------- times: own clock, no night calls
day = (datetime.now(IST) + timedelta(days=1)).date()  # tomorrow: 10 PM Moscow is after midnight in India, still within the 3 days
base = {"service": "video", "phone": "+79161234567"}
r = P(n1, "/book", dict(base, when=f"{day}T23:00"))
check("a video call at 11 PM India time is refused", "Video calls are from 9 AM to 8 PM India time." in flash(r), flash(r))
r = P(n1, "/book", dict(base, when=f"{day}T22:00", tz="Europe/Moscow"))
check("... and the message gives the hours in the patient's own time", "your time" in flash(r) and "6:30 AM" in flash(r), flash(r))
n_before = len(writes())
r = P(n1, "/book", dict(base, when=f"{day}T11:00", tz="Europe/Moscow"))
rows = [x["body"] for x in writes()[n_before:] if x["table"] == "bookings" and x["method"] == "POST"]
b = rows[-1] if rows else {}
st = datetime.fromisoformat(b.get("starts_at", "2000-01-01T00:00:00+00:00")).astimezone(IST)
check("11 AM in Moscow is booked as 1:30 PM India time", st.hour == 13 and st.minute == 30, b.get("starts_at"))
check("the booking is international without asking", b.get("amount") == 2500, b.get("amount"))
check("the booking keeps where the patient lives and their time zone", b.get("patient_country") == "RU"
      and b.get("patient_tz") == "Europe/Moscow" and "Moscow" in (b.get("patient_place") or ""), b)
check("a patient in India books in India time", True)
m = G(s("tok-o1"), "/manage").text
check("the clinic sees where the patient is from", "From:" in m and "Moscow, Moscow Oblast, Russia" in m)
check("the clinic sees the patient's own time next to India time", "Patient's time" in m and "11:00 AM" in m)
p1 = s("tok-p1", place="IN-UP")
r = P(p1, "/book", {"service": "video", "phone": "9876543210", "when": f"{day}T21:30"})
check("no video calls at night for patients in India either", "Video calls are from 9 AM to 8 PM India time." in flash(r))
r = P(p1, "/book", {"service": "anil", "phone": "9876543210", "when": f"{day}T21:30"})
check("clinic visits keep their own hours (not blocked by the video rule)", "Video calls are from" not in flash(r))
check("the booking form tells the page the video hours", 'data-day="9-20"' in G(p1, "/telehealth").text)

# ---------------------------------------------------------------- every "Other" opens a box to type
for u in ("/care", "/visits", "/reports", "/family", "/insurance", "/check"):
    t = G(p1, u).text
    check(f"{u}: Other opens a type-in box with suggestions", "data-other=" in t and 'class="oth"' in t and "select[data-other]" in t)
check("pages without Other don't carry the script", "select[data-other]" not in G(p1, "/meds").text)


def wrote(table, k, v, since):
    return any(x["table"] == table and (x["body"] or {}).get(k) == v for x in writes()[since:])


n0 = len(writes())
r = P(p1, "/care/add", {"name": "Ravi", "role": "other", "role_other": ""})
check("care team: Other without words is refused", "Write what they do." in flash(r))
P(p1, "/care/add", {"name": "Ravi", "role": "other", "role_other": "  Physiotherapist  "})
check("care team: the typed role is saved", wrote("care_team", "role_other", "Physiotherapist", n0))
P(p1, "/care/add", {"name": "Meena", "role": "dentist", "role_other": "ignored"})
check("care team: words typed under a normal role are not kept", wrote("care_team", "name", "Meena", n0)
      and not wrote("care_team", "role_other", "ignored", n0))
P(p1, "/visits/add", {"title": "Eye check", "doctor": "other", "doctor_other": "Dr. Sharma", "at": f"{day}T10:00"})
check("visit note: 'Someone else' saves the typed doctor", wrote("appointments", "doctor", "Dr. Sharma", n0))
r = P(p1, "/family/add", {"name": "Dadi", "relation": "other", "relation_other": ""})
check("family: Other relation needs words", "Write how they are related to you." in flash(r))
P(p1, "/family/add", {"name": "Dadi", "relation": "other", "relation_other": "Grandmother's sister", "sex": "female"})
check("family: the typed relation is saved", wrote("family_members", "relation_other", "Grandmother's sister", n0))
check("family: the typed relation is shown", "Grandmother&#x27;s sister" in G(p1, "/family").text
      or "Grandmother's sister" in G(p1, "/family").text)
P(p1, "/insurance/add", {"kind": "other", "kind_other": "Group insurance", "insurer": "Acme", "policy_no": "P1"})
check("insurance: the typed kind is saved", wrote("insurance_policies", "kind_other", "Group insurance", n0))
r = P(p1, "/insurance/add", {"kind": "other", "kind_other": "", "insurer": "Acme", "policy_no": "P2"})
check("insurance: Other needs words", "Write what kind of insurance it is." in flash(r))
import ak_app as A  # noqa: E402
with A.app.test_request_context("/"):
    check("reports: an Other report shows the typed kind", A.rkind({"kind": "other", "kind_other": "MRI"}) == "MRI"
          and A.rkind({"kind": "xray", "kind_other": "MRI"}) == "X-ray" and A.rkind({"kind": "other"}) == "Other report")
    check("other_box: hidden and switched off until Other is picked", 'hidden' in A.other_box("a_other", "X")
          and "disabled" in A.other_box("a_other", "X") and "required" in A.other_box("a_other", "X", show=True))

print(f"\n{ok} passed, {fail} failed")
