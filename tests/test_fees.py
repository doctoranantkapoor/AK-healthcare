"""New fees and the doctors' photos (owner 2026-12-13).
Fees: Dr. Anil Kapoor video call ₹1,500, clinic ₹1,000; Dr. Siddharth Kapoor video call ₹500 (new), clinic ₹250;
a video call from outside India stays ₹2,500 with either doctor. The server picks the fee, never the patient; the
database (bookings_insert_guard) refuses any other fee on a new booking. Photos: public/photos/anil.jpg and sid.jpg."""
import io, json, os, re, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app, ak_home, ak_doctors  # noqa: E402
B = "http://localhost:5056"; ok = fail = 0
IST = ZoneInfo("Asia/Kolkata")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
text = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))

# ---------------------------------------------------------------- the fee list
S = ak_app.SERVICES
fees = {k: v[3] for k, v in S.items()}
check("Dr. Anil video ₹1,500, clinic ₹1,000", fees["video"] == 1500 and fees["anil"] == 1000, fees)
check("Dr. Siddharth video ₹500, clinic ₹250", fees["video_sid"] == 500 and fees["sid"] == 250, fees)
check("outside India ₹2,500 with either doctor", fees["video_intl"] == fees["video_sid_intl"] == ak_app.INTL_FEE == 2500, fees)
check("each video service is with the right doctor", S["video_sid"][1] == S["video_sid_intl"][1] == "Dr. Siddharth Kapoor"
      and S["video"][1] == S["video_intl"][1] == "Dr. Anil Kapoor")
sql = open(os.path.join(ROOT, "supabase/migrations/20261213150000_new_fees.sql")).read()
guard = sql.split("raise exception")[0]
check("the database rule has the same fees", all(str(a) in guard for a in fees.values())
      and "'Dr. Siddharth Kapoor' and new.amount in (500, 2500)" in guard and "'Dr. Anil Kapoor' and new.amount in (1500, 2500)" in guard)
check("old fees stay valid only for old rows (row check, not the insert rule)", "1200" not in guard and "900" not in guard
      and "1200" in sql.split("bookings_amount_check check")[1] and "900" in sql.split("bookings_amount_check check")[1])
qr_ok = all(n in ak_app.PAY_QR and ak_app.PAY_QR[n][0] == a and f"am={a}.00" in ak_app.PAY_QR[n][1]
            for k, (_, _, _, a, n) in S.items() if "intl" not in k)
check("every fee in India has a UPI QR with that amount", qr_ok, {n: v[0] for n, v in ak_app.PAY_QR.items()})
check("no old fee anywhere in the QR codes", not any(v[0] in (1200, 900) for v in ak_app.PAY_QR.values()))

# ---------------------------------------------------------------- what patients see
anon = s()
pr = text(G(anon, "/pricing").text)
check("/pricing lists the new fees", all(f in pr for f in ("₹1,500", "₹1,000", "₹500", "₹250", "₹2,500")), pr[:600])
check("/pricing has no old fee", "₹1,200" not in pr and "₹900" not in pr)
check("/pricing lists a video call with Dr. Siddharth", "Video call with Dr. Siddharth Kapoor" in pr)
front = text(G(anon, "/").text)
check("front page: Dr. Siddharth ₹250 clinic and ₹500 video", "₹250" in front and "₹500" in front and "₹1,500" in front, front[:400])
ds = G(anon, "/doctors/sid").text
check("Dr. Siddharth's page offers a video call", 'href="/telehealth?doc=sid"' in ds and "₹500" in ds and "₹250" in ds)

p1 = s("tok-p1", place="IN-UP")
th = G(p1, "/telehealth").text
check("video call page: choose the doctor", 'class="docpick"' in th and 'href="/telehealth?doc=sid"' in th and "Dr. Siddharth Kapoor" in th)
check("... Dr. Anil first, ₹1,500", 'name="service" value="video"' in th and "₹1,500" in th and "Video call with a doctor" in th
      and "Video call with Dr. Anil Kapoor" in G(p1, "/telehealth?doc=anil").text)  # header names the doctor once chosen (2026-12-21)
ts = G(p1, "/telehealth?doc=sid").text
check("... Dr. Siddharth, ₹500", 'name="service" value="video_sid"' in ts and "Video call with Dr. Siddharth Kapoor" in ts
      and '<div class="big">₹500</div>' in ts, re.findall(r'class="big">[^<]+', ts))
check("... the chosen doctor is marked", re.search(r'href="/telehealth\?doc=sid" aria-current=page', ts) is not None)
vis = text(G(p1, "/visits").text)
check("/visits Fees card: both doctors, new fees", "Dr. Siddharth Kapoor" in vis and "₹250" in vis and "₹500" in vis and "₹1,500" in vis
      and "₹1,200" not in vis, vis[vis.find("Fees"):vis.find("Fees") + 300])

