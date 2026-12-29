"""New passwords only need 6 characters (owner's decision 2026-12-07: the capital/small letter, number and symbol list
was removed). Checks sign-up, the emailed reset page and the "same password" message."""
import requests
B = "http://localhost:5056"; ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
OLD = ("capital letter", "uppercase", "small letter", "A symbol", "Asha@1990", "5 things", "pwrules")
anon = lambda: requests.Session()

up = anon().get(B + "/login?mode=up").text
check("sign-up: one plain hint", "At least 6 characters" in up and "minlength=6" in up, up[:300])
check("sign-up: the 5-step list is gone", not any(w in up for w in OLD), [w for w in OLD if w in up])
inn = anon().get(B + "/login").text
check("sign-in: no hint (old passwords still work)", "At least 6 characters" not in inn and "minlength" not in inn)

r = anon().post(B + "/login", data={"mode": "up", "name": "Test", "email": "pwshort@example.com", "password": "abc"})
check("sign-up: 3 characters refused in plain words", "Your password needs at least 6 characters." in r.text, r.text[:300])
r = anon().post(B + "/login", data={"mode": "up", "name": "Test", "email": "pwsimple@example.com", "password": "simple",
                                          "country": "IN", "region_in": "Uttar Pradesh", "city": "Lakhimpur", "address": "Station road 4"}, allow_redirects=False)
check("sign-up: 6 small letters accepted (no capital/number/symbol needed)", r.status_code == 200 and 'id="check-email"' in r.text, (r.status_code, r.text[:200]))
# "Confirm email" is on (since 10 Dec 2026): the page shows the address the link went to, so a typo is seen at once
check("sign-up: 'Check your email' shows the address", "We sent a link to this address:" in r.text and "pwsimple@example.com" in r.text, r.text[:300])
check("sign-up: a wrong address can be fixed", "Is this address wrong?" in r.text and 'href="/login?mode=up"' in r.text and 'href="/login"' in r.text)
r = anon().post(B + "/login", data={"mode": "up", "name": "Test", "email": "<b>x@example.com", "password": "simple",
                                          "country": "IN", "region_in": "Uttar Pradesh", "city": "Lakhimpur", "address": "Station road 4"})
check("sign-up: the address is escaped on the page", "<b>x@example.com" not in r.text, r.text[:300])

rs = anon().get(B + "/reset").text
check("reset page: one plain hint", "At least 6 characters" in rs and "minlength=6" in rs, rs[:300])
check("reset page: the 5-step list is gone", not any(w in rs for w in OLD), [w for w in OLD if w in rs])
r = anon().post(B + "/reset", data={"token": "rt-ok", "password": "abc"}, allow_redirects=False)
check("reset: 3 characters refused", r.status_code in (302, 303) and "/reset" in r.headers.get("Location", ""), (r.status_code, r.headers))
s = anon(); r = s.post(B + "/reset", data={"token": "rt-ok", "password": "simple"})
check("reset: 6 small letters accepted", "Your password was changed" in r.text, r.text[:300])
s = anon(); r = s.post(B + "/reset", data={"token": "rt-ok", "password": "same12"})
check("reset: same password explained (not 'link expired')", "That is already your password" in r.text and "link has expired" not in r.text, r.text[:300])
s = anon(); r = s.post(B + "/reset", data={"token": "rt-old", "password": "simple"})
check("reset: old link still says expired", "This link has expired" in r.text, r.text[:300])
print(f"\n{ok} passed, {fail} failed")
