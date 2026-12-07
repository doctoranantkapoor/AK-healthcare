"""The organized layout (owner's request 2026-12-07 "very organized, professional"): grouped hubs, Me page and Clinic
list, the clinic dashboard's summary strip, and folded older readings."""
import re, requests
B = "http://localhost:5056"; ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x
G = lambda x, u: x.get(B + u, allow_redirects=False).text
p1, o1, s1 = s("tok-p1"), s("tok-o1"), s("tok-s1")

h = G(p1, "/health")
check("My health: jump chips to every group", all(f'href="#{i}"' in h for i in ("every", "body", "wrong", "check", "records")))
check("My health: every group has its anchor", all(f"id={i}" in h for i in ("every", "body", "wrong", "check", "records")))
check("My health: 'Body and mind' group holds check-in, sleep, walking, breathing, periods",
      all(u in h.split("id=body")[1].split("id=wrong")[0] for u in ('"/pulse"', '"/sleep"', '"/move"', '"/breathe"', '"/cycle"')))
check("My health: nothing lost (26 rows)", h.count('class="mrow"') == 26, h.count('class="mrow"'))

a = G(p1, "/account")
order = [a.find(f'<div class="hsec">{t}</div>') for t in ("My account", "My records", "Settings", "Help and privacy", "My details")]
check("Me: five groups in order", all(i > 0 for i in order) and order == sorted(order), order)
check("Me: patient has no clinic settings", "Fingerprint lock" not in a and "/membership/settings" not in a)
ao = G(o1, "/account")
check("Me (owner): fingerprint lock sits under Settings", ao.find("Fingerprint lock") > ao.find('<div class="hsec">Settings</div>') > 0)

ho = G(o1, "/")
grp = [ho.find(f'<div class="hsec">{t}</div>') for t in ("Clinic · Patients", "Clinic · Doctor tools", "Clinic · Settings")]
check("owner home: Clinic list in three groups", all(i > 0 for i in grp) and grp == sorted(grp), grp)
pat = ho[grp[0]:grp[1]]; tools = ho[grp[1]:grp[2]]
check("owner home: patients group = bookings, chats, checks, recordings",
      all(u in pat for u in ('"/manage"', '"/chat"', '"/checks"', '"/recordings"')) and '"/dose"' not in pat)
check("owner home: doctor tools = dose, medicine pairs, references, articles, profiles",
      all(u in tools for u in ('"/dose"', '"/rx-pairs"', '"/refs"', '"/articles"', '"/doctors"')))
hs = G(s1, "/")
check("reception home: one Clinic group with only the bookings", '<div class="hsec">Clinic</div>' in hs and '"/manage"' in hs and '"/dose"' not in hs and "Clinic · " not in hs)

m = G(o1, "/manage")
check("dashboard: summary strip with 4 tiles", len(re.findall(r'class="mstat( hot)?"', m)) == 4, re.findall(r'class="mstat[^"]*"', m))
check("dashboard: tiles jump to their groups", all(f'id="{i}"' in m for i in ("m-confirm", "m-waiting", "m-upcoming", "m-past")))
check("dashboard: past bookings folded", re.search(r'<details class="card" id="m-past">', m) is not None)
check("dashboard: no old 'two owner accounts' line or emoji buttons", "two owner" not in m and "💊 Child dose calculator" not in m and "💬 Patient chats" not in m)
check("dashboard: 'No UPI reference' only where a UPI payment waits", m.count("No UPI reference entered yet") <= m.count("Confirm payment received"))
check("recordings: owner wording", "two owner" not in G(o1, "/recordings"))

v = G(p1, "/vitals")
recent = v.split("Recent readings")[1].split("Connect a device")[0]
check("readings: newest 5 shown, older folded", "Show older readings" in recent and recent.split("<details")[0].count('class="item"') == 5)
print(f"\n{ok} passed, {fail} failed")