# ---------------------------------------------------------------- the server picks the fee
day = (datetime.now(IST) + timedelta(days=2)).date()


def book(sess, service, phone="9876543210"):
    n0 = len(writes())
    r = P(sess, "/book", {"ok": "1", "service": service, "phone": phone, "when": f"{day}T11:00"})  # one of the 10 times (owner 2026-12-14)
    rows = [x["body"] for x in writes()[n0:] if x["table"] == "bookings" and x["method"] == "POST"]
    return r, (rows[-1] if rows else {})


r, b = book(p1, "video_sid")
check("video call with Dr. Siddharth: ₹500", b.get("amount") == 500 and b.get("doctor") == "Dr. Siddharth Kapoor"
      and b.get("kind") == "video" and b.get("room"), b)
check("... goes to the booking page", "/booking/" in r.headers.get("Location", ""), r.headers.get("Location"))
bid = r.headers.get("Location", "/0").rsplit("/", 1)[1]
bp = text(G(p1, f"/booking/{bid}").text)
check("... the booking page says Dr. Siddharth, video call, ₹500", "Dr. Siddharth Kapoor" in bp and "Video call" in bp and "₹500" in bp, bp[:400])
r, b = book(p1, "video")
check("video call with Dr. Anil: ₹1,500", b.get("amount") == 1500 and b.get("doctor") == "Dr. Anil Kapoor", b)
r, b = book(p1, "sid")
check("clinic visit with Dr. Siddharth: ₹250", b.get("amount") == 250 and b.get("kind") == "appointment", b)
r, b = book(p1, "anil")
check("clinic visit with Dr. Anil: ₹1,000", b.get("amount") == 1000, b)
r, b = book(p1, "video_sid", phone="+447911123456")
check("Dr. Siddharth from a foreign number: ₹2,500", b.get("amount") == 2500 and b.get("doctor") == "Dr. Siddharth Kapoor", b)
r, b = book(p1, "video_intl")
check("a patient in India can't pick the international price", b.get("amount") == 1500, b)
r, b = book(s("tok-p1", cc="US", place="US-CA"), "video_sid_intl")
check("abroad: Dr. Siddharth international ₹2,500", b.get("amount") == 2500, b)
r, b = book(s("tok-p1", cc="US", place="US-CA"), "video_sid")
check("abroad: asking for ₹500 still gives ₹2,500", b.get("amount") == 2500, b)
r = P(p1, "/book", {"service": "video_sid", "phone": "9876543210", "when": f"{day}T22:00"})
check("no night video calls with Dr. Siddharth either (only the 10 times)", "tap a free time" in flash(r), flash(r))

# ---------------------------------------------------------------- photos
check("both photos are switched on", ak_doctors.PHOTOS == {"anil", "sid"})
for k in ("anil", "sid"):
    f = os.path.join(ROOT, "public", "photos", f"{k}.jpg")
    check(f"public/photos/{k}.jpg exists", os.path.isfile(f))
    try:
        from PIL import Image
        w, h = Image.open(f).size
        check(f"{k}.jpg is square, about 400-600 px", w == h and 400 <= w <= 600, (w, h))
    except ImportError:
        pass
    r = G(anon, f"/photos/{k}.jpg")
    check(f"/photos/{k}.jpg is served (local runs)", r.status_code == 200 and r.headers.get("content-type", "").startswith("image/jpeg"))
check("/photos only serves the two photos", G(anon, "/photos/x.jpg").status_code == 404 and G(anon, "/photos/..%2Fak_app.py").status_code == 404)
dl = G(anon, "/doctors").text
check("doctor list shows both photos", f'src="/photos/anil.jpg?v={ak_doctors.PHOTO_V}"' in dl and f'src="/photos/sid.jpg?v={ak_doctors.PHOTO_V}"' in dl)
check("... no initials circles left there", '<span class="dav" aria-hidden="true">AK</span>' not in dl and '<span class="dav" aria-hidden="true">SK</span>' not in dl)
check("front page shows the photos", "/photos/anil.jpg" in G(anon, "/").text and "/photos/sid.jpg" in G(anon, "/").text)
check("video call page shows the photo", "/photos/sid.jpg" in ts)
check("Doctor hub shows the photos", "/photos/anil.jpg" in G(p1, "/doctor").text)

# ---------------------------------------------------------------- Hindi
x = requests.Session(); x.cookies.set("akl", "hi")
d = x.get(B + "/i18n/hi.json?v=1").json()
for en in ("Video call with Dr. Siddharth Kapoor", "International video call with Dr. Siddharth Kapoor", "Video call from outside India:",
           "Book another video call", "with Dr. Anil Kapoor or with Dr. Siddharth Kapoor (dentist)."):
    check(f"Hindi for {en!r}", bool(d.get(ak_home._hash(en))), en)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
