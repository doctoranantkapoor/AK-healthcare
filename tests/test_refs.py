"""Medical reference sites (owners) and trusted reading card (articles)."""
import re, requests
from himiss2_base import P, sess, B, d, h
ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
o1, p1, anon = sess("tok-o1"), sess("tok-p1"), requests.Session()
r = o1.get(B + "/refs"); t = r.text
check("owner opens /refs", r.status_code == 200 and "Medical reference sites" in t and "Search PubMed" in t, r.status_code)
for u in ("https://www.uptodate.com", "https://www.openevidence.com", "https://pubmed.ncbi.nlm.nih.gov", "https://www.cochranelibrary.com",
          "https://www.drugs.com/drug_interactions.html", "https://www.mohfw.gov.in"):
    check("link " + u, f'target="_blank" rel="noopener" href="{u}"' in t)
check("pubmed form", 'action="https://pubmed.ncbi.nlm.nih.gov/"' in t and 'name="term"' in t)
check("home tab lit", re.search(r'class="[^"]*\bon\b[^"]*"[^>]*href="/"|href="/"[^>]*aria-current', t) is not None or 'aria-current="page"' in t)
r = p1.get(B + "/refs", allow_redirects=False)
check("patient sent away", r.status_code in (302, 303) and r.headers["Location"].endswith("/"), (r.status_code, r.headers.get("Location")))
check("signed-out sent to login", anon.get(B + "/refs", allow_redirects=False).status_code in (302, 303))
check("clinic list row (owner)", 'href="/refs"' in o1.get(B + "/").text)
check("no row for patient", 'href="/refs"' not in p1.get(B + "/").text)
for who, s in (("anon", anon), ("patient", p1), ("owner", o1)):
    t = s.get(B + "/articles").text
    check(f"trusted reading on /articles ({who})", "More trusted reading" in t and "https://medlineplus.gov" in t and "drugs.com" not in t.lower())
# Hindi
for s in (o1, p1): s.get(B + "/lang/hi")
miss = set()
for s, u in ((o1, "/refs"), (p1, "/articles"), (o1, "/")):
    pp = P(); pp.feed(s.get(B + u).text)
    for x in pp.out:
        if h(x) not in d: miss.add((u, x))
print(sorted(miss))
print(f"\n{ok} passed, {fail} failed")
