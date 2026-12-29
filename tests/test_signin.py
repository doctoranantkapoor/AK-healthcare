"""Sign-up and password emails easy to follow (improvement run 2026-12-29 10:43, detail audit 14; ak_signin.py):
confirmed / expired-link / password-changed banners on /login, "Send the link again" (check-email page, not-confirmed
error, /signup/resend), the "Check your email" page after Forgot password (it was a 3.5-second message), the place typed
at sign-up kept for the first sign-in, Hindi everywhere. Run with NEWF=1 (+ signin_pw.js in Chromium)."""
import html as _h, json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:400])


def s(hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_signin as SI  # ak_app first: it loads the others
anon = s()
fake = lambda **kw: requests.post(B + "/fake/signin" + ("?keep=1" if kw.pop("keep", False) else ""), json=kw.get("meta")).json()
state = lambda: requests.get(B + "/fake/signin").json()
fake()

# ---------------------------------------------------------------- /login banners
r = anon.get(B + "/login")
check("login: no banner by default", "si-ok" not in r.text and "si-warn" not in r.text)
check("login: the email is remembered for Forgot password (this tab only)", "sessionStorage.setItem('akem'" in r.text)
check("every page: email-link script knows confirmed and expired links", "/login?confirmed=1" in r.text and "/login?link=expired" in r.text)
check("front page has the same script", "/login?link=expired" in anon.get(B + "/").text)
r = anon.get(B + "/login?confirmed=1")
check("confirmed link: 'Your email is confirmed. Sign in to start.'", "Your email is confirmed. Sign in to start." in r.text and 'role="status"' in r.text)
r = anon.get(B + "/login?link=expired")
check("expired link: says so and what to do", all(w in r.text for w in ("This email link has expired or was already used.",
      "Already confirmed your email? Then just sign in below.", 'href="/signup/resend"', 'href="/forgot"')))
check("password changed: a banner that stays", "Your password was changed. Sign in with your new password." in anon.get(B + "/login?pw=changed").text)
check("same password: explained", "That is already your password. Please sign in with it." in anon.get(B + "/login?pw=same").text)
r = anon.get(B + "/login?mode=up")
check("sign-up: Privacy policy and Terms links under the button", 'href="/privacy">Privacy policy' in r.text and 'href="/terms">Terms' in r.text)
check("sign-up: no confirmed banner on the sign-up form", "si-ok" not in anon.get(B + "/login?mode=up&confirmed=1").text)

# ---------------------------------------------------------------- sign-up: check-email page + place kept for later
form = {"mode": "up", "name": "Ramesh Kumar", "email": "ramesh@example.com", "password": "secret1", "country": "IN",
        "region_in": "Uttar Pradesh", "city": "Gola", "address": "Ward 5, Gola Gokarannath"}
r = anon.post(B + "/login", data=form)
check("sign-up: check-email page with the address", "Check your email" in r.text and "ramesh@example.com" in r.text)
check("sign-up: 'Send the link again' on the check-email page", 'action="/signup/resend"' in r.text and 'value="ramesh@example.com"' in r.text and "Send the link again" in r.text)
check("sign-up: wrong address still explained", "Create the account again" in r.text)
su = state()["signups"][-1]
check("sign-up: the place travels with the sign-up", su["data"].get("place") == {"country": "IN", "region": "Uttar Pradesh", "city": "Gola", "address": "Ward 5, Gola Gokarannath"}, su)
check("sign-up: the name still travels", su["data"].get("full_name") == "Ramesh Kumar")
check_html = r.text

# ---------------------------------------------------------------- send the confirmation link again
r = anon.get(B + "/signup/resend")
check("resend: a page with an email box", "Send the confirmation link again" in r.text and 'name="email"' in r.text)
r = anon.post(B + "/signup/resend", data={"email": "ramesh@example.com"})
rs = state()["resends"]
check("resend: asks for a sign-up link", rs and rs[-1] == {"type": "signup", "email": "ramesh@example.com"}, rs)
check("resend: 'We sent the link again to this address'", "We sent the link again to this address:" in r.text and "ramesh@example.com" in r.text)
r = anon.post(B + "/signup/resend", data={"email": "slow@example.com"})
check("resend too soon: wait a minute", SI.SLOW in r.text)
r = anon.post(B + "/signup/resend", data={"email": "not-an-email"})
check("resend: a wrong address is caught", "Please check your email address." in r.text and len(state()["resends"]) == 2)

# ---------------------------------------------------------------- sign-in: not confirmed yet
r = anon.post(B + "/login", data={"mode": "in", "email": "unconfirmed@example.com", "password": "secret1"})
check("not confirmed: plain message", SI.NOT_CONFIRMED in r.text)
check("not confirmed: 'Send the link again' with the typed email", 'action="/signup/resend"' in r.text and 'value="unconfirmed@example.com"' in r.text)
r = anon.post(B + "/login", data={"mode": "in", "email": "riya@example.com", "password": "wrong1"})
check("wrong password: no resend form", 'action="/signup/resend"' not in r.text and "The email or password is not right" in r.text)

# ---------------------------------------------------------------- forgot password: a page that stays
r = anon.post(B + "/forgot", data={"email": "riya@example.com"})
check("forgot: 'Check your email' page with the address", r.url.endswith("/forgot") and "Check your email" in r.text and "riya@example.com" in r.text and 'id="reset-sent"' in r.text)
check("forgot: no account is given away", "If this email has an account" in r.text)
check("forgot: 'Send it again' and 'Type it again'", 'action="/forgot"' in r.text and "Send it again" in r.text and 'href="/forgot">Type it again' in r.text)
check("forgot: the link was asked for", state()["recovers"][-1] == {"email": "riya@example.com"})
sent_html = r.text
check("forgot too soon: wait a minute", SI.SLOW in anon.post(B + "/forgot", data={"email": "slow@example.com"}).text)
r = anon.post(B + "/forgot", data={"email": ""}, allow_redirects=False)
check("forgot: empty email goes back to the form", r.status_code in (302, 303) and r.headers["Location"].endswith("/forgot"))
check("forgot form: email filled in from sign-in", "sessionStorage.getItem('akem')" in anon.get(B + "/forgot").text)

# ---------------------------------------------------------------- first sign-in saves the place typed at sign-up
fake()
r = anon.post(B + "/login", data={"mode": "in", "email": "newbie@example.com", "password": "secret1"}, allow_redirects=False)
st = state()
check("first sign-in: goes in", r.status_code in (302, 303) and r.headers["Location"].endswith("/"), r.status_code)
check("first sign-in: the place is saved on the profile", (st["n1place"] or {}).get("city") == "Gola" and st["n1place"].get("country") == "IN", st["n1place"])
check("first sign-in: place cookie set (no /my-place question)", "akcc=IN-" in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie"))
check("first sign-in: the place leaves the sign-up record", st["metaclears"] and st["metaclears"][-1] == {"tok": "tok-n1", "data": {"place": None}}, st["metaclears"])
x = requests.Session(); x.cookies.set("who", "tok-n1"); x.cookies.set("at", "x")
r = x.get(B + "/", allow_redirects=False)
check("first sign-in: Home opens (not /my-place)", not (r.status_code in (302, 303) and "/my-place" in r.headers.get("Location", "")), r.headers.get("Location"))
# a later sign-in never overwrites a place the patient has (e.g. changed it on /my-place)
fake(keep=True, meta={"full_name": "New Patient", "place": {"country": "IN", "region": "Uttar Pradesh", "city": "Lucknow", "address": "Old address 9"}})
anon.post(B + "/login", data={"mode": "in", "email": "newbie@example.com", "password": "secret1"}, allow_redirects=False)
check("later sign-in: the saved place is not overwritten", (state()["n1place"] or {}).get("city") == "Gola", state()["n1place"])
fake(meta={"full_name": "New Patient", "place": {"country": "XX", "region": "?", "city": "", "address": ""}})
anon.post(B + "/login", data={"mode": "in", "email": "newbie@example.com", "password": "secret1"}, allow_redirects=False)
st = state()
check("a broken place is not saved (asked on /my-place instead)", not st["n1place"] or not st["n1place"].get("country"), st["n1place"])
check("a broken place is still cleared from the sign-up record", st["metaclears"] and st["metaclears"][-1]["data"] == {"place": None})
fake(meta={"full_name": "New Patient"})
anon.post(B + "/login", data={"mode": "in", "email": "newbie@example.com", "password": "secret1"}, allow_redirects=False)
check("no place in the sign-up record: nothing sent", state()["metaclears"] == [])

# ---------------------------------------------------------------- reset password ends on the banner
r = anon.post(B + "/reset", data={"token": "tok-reset", "password": "abcdef"}, allow_redirects=False)
check("new password saved -> /login?pw=changed", r.headers.get("Location", "").endswith("/login?pw=changed"), r.headers.get("Location"))
r = anon.post(B + "/reset", data={"token": "tok-reset", "password": "same12"}, allow_redirects=False)
check("same password -> /login?pw=same", r.headers.get("Location", "").endswith("/login?pw=same"), r.headers.get("Location"))

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in SI.HI_PAIRS if H._hash(en) not in d]
check("every new line has Hindi", not miss, miss)
for name, html in (("check-email page", check_html), ("forgot sent page", sent_html)):
    main = html.split("<main>", 1)[1].split("</main>", 1)[0]
    texts = [_h.unescape(t).strip() for t in re.findall(r">([^<]+)<", main) if re.search(r"[A-Za-z]{3,}", t) and "@" not in t]
    left = [t for t in texts if H._hash(t) not in d]
    check(f"Hindi: {name} has no English left", not left, left)
env = dict(os.environ, HI_PAGES=json.dumps([["/login?confirmed=1", None], ["/login?link=expired", None], ["/login?pw=changed", None],
                                            ["/signup/resend", None]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
bad = [ln for ln in r.stdout.splitlines() if not ln.endswith(" []")]
check("Hindi: the Privacy policy and Terms links", H._hash("Privacy policy") in d and H._hash("Terms") in d)
check("Hindi scan: banners and the resend page have no English left", r.returncode == 0 and not bad, (bad, r.stderr[-300:]))

# ---------------------------------------------------------------- in Chromium: the link's #hash
r = subprocess.run(["node", os.path.join(HERE, "signin_pw.js")], capture_output=True, text=True, timeout=180)
print(r.stdout)
for ln in r.stdout.splitlines():
    if ln.startswith(("OK ", "BAD ")):
        check("browser: " + ln[3:] if ln.startswith("OK ") else "browser: " + ln[4:], ln.startswith("OK "), ln)
check("browser test ran", r.returncode == 0 and "DONE" in r.stdout, r.stderr[-400:])

fake()
print(f"test_signin.py: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
