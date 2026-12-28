"""'📷 Add a photo of the problem' (improvement run 2026-12-16 2:43 AM; idea from Push Doctor, Halodoc and Practo).
The pre-visit card of a booking links to /reports?photo=1&next=/booking/<id>: the report page ready for a photo (tips,
title and type "Photo of the problem", shared with the doctors); after saving it goes back to the booking. Owners see the
patient's shared reports and photos (last 30 days) on /manage. Run with NEWF=1 (tok-p1: booking 4 = video call later
today, booking 3 = clinic visit; report 1 shared, report 2 private)."""
import base64, json, os, re, subprocess, sys, tempfile, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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


p1, p2, o1, rc = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-s1")
F = lambda x, u, **kw: x.get(B + u, allow_redirects=False, **kw)
import ak_app as A, ak_home as H, ak_photo as P  # ak_app first: it loads the others
HERE = os.path.dirname(os.path.abspath(__file__))
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
from werkzeug.http import parse_cookie
flash = lambda r: parse_cookie(r.headers.get("Set-Cookie") or "").get("flash") or ""

# ---------------------------------------------------------------- the button on the pre-visit card
t = F(p1, "/booking/4").text
check("video call: 📷 button on the pre-visit card", 'href="/reports?photo=1&amp;next=/booking/4">📷 Add a photo of the problem</a>' in t, t[:200])
i_intake, i_btn = t.find('id="intake"'), t.find("📷 Add a photo of the problem")
check("the button is inside the pre-visit card", -1 < i_intake < i_btn, (i_intake, i_btn))
check("it says why (rash, wound, swelling, eye, tooth)", "A rash, a wound, a swelling, an eye or a tooth? A clear photo helps the doctor" in t)
check("clinic visit: button too", "/reports?photo=1&amp;next=/booking/3" in F(p1, "/booking/3").text)
check("someone else's booking: no button", "photo=1" not in F(p2, "/booking/4").text)

# ---------------------------------------------------------------- /reports in photo mode
t = F(p1, "/reports?photo=1&next=/booking/4").text
check("photo page: 'Add a photo of the problem'", "<h3>Add a photo of the problem</h3>" in t, t[:300])
for tip in P.TIPS:
    check(f"tip: {tip[:40]}…", f"<li>{tip}</li>" in t)
check("title filled in: Photo of the problem", 'value="Photo of the problem" required' in t)
check("type: Other, with 'Photo of the problem' typed in", '<option value="other" selected>' in t
      and re.search(r'<label class="oth">What kind of report\?<input id="kind_other"[^>]*value="Photo of the problem" required', t), t[t.find("kind_other") - 200:][:500])
check("'Let my doctors … see this report' ticked", 'name="shared" style="width:auto" checked' in t)
check("goes back to the booking after saving", '<input type="hidden" name="next" value="/booking/4">' in t)
check("Take a photo button opens the camera", 'id="rcam" type="file" accept="image/*" capture="environment"' in t)
check("normal /reports unchanged", "<h3>Add a report</h3>" in F(p1, "/reports").text and 'name="next"' not in F(p1, "/reports").text)
for bad in ("https://evil.example/x", "//evil.example", "/booking/4/../../x", "/manage", "javascript:alert(1)"):
    check(f"unsafe next refused: {bad}", 'name="next"' not in F(p1, "/reports?photo=1&next=" + requests.utils.quote(bad, safe="")).text)
    check(f"safe_next({bad!r}) is None", P.safe_next(bad) is None)
check("safe_next keeps /booking/12", P.safe_next("/booking/12") == "/booking/12")
th = F(s("tok-p1", hi=True), "/reports?photo=1&next=/booking/4").text
check("Hindi: title and type typed in Hindi", 'value="तकलीफ़ की फ़ोटो" required' in th and th.count('value="तकलीफ़ की फ़ोटो"') == 2)

# ---------------------------------------------------------------- saving goes back to the booking
form = {"patient_name": "Test Patient", "title": "Photo of the problem", "kind": "other", "kind_other": "Photo of the problem",
        "report_date": A.today(), "shared": "on", "next": "/booking/4"}
