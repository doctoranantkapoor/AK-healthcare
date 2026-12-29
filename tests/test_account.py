"""Me: change my password, and Help in groups with buttons (improvement run 2026-12-29 6:43 PM, detail audit 15;
ak_account.py). Run with NEWF=1."""
import html as _h, json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:400])


def s(tok=None, hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if tok: x.cookies.set("who", tok); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_account as AC  # ak_app first: it loads the others
reset = lambda: requests.post(B + "/fake/signin?keep=1", json=None).json()
state = lambda: requests.get(B + "/fake/signin").json()
reset()
p1 = s("tok-p1")
main = lambda t: t.split("<main>", 1)[1].split("</main>", 1)[0] if "<main>" in t else t

# ---------------------------------------------------------------- Me row and the page
me = p1.get(B + "/account").text
check("Me: 'Change my password' row under Settings", 'href="/account/password"' in me and "Change my password" in me
      and me.find("Change my password") > me.find(">Settings<") > 0, me[:200])
r = p1.get(B + "/account/password")
t = r.text
check("page opens for a signed-in patient", r.status_code == 200 and "<h2>Change my password</h2>" in t or "Change my password" in t, r.status_code)
check("current password box (browser can fill it)", 'name="current"' in t and 'autocomplete="current-password"' in t)
check("new password box: 6 characters, new-password", 'name="password"' in t and 'autocomplete="new-password"' in t and "minlength=6" in t
      and "At least 6 characters" in t)
check("the account's email is given to password managers (hidden)", 'autocomplete="username"' in t and "patient@example.com" in t)
check("Show passwords (both boxes)", "Show passwords" in t and "['pwc','pw']" in t)
check("forgot current password: a link by email to this account", 'action="/forgot"' in t and 'name="email" value="patient@example.com"' in t
      and "Email me a link" in t)
check("back link to Me", '← <span>Me</span>' in t, main(t)[:300])
check("signed out: sent to sign in", s().get(B + "/account/password", allow_redirects=False).headers.get("Location", "").endswith("/login"))

# ---------------------------------------------------------------- the rules
reset()
r = p1.post(B + "/account/password", data={"current": "wrong99", "password": "newpass9"})
check("wrong current password: said in the page", AC.WRONG in r.text and 'role="alert"' in r.text)
st = state()
check("wrong current password: nothing changed", st["pwputs"] == [] and st["pwchecks"] == ["patient@example.com"], st)
reset()
r = p1.post(B + "/account/password", data={"current": "oldpass1", "password": "abc"})
check("new password too short: 'at least 6 characters'", A.PW_NEEDS in r.text)
check("too short: not even checked", state()["pwchecks"] == [])
r = p1.post(B + "/account/password", data={"current": "oldpass1", "password": "oldpass1"})
check("new = current: 'That is already your password'", AC.SAME in r.text and state()["pwchecks"] == [])
r = p1.post(B + "/account/password", data={"current": "", "password": "newpass9"})
check("no current password: asked again", AC.WRONG in r.text and state()["pwputs"] == [])

reset()
r = p1.post(B + "/account/password", data={"current": "oldpass1", "password": "newpass9"}, allow_redirects=False)
check("right current password: saved -> done page", r.status_code in (302, 303) and r.headers.get("Location", "").endswith("/account/password?done=1"),
      (r.status_code, r.headers.get("Location")))
st = state()
check("changed with the patient's own sign-in (they stay signed in)", st["pwputs"] == [{"tok": "tok-p1", "pw": "newpass9"}], st["pwputs"])
check("the background check's sign-in is ended at once (only that one)", {"tok": "tok-chk", "scope": "local"} in st["logouts"]
      and not any(x["tok"] == "tok-p1" for x in st["logouts"]), st["logouts"])
d = p1.get(B + "/account/password?done=1").text
check("done page stays: 'Your password is changed.' + Back to Me", "Your password is changed." in d and 'href="/account"' in d
      and "Use the new password the next time you sign in" in d and 'id="pw-done"' in d)
reset()
r = p1.post(B + "/account/password", data={"current": "oldpass1", "password": "same12"})
check("Supabase says it is the same password: explained", AC.SAME in r.text)

# ---------------------------------------------------------------- Help
h = p1.get(B + "/help").text
qs = re.findall(r"<summary><h3>([^<]+)</h3>", h)
check("Help: 17 questions", len(qs) == 17, len(qs))
heads = re.findall(r'<div class="hsec">([^<]+)</div>', h)
check("Help: 5 groups in order", heads == list(AC.GROUPS), heads)
check("Help: every question is in a group", all(_h.unescape(q) in AC.PLACE for q in qs), [q for q in qs if _h.unescape(q) not in AC.PLACE])
check("Help: the privacy answer is right (shared reports)", "lets them see it is ticked" in h and "reports are visible only to you" not in h)
for q in ("Medicine reminders do not come. What do I do?", "How do I change or cancel a booking?", "How do I make the words bigger?",
          "How do I book for my child or parent?", "How do I change my password?"):
    check(f"Help: '{q}'", _h.escape(q, quote=False) in h or q in h)
links = re.findall(r'<a class="btn ghost sm" href="([^"]+)">', main(h))
check("Help: a button to the place for most questions", len(links) == 15, links)
for href in links:
    path, _, frag = href.partition("#")
    rr = p1.get(B + path)
    good = rr.status_code == 200 and (not frag or f'id="{frag}"' in rr.text)
    check(f"Help button works: {href}", good, (rr.status_code, frag))
check("Help: still has Send feedback and Call 108", 'href="/feedback"' in h and 'href="tel:108"' in h)
check("Help: signed out still works", s().get(B + "/help").status_code == 200)

# ---------------------------------------------------------------- Find anything
f = p1.get(B + "/find").text
check("Find anything: Change my password (Me group)", 'href="/account/password"' in f)
fx = p1.get(B + "/find?frag=1").text
check("Find anything: the new help questions while typing", "Medicine reminders do not come. What do I do?" in fx
      or "Medicine reminders do not come. What do I do?" in f)

# ---------------------------------------------------------------- Hindi
dct = json.loads(A.hi_json())
miss = [en for en, _ in AC.HI_PAIRS if H._hash(en) not in dct]
check("every new line has Hindi", not miss, miss)
miss = [q for q, a in A.HELP_FAQ for x in (q, a) if H._hash(x) not in dct]
check("every help question and answer has Hindi", not miss, miss)
env = dict(os.environ, HI_PAGES=json.dumps([["/help", "tok-p1"], ["/account/password", "tok-p1"], ["/account/password?done=1", "tok-p1"],
                                            ["/help", None]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
bad = [ln for ln in r.stdout.splitlines() if not ln.endswith(" []")]
check("Hindi scan: Help and Change my password have no English left", r.returncode == 0 and not bad, (bad, r.stderr[-300:]))
# Me in Hindi: the new row is translated
hm = s("tok-p1", hi=True).get(B + "/account").text
check("Hindi: Me row words", H._hash("Change my password") in dct and H._hash("Your current password, then a new one") in dct)

# ---------------------------------------------------------------- in Chromium: Show passwords shows both boxes
js = """const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const c = await b.newContext({ viewport: { width: 390, height: 844 } });
await c.addCookies([{ name: 'who', value: 'tok-p1', url: '%s' }, { name: 'at', value: 'x', url: '%s' }, { name: 'aklq', value: '1', url: '%s' }]);
const p = await c.newPage(); await p.goto('%s/account/password'); await p.fill('#pwc', 'oldpass1'); await p.fill('#pw', 'newpass9');
await p.check('#pwshow2'); const a = await p.evaluate(() => [document.getElementById('pwc').type, document.getElementById('pw').type].join());
await p.uncheck('#pwshow2'); const z = await p.evaluate(() => [document.getElementById('pwc').type, document.getElementById('pw').type].join());
console.log(a + '|' + z); await b.close(); })();""" % (B, B, B, B)
r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=120, cwd=HERE)
check("browser: Show passwords shows and hides both boxes", r.stdout.strip() == "text,text|password,password", (r.stdout, r.stderr[-300:]))

reset()
print(f"test_account.py: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
