"""An owner who is not one of the two doctors (like Dr. Anant Kapoor and Chandni Kapoor since 2026-12-07)."""
import re, requests
B = "http://localhost:5056"; ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x
o4, p1 = s("tok-o4"), s("tok-p1")
G = lambda x, u: x.get(B + u, allow_redirects=False)
home = G(o4, "/").text
check("home has the Clinic list", "Bookings list" in home and 'href="/dose"' in home and 'href="/recordings"' in home and 'href="/refs"' in home)
check("reads patient chats and AI checks (owner's rule 2026-12-07)", 'href="/chat"' in home and 'href="/checks"' in home)
for u in ("/manage", "/dose", "/recordings", "/refs", "/rx-pairs", "/security", "/membership/settings", "/doctors", "/articles", "/chat", "/checks"):
    r = G(o4, u)
    check(f"opens {u}", r.status_code in (200, 302, 303) and "Something went wrong" not in r.text, (r.status_code, r.text[:200]))
r = G(o4, "/notes/1/write")
check("prescriptions: an owner who is not a doctor writes in the booked doctor's name (owner 2026-12-27)",
      r.status_code == 200 and "<span>You are writing for</span> Dr." in r.text, r.status_code)
r = G(o4, "/articles/new")
check("articles: cannot write (not a doctor)", r.status_code in (302, 303), r.status_code)
check("patient still has no clinic tools", 'href="/dose"' not in G(p1, "/").text and G(p1, "/dose").status_code in (302, 303))
print(f"\n{ok} passed, {fail} failed")