r = p1.post(B + "/reports/add", data=form, files={"file": ("p.png", PNG, "image/png")}, allow_redirects=False)
check("saved → back to the booking's pre-visit card", r.status_code == 303 and r.headers["Location"].endswith("/booking/4#intake"), (r.status_code, r.headers.get("Location")))
check("message: the doctors can see it", "Saved. The clinic's doctors can see it before your visit." in flash(r), flash(r))
t = F(p1, "/booking/4").text
check("pre-visit card now counts 2 shared reports", "<b>2</b> <span>reports are shared with the clinic's doctors.</span>" in t, re.findall(r"<b>\d+</b> <span>report", t))
form2 = dict(form, title="Private photo"); form2.pop("shared")
r = p1.post(B + "/reports/add", data=form2, files={"file": ("p.png", PNG, "image/png")}, allow_redirects=False)
check("not shared → 'Only you can see it'", r.headers["Location"].endswith("/booking/4#intake") and "Saved. Only you can see it." in flash(r), flash(r))
r = p1.post(B + "/reports/add", data=dict(form, next="https://evil.example"), files={"file": ("p.png", PNG, "image/png")}, allow_redirects=False)
check("unsafe next → the report page, not another site", re.search(r"^/reports/\d+(\?same=1)?$", r.headers["Location"]), r.headers.get("Location"))
r = p1.post(B + "/reports/add", data=dict(form), allow_redirects=False)
check("no photo → back to photo mode with a message", r.headers["Location"] == "/reports?photo=1&next=/booking/4" and "Take a photo or choose a file first." in flash(r), (r.headers.get("Location"), flash(r)))
r = p1.post(B + "/reports/add", data=dict(form, title=""), files={"file": ("p.png", PNG, "image/png")}, allow_redirects=False)
check("no title → back to photo mode", r.headers["Location"] == "/reports?photo=1&next=/booking/4")

# ---------------------------------------------------------------- the clinic sees it on /manage
m = F(o1, "/manage").text
check("owner /manage: 'Shared with the doctors' line", "<span>Shared with the doctors:</span>" in m, m[:200])
check("owner /manage: link to the new photo with 📷", re.search(r'<a class="link" href="/reports/\d+">📷 Photo of the problem</a>', m))
check("owner /manage: the private photo and private scan are not listed", "Private photo" not in m and "Private scan" not in m)
check("owner /manage: at most 3 links, then +N", all(len(re.findall(r'href="/reports/\d+"', ln)) <= 3 for ln in re.findall(r'<div class="sm phst">.*?</div>', m)))
check("reception /manage: no report links (owners only, like the pre-visit form)", "Shared with the doctors" not in F(rc, "/manage").text)
rid = re.search(r'href="/reports/(\d+)">📷 Photo of the problem', m).group(1)
check("owner can open the shared photo", "Photo of the problem" in F(o1, f"/reports/{rid}").text)
check("staff_line hides cancelled bookings", P.staff_line({"status": "cancelled", "starts_at": A.now().isoformat()}, [{"id": 1, "title": "x", "kind": "other", "created_at": A.now().isoformat()}]) == "")

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in P.HI_PAIRS if H._hash(en) not in d]
check("every new line has Hindi", not miss, miss)
check("Hindi uses plain words", not any(w in hi for _, hi in P.HI_PAIRS for w in ("परामर्श", "निदान", "चिकित्सक", "सुनिश्चित")))
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, HI_PAGES=json.dumps([["/reports?photo=1&next=/booking/4", "tok-p1"], ["/booking/4", "tok-p1"]]))).stdout
for line in out.strip().splitlines():
    page, _, left = line.partition(" ")
    data = ("Test Patient", "Private photo", "Private scan", "Full blood count", "Photo of the problem")  # report titles the patient typed
    rest = [w for w in json.loads(left.strip() or "[]") if w not in data and not re.search("[\u0900-\u097F]", w)]
    check(f"Hindi page {page}: no English left", not rest, rest)
check("Hindi scan ran", out.count("\n") >= 1 or bool(out.strip()), out[-300:])

# ---------------------------------------------------------------- in a browser: take a photo, save, back to the booking
fd, path = tempfile.mkstemp(suffix=".png"); os.write(fd, PNG); os.close(fd)
pw = subprocess.run(["node", os.path.join(HERE, "photo_pw.js")], capture_output=True, text=True, timeout=180,
                    env=dict(os.environ, PHOTO=path, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()))
os.unlink(path)
for line in pw.stdout.strip().splitlines():
    name, _, res = line.rpartition(" ")
    check("browser: " + name, res == "ok", line)
check("browser test ran", "ok" in pw.stdout, (pw.stdout + pw.stderr)[-400:])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
