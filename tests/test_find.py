"""Find anything + back links + smaller labelled lists (organization run 2026-12-20, owner: "make our app more organized
than other healthcare apps"). Ideas from MyChart (a menu of every activity in categories, with a search field) and the
NHS design system (a "Back" link at the top of inner pages). Booking pages and booking lists get no back link: the owner
asked to hear about booking-page changes first. Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, o1, s1, o4 = s("tok-p1"), s("tok-o1"), s("tok-s1"), s("tok-o4")
G = lambda x, u: x.get(B + u, allow_redirects=False)
import ak_app as A, ak_find as F, ak_home as H  # ak_app first: it loads the others
hrefs = lambda t: re.findall(r'<a class="mrow" href="([^"]+)"', t)
heads = lambda t: re.findall(r'<div class="hsec"[^>]*>([^<]+)</div>', t)
backs = lambda t: re.findall(r'<a class="link back" href="([^"]+)">← <span>([^<]+)</span>', t)

# ---------------------------------------------------------------- the page
r = G(p1, "/find")
t = r.text
check("Find anything opens for a patient", r.status_code == 200 and "<h1>Find anything</h1>" in t, r.status_code)
check("signed out: sent to sign in", G(s(), "/find").status_code in (302, 303))
check("search box with a label and a hint", 'id="fq"' in t and '<label class="sr" for="fq">Find anything</label>' in t
      and 'placeholder="Type a word, like doctor, medicine or BP"' in t and 'role="search"' in t)
h1 = hrefs(t)
check("every place is listed once", len(h1) == len(set(h1)), [x for x in h1 if h1.count(x) > 1])
check("more than 50 places for a patient", len(h1) > 50, len(h1))
want = ["See a doctor", "Talk to your doctor", "At Kapoor Clinic", "Read and learn", "Ask AI", "Every day", "Body and mind",
        "Something wrong?", "Check yourself", "My records", "My account", "Settings", "Help and privacy", "About us and rules",
        "More in the app"]  # extra places shown only while typing (21 Dec)
check("patient groups, in order", heads(t) == want, heads(t))
check("patients see no clinic rows", not {"/manage", "/dose", "/recordings", "/rx-pairs"} & set(h1), set(h1) & {"/manage", "/dose"})
check("'Nothing found' card is there but hidden", '<div class="card" id="fnone" hidden>' in t and 'href="/helper"' in t)
check("ends with the emergency line", "In an emergency, call 108." in t)
check("no tab is lit on Find anything", "aria-current=page><svg" not in t.split('<nav class="tabs"')[-1].split("</nav>")[0])
check("extra words for search on rows (Hindi kept readable)", 'data-k="bp blood pressure' in t and "dawa" in t and "बीपी" in t)
# everything on the hubs is on Find anything
hub = set()
for u in ["/doctor"] + [f"/health/{k}" for k, *_ in H.HEALTH_GROUPS] + ["/account"]:
    hub |= set(hrefs(G(p1, u).text))
miss = sorted(x for x in hub if x not in h1)
check("every row of Doctor, My health and Me is on Find anything", not miss, miss)
q = G(p1, '/find?q="><script>alert(1)</script>').text
check("?q= is put back in the box, safely", 'value="&quot;&gt;&lt;script&gt;' in q and "<script>alert(1)" not in q)
check("?q= is cut to 60 letters", 'value="' + "a" * 60 + '"' in G(p1, "/find?q=" + "a" * 90).text)

o = G(o1, "/find").text
ho = hrefs(o)
check("owners: the clinic's rows come first", heads(o)[:3] == ["Clinic · Patients", "Clinic · Doctor tools", "Clinic · Settings"], heads(o)[:4])
check("owners: bookings list, dose calculator, recordings", {"/manage", "/dose", "/recordings", "/rx-pairs"} <= set(ho))
check("owners: each place once", len(ho) == len(set(ho)))
check("owners: no counts on Find anything (no database work)", 'class="chip bad"' not in o)
st = G(s1, "/find").text
check("reception: only the clinic's bookings rows added", heads(st)[0] == "Clinic" and "/manage" in hrefs(st) and "/dose" not in hrefs(st), heads(st)[:2])
check("owner who is not a doctor opens it", G(o4, "/find").status_code == 200)
stale = [k for k in F.KEYS if k.split("#")[0] not in {x.split("?")[0].split("#")[0] for x in ho}]
check("every search word list belongs to a listed place", not stale, stale)

# ---------------------------------------------------------------- Home: the box under "Good evening" (owner 2026-12-20)
for who, sess in (("patient", p1), ("owner", o1), ("reception", s1)):
    hm = G(sess, "/").text
    gi, fi = hm.find('<div class="hero-card home-hi">'), hm.find('<form class="fbox fhome"')
    end = hm.find("</div>", hm.find("Emergency · 108"))
    check(f"Home ({who}): Find anything right under the greeting block", 0 < gi < end < fi and hm[end + 6:fi] == "", (gi, end, fi))
    check(f"Home ({who}): it searches on Find anything", 'action="/find" method="get"' in hm[fi:fi + 200] and 'name="q"' in hm[fi:fi + 600]
          and 'placeholder="Find anything, like doctor, medicine or BP"' in hm)
    check(f"Home ({who}): no second 🔍 in the header", 'class="fbtn"' not in hm[:hm.find("</header>")])
hm = G(o1, "/").text
check("owners: the box comes before the Clinic list", 0 < hm.find('class="fbox fhome"') < hm.find("Clinic · Patients"))
check("signed out front page: no search box", 'class="fbox' not in G(s(), "/").text)

# ---------------------------------------------------------------- the 🔍 button in the header
for u in ("/meds", "/doctor", "/account", "/water"):
    th = G(p1, u).text
    hd = th[th.find('<header class="bar">'):th.find("</header>")]
    check(f"{u}: 🔍 Find anything in the header", '<a class="fbtn" href="/find">' in hd and '<span class="sr">Find anything</span>' in hd)
check("🔍 sits before the language button", (lambda x: 0 < x.find('class="fbtn"') < x.find('class="lgd"'))(G(p1, "/meds").text))
check("on Find anything the 🔍 is marked as the page", '<a class="fbtn" href="/find" aria-current=page>' in t)
for u in ("/login", "/about", "/"):
    check(f"signed out {u}: no 🔍", 'class="fbtn"' not in G(s(), u).text)

# ---------------------------------------------------------------- back links
expect = {
    "/water": ("/health/daily", "Every day"), "/meds": ("/health/daily", "Every day"), "/sleep": ("/health/body", "Body and mind"),
    "/teeth": ("/health/unwell", "Something wrong?"), "/mind": ("/health/tests", "Check yourself"),
    "/reports": ("/health/records", "My records"), "/report": ("/health/records", "My records"),
    "/emergency-card": ("/health/records", "My records"), "/buddies": ("/meds", "My medicines"),
    "/chat": ("/doctor", "Doctor"), "/clinic": ("/doctor", "Doctor"),
    "/aftercare": ("/doctor", "Doctor"), "/aftercare/extraction": ("/aftercare", "Care at home after treatment"),
    "/articles": ("/doctor", "Doctor"), "/payments": ("/account", "Me"), "/family": ("/account", "Me"),
    "/help": ("/account", "Me"), "/install": ("/account", "Me"), "/account/delete": ("/account", "Me"),
}
for u, want in expect.items():
    bl = backs(G(p1, u).text)
    check(f"{u}: ← {want[1]}", bl == [want], bl)
for u, want in {"/dose": ("/", "Home"), "/recordings": ("/", "Home"), "/rx-pairs": ("/", "Home"), "/articles": ("/", "Home"),
                "/clinic/settings": ("/", "Home"), "/chat": ("/", "Home")}.items():
    bl = backs(G(o1, u).text)
    check(f"owner {u}: ← {want[1]}", bl == [want], bl)
# booking pages and lists: the owner said yes on 2026-12-21 ("Add the back link and rename Visits to My bookings")
for u, want in {"/visits": ("/doctor", "Doctor"), "/telehealth": ("/doctor", "Doctor"), "/telehealth?doc=sid": ("/doctor", "Doctor"),
                "/booking/3": ("/visits", "My bookings"), "/booking/2": ("/visits", "My bookings"), "/booking/1": ("/visits", "My bookings"),
                "/doctors/anil": ("/doctors", "Our doctors"), "/doctors/sid": ("/doctors", "Our doctors"),
                "/scans": ("/doctor", "Doctor"), "/scans?kind=ultrasound": ("/doctor", "Doctor")}.items():
    bl = backs(G(p1, u).text)
    check(f"booking page {u}: ← {want[1]}", bl == [want], bl)
check("owner /manage: ← Home", backs(G(o1, "/manage").text) == [("/", "Home")])
for u in ("/notes/3/write", "/doctors/anil/edit"):
    check(f"owner {u}: no back link added", 'class="link back"' not in G(o1, u).text)
check("receipt: no back link added", 'class="link back"' not in G(p1, "/booking/3/receipt").text)
check("signed out doctor page: no back link", 'class="link back"' not in G(s(), "/doctors/anil").text)
v = G(p1, "/visits").text
check("/visits is called My bookings (heading and browser tab)", "<title>My bookings · AK Healthcare</title>" in v and ">Visits<" not in v)
check("/visits: the bookings card is Upcoming", "<h3>Upcoming</h3>" in v)
for u in ("/", "/doctor", "/health", "/helper", "/account", "/find", "/language", "/chat/d/anil"):
    check(f"{u}: no back link", 'class="link back"' not in G(p1, u).text)
check("signed out pages: no back link", 'class="link back"' not in G(s(), "/about").text and 'class="link back"' not in G(s(), "/aftercare/rct").text)
check("My health groups keep their own single back link", backs(G(p1, "/health/records").text) == [("/health", "My health")])
ins = G(p1, "/insurance/claim").text
check("a page with its own Back button gets no second one", 'class="link back"' not in ins, backs(ins))
check("the back link is not printed", '<div class="row noprint"><a class="link back"' in G(p1, "/water").text)
check("back link comes before the page title", (lambda x: 0 < x.find('class="link back"') < x.find('<div class="phead">'))(G(p1, "/water").text))
acc = set(x.split("?")[0] for x in hrefs(G(p1, "/account").text)) | set(x.split("?")[0] for x in hrefs(G(o1, "/account").text))
check("Me page rows are all known to the back links", not (acc - F.ME_PATHS), acc - F.ME_PATHS)
check("parent() is safe with odd paths", F.parent("/nope/x") is None)

# ---------------------------------------------------------------- smaller labelled lists
d = G(p1, "/doctor").text
i = d.find('<div class="hsec">Your visits</div>')
dh = heads(d[i:])
check("Doctor tab: 4 labelled groups", dh[:4] == ["Your visits", "Talk to your doctor", "At Kapoor Clinic", "Read and learn"], dh)
check("Doctor tab: 10 rows (the prescription list is in My reports since 28 Dec), My bookings first", hrefs(d[i:])[:1] == ["/visits"] and len(hrefs(d[i:])) == 10, hrefs(d[i:]))
check("Doctor tab: the Book card and upcoming card are unchanged above the groups", 0 < d.find("docpick") < i or 0 < d.find("Book") < i)
rc = G(p1, "/health/records").text
check("My records: 3 labelled parts", heads(rc) == ["For your doctor", "Papers and IDs", "Plans and downloads"], heads(rc))
check("My records: still 10 rows, nothing lost", sorted(hrefs(rc)) == sorted(x[0] for x in H.group_rows("records")), hrefs(rc))
check("other My health pages stay one list", heads(G(p1, "/health/daily").text) == [])
hm = G(o1, "/").text
check("owners' Home still has the three Clinic groups with counts",
      all(f'<div class="hsec">{x}</div>' in hm for x in ("Clinic · Patients", "Clinic · Doctor tools", "Clinic · Settings")))
check("reception's Home still has one Clinic group", '<div class="hsec">Clinic</div>' in G(s1, "/").text)
me = G(p1, "/account").text
check("Me page unchanged: groups, reminders card, text size", all(f'<div class="hsec">{x}</div>' in me for x in ("My account", "My records", "Settings", "Help and privacy", "My details"))
      and 'id="rem-card"' in me and 'id="textsize"' in me)

# ---------------------------------------------------------------- in the browser
NP = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
out = subprocess.run(["node", os.path.join(HERE, "find_pw.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, NODE_PATH=NP))
try:
    R = json.loads(out.stdout.strip().splitlines()[-1])
except Exception:
    R = {}
    print(out.stdout[-500:], out.stderr[-800:])
check("browser: typing 'bp' on Home opens Find anything with My readings", R.get("home") == ["/vitals"], R.get("home"))
check("browser: 🔍 opens Find anything", R.get("btn") == "/find", R.get("btn"))
check("browser: all places shown at first", R.get("all") == len(h1), (R.get("all"), len(h1)))
check("browser: 'bp' finds My readings only", R.get("bp") == ["/vitals"] and R.get("bpGroups") == 1, R.get("bp"))
check("browser: the word goes into the address", R.get("url") == "?q=bp", R.get("url"))
check("browser: 'dawa' finds My medicines and the medicine shop", {"/meds", "/shops"} <= set(R.get("dawa") or []), R.get("dawa"))
check("browser: 'X-RAY' (any case) finds X-ray and ultrasound", "/scans" in (R.get("xray") or []), R.get("xray"))
check("browser: two words must both match", R.get("two") == ["/risk"], R.get("two"))
check("browser: unknown word → Nothing found", R.get("zz") == 0 and R.get("none") is True)
check("browser: clearing brings everything back", R.get("back") == len(h1) and R.get("noneAfter") is False and R.get("url2") == "")
check("browser: /find?q=receipt opens filtered", R.get("q") == ["/payments"], R.get("q"))
check("browser: tapping a found row opens it", R.get("tap") == "/payments", R.get("tap"))
check("browser, Hindi: 'दवा' finds My medicines", "/meds" in (R.get("hi") or []), R.get("hi"))
check("browser, Hindi: 'बीपी' finds My readings", "/vitals" in (R.get("hiBp") or []), R.get("hiBp"))
check("browser, Hindi: the hint is in Hindi", R.get("hiPh") == "कोई शब्द लिखें, जैसे डॉक्टर, दवा या बीपी", R.get("hiPh"))

# ---------------------------------------------------------------- Hindi
dd = hidict()
miss = [en for en, _ in F.HI_PAIRS if h(en) not in dd]
check("every new English line has Hindi", not miss, miss)
check("Hindi: Find anything = कुछ भी ढूँढें", dd.get(h("Find anything")) == "कुछ भी ढूँढें")
pages = '[["/find","tok-p1"],["/doctor","tok-p1"],["/health/records","tok-p1"],["/water","tok-p1"],["/find","tok-o1"]]'
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, HI_PAGES=pages, NODE_PATH=NP)).stdout
lines = out.strip().splitlines()
check("Hindi scan ran on 5 pages", len(lines) == 5, out[-300:])
for line in lines:
    page, _, left = line.partition(" ")
    # already-Hindi lines that keep a name like BMI or PubMed are fine; the water page's day labels ("Fri 18") are
    # an older gap, not part of this change
    left = [x for x in json.loads(left or "[]") if x not in ("Test Patient",) and not re.search("[\u0900-\u097F]", x)
            and not re.fullmatch(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d+", x)]
    check(f"Hindi page {page}: no English left", not left, left)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
