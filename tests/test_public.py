"""Improvement run 2026-12-31 2:43 AM (detail audit 19: the front page and public pages):
- The front page's "At Kapoor Clinic" section has "How to get there": address, booking days and times with "Closed on
  Sunday", and "Registered clinic RMEE2108430".
- Every page's footer links "Our doctors" and "Our clinic".
- Out-of-date lines: the international video call is with either doctor; /about no longer says "book and pay online".
- Hindi: "What is AK Healthcare?" with the Hindi brand; the Terms payment line with Hindi page names.
Improvement run 2026-12-31 10:43 AM (detail audit 20: the doctor pages):
- Link previews (Open Graph) on the front page, /doctors, /clinic and each doctor's page: the doctor's photo and real
  qualifications on a doctor's page, the app icon elsewhere; every other page keeps only the plain description.
- The doctor page's "Prescription in the app" line no longer says "doctor's notes".
Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_public as PUB, ak_slots as S  # ak_app first: it loads the others
anon, p1 = s(), s("tok-p1")
PRIVATE = ("9415232231", "9415147508", "94152 32231")

# ---------------------------------------------------------------- front page: where, when, registered
fp = anon.get(B + "/").text
sec = fp[fp.find("At Kapoor Clinic"):]
sec = sec[:sec.find("</section>")]
check("front page: 'How to get there' card inside the At Kapoor Clinic section", 'id="findus"' in sec and "<h3>How to get there</h3>" in sec, sec[:600])
check("... with the clinic's name and full address", f"<b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span>" in sec)
check("... the booking days and times, saying Closed on Sunday", S.TIMES_LINE in sec and "Closed on Sunday." in S.TIMES_LINE)
check("... and the clinic's registration number", f'<span>Registered clinic</span> <span class="mono">{A.CLINIC_REG}</span>' in sec)
check("... after the four tiles, before See the clinic and Google Maps",
      sec.find("cl-grid") < sec.find('id="findus"') < sec.find('href="/clinic">See the clinic') < sec.find("Open in Google Maps"))
check("front page shows no private phone number", not any(n in fp for n in PRIVATE))
check("front page: the international video call is with either doctor",
      "<li>International video call with Dr. Anil Kapoor or Dr. Siddharth Kapoor</li>" in fp
      and "<li>International video call with Dr. Anil Kapoor</li>" not in fp)

# ---------------------------------------------------------------- footer
for path, who in (("/", None), ("/about", None), ("/clinic", None), ("/meds", "tok-p1")):
    t = (p1 if who else anon).get(B + path).text
    foot = t[t.find('<footer class="foot">'):]
    check(f"footer of {path}: Our doctors and Our clinic after About us",
          '<a href="/about">About us</a><a href="/doctors">Our doctors</a><a href="/clinic">Our clinic</a><a href="/pricing">Pricing</a>' in foot, foot[:400])
check("footer links open", anon.get(B + "/doctors").status_code == 200 and anon.get(B + "/clinic").status_code == 200)

# ---------------------------------------------------------------- /about
ab = anon.get(B + "/about").text
check("/about: 'book clinic visits and video calls with our doctors'", "and book clinic visits and video calls with our doctors." in ab)
check("/about no longer says 'book and pay ... online'", "book and pay for doctor appointments" not in ab)

# ---------------------------------------------------------------- link previews (audit 20)
def meta(html):
    head = html[:html.find("</head>")]
    return dict(re.findall(r'<meta (?:name|property)="([a-z:_]+)" content="([^"]*)"', head)), head
for path, img in (("/doctors/anil", "/photos/anil.jpg"), ("/doctors/sid", "/photos/sid.jpg"), ("/doctors", "/icon-512.png"),
                  ("/clinic", "/icon-512.png"), ("/", "/icon-512.png")):
    m, head = meta(anon.get(B + path).text)
    url = "https://akhealthcare.site" + ("" if path == "/" else path)
    check(f"{path}: link preview with title, description, address and picture",
          all(m.get(k) for k in ("og:title", "og:description", "og:image", "og:url")) and m.get("og:url") == url
          and m["og:image"].startswith("https://akhealthcare.site" + img) and m.get("twitter:card") == "summary", m)
    check(f"{path}: one description, the same as the preview's", head.count('name="description"') == 1 and m["description"] == m["og:description"])
    check(f"{path}: no private number in the preview", not any(x in head for x in PRIVATE))
    check(f"{path}: the address sits once as canonical", head.count('rel="canonical"') == 1 and f'href="{url}"' in head)
m, _ = meta(anon.get(B + "/doctors/anil").text)
check("Dr. Anil's preview: his name, the clinic and booking", m["og:title"] == "Dr. Anil Kapoor · AK Healthcare"
      and "Kapoor Clinic, Palia Kalan" in m["og:description"] and "book" in m["og:description"], m)
m, _ = meta(anon.get(B + "/doctors/sid").text)
check("Dr. Siddharth's preview says dentist (no profile filled in the test copy)", m["og:description"].startswith("Dr. Siddharth Kapoor, dentist."), m)
import ak_doctors as D
old_rows = dict(D._CACHE["rows"]); D._CACHE.update(t=9e18, rows={"anil": {"doctor": "anil", "qualifications": "MBBS, MD (Medicine), Lucknow"}})
with A.app.test_request_context("/doctors/anil"):
    got = PUB.head_meta()
D._CACHE.update(t=0.0, rows=old_rows)
check("with a filled profile the preview uses the real qualifications", "Dr. Anil Kapoor, MBBS, MD (Medicine), Lucknow. Video call" in got, got)
for path, who in (("/about", None), ("/meds", "tok-p1"), ("/booking/1", "tok-p1"), ("/doctors/zzz", None)):
    m, head = meta(s(who).get(B + path).text)
    check(f"{path}: no link preview, the plain description only", "og:title" not in m and m.get("description") == PUB.DESC
          and "canonical" not in head, m)
with A.app.test_request_context("/doctors/anil/edit"):
    check("the doctor's edit page gets no preview", "og:" not in PUB.head_meta())
dp = anon.get(B + "/doctors/anil").text
check("doctor page: 'Your prescription in the app', medicines go into My medicines",
      "<b>Your prescription in the app</b><small>Its medicines go into My medicines by themselves, with a reminder for each dose.</small>" in dp)
check("doctor page no longer says 'The doctor's notes'", "The doctor's notes and medicines" not in dp)

# ---------------------------------------------------------------- Hindi
hi = json.loads(A.hi_json())
miss = [en for en, _ in PUB.HI_PAIRS if H._hash(en) not in hi]
check("every new English line has Hindi", not miss, miss)
check("'What is AK Healthcare?' uses the Hindi brand", hi.get(H._hash("What is AK Healthcare?")) == "एके हेल्थकेयर क्या है?")
TERMS = [en for en, _ in __import__("ak_paylater").HI_PAIRS if en.startswith("Fees are shown before you book")][0]
terms = hi.get(H._hash(TERMS), "")
check("Terms payment line: Hindi page names, no English left", "प्राइसिंग पेज" in terms and "फ़ीडबैक पेज" in terms
      and "रिफ़ंड और कैंसिलेशन पॉलिसी" in terms and not re.search(r"Pricing|Refund|Feedback", terms), terms)
check("the Terms page really shows that English line", TERMS in anon.get(B + "/terms").text)
for en in ("Registered clinic", "How to get there", "Our doctors", "Our clinic"):
    check(f"Hindi for '{en}'", re.search(r"[\u0900-\u097F]", hi.get(H._hash(en), "")) is not None, hi.get(H._hash(en)))
env = dict(os.environ, HI_PAGES=json.dumps([["/", ""], ["/about", ""], ["/terms", ""], ["/clinic", ""], ["/doctors/anil", ""], ["/doctors/sid", "tok-p1"]]))
out = subprocess.run(["node", os.path.join(HERE, "hindi17_pw.js")], env=env, capture_output=True, text=True, timeout=180).stdout
n = 0
for line in out.splitlines():
    try: page, res = json.loads(line)
    except ValueError: continue
    n += 1
    left = [x for x in res["text"] if not re.match(r"^(Kapoor Clinic|Dr\. .*)$", x)] + res["attr"]
    check(f"Hindi: no English left on {page}", not left, left)
check("the Hindi scan ran on 6 pages", n == 6, out[-300:])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
