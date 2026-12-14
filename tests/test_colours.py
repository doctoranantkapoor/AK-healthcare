"""Colour design "wine and marigold" (owner 2026-12-14: "you choose which is best for us ... different ... we don't
copy others ... our app should attract everyone"). Brand = wine red, ivory page, marigold for small highlights.
Bright red is kept only for danger (Emergency 112, the emergency card, very high/low readings, the medicine alarm,
delete account). Readings and steps: green tick = normal/done, amber = attention, bright red "!" = danger.
Typing boxes and tick boxes have outlines of at least 3:1 against white (cheap screens, sunlight, older eyes)."""
import glob, os, re, sys, requests
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import ak_app  # noqa: E402
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def cr(a, b):
    x, y = sorted([lum(a.lstrip('#')), lum(b.lstrip('#'))]); return (y + .05) / (x + .05)


css = ak_app.css_all()
tok = dict(re.findall(r"--([a-z0-9-]+):(#[0-9A-Fa-f]{6})", css))
check("brand is wine", tok.get("brand") == "#8E1C42", tok.get("brand"))
check("page is warm ivory", "--bg:#FFFBF6" in css)
check("marigold token", tok.get("gold") == "#E9A21E")
check("white text on wine buttons is easy to read (>= 7:1)", cr("#8E1C42", "#FFFFFF") >= 7, cr("#8E1C42", "#FFFFFF"))
check("ink on ivory >= 12:1", cr(tok["ink"], "#FFFBF6") >= 12)
check("muted text on ivory >= 4.5:1", cr(tok["muted"], "#FFFBF6") >= 4.5, cr(tok["muted"], "#FFFBF6"))
check("muted text on tint >= 4.5:1", cr(tok["muted"], "#FBEEF2") >= 4.5)
check("typing-box outline >= 3:1 against white", cr(tok["field"], "#FFFFFF") >= 3, cr(tok["field"], "#FFFFFF"))
for name, fg, bg in [("normal chip", "ok", "ok-50"), ("attention chip", "watch", "watch-50"), ("danger text", "danger", "danger-50")]:
    check(f"{name} readable >= 4.5:1", cr(tok[fg], tok[bg]) >= 4.5, cr(tok[fg], tok[bg]))
check("white on danger chip >= 4.5:1", cr(tok["danger-fill"], "#FFFFFF") >= 4.5)
check("normal chip has a tick mark", re.search(r'\.chip\.good::before\{content:"\\2713"', css))
check("danger chip has a ! mark", '.chip.bad::before{content:"!"' in css)
check("count chip and ready-made ticks get no extra mark", ".chip.ic::before,.chip.n::before{content:none" in css)
check("design layer comes last (wins over module styles)", css.rstrip().endswith(ak_app.SIGNAL_CSS.rstrip()))
check("high-contrast phones get darker lines", "prefers-contrast:more" in css)
check("Windows high-contrast keeps buttons visible", "forced-colors:active" in css)
check("cancelled booking is grey, not danger", ak_app.BSTATUS["cancelled"][1] == "off")
check("emergency button stays bright red", re.search(r"\.btn\.emergency\{background:linear-gradient\(180deg,#D92D20,#B42318\)", css))
check("SOS pill keeps danger red", re.search(r"\.sosbtn\{[^}]*color:#B42318", css))
check("medicine alarm stays bright red", "background:#B71C1C" in ak_app.ALARM_JS)
check("logo is wine with a WHITE leaf, no gold (owner 14 Dec)", "#6E1534" in ak_app.LOGO and 'fill="#fff"/></svg>' in ak_app.LOGO and "#F2B233" not in ak_app.LOGO and "#E9A21E" not in ak_app.LOGO and "#EF5350" not in ak_app.LOGO)
check("gold on stars, next-free dot and front-page dots", ".nf-dot,.fr-eye::before{background:var(--gold)}" in ak_app.SIGNAL_CSS and ".starline{color:var(--gold)}" in ak_app.SIGNAL_CSS)
check("logo is still a white cross (never a red cross on white)", 'd="M16 8h8v8h8v8h-8v8h-8v-8H8v-8h8z" fill="#fff"' in ak_app.LOGO)
# old bright brand red is gone, apart from the danger places
allowed = {"ak_bodymap.py", "ak_calls.py"}
left = []
for f in glob.glob(os.path.join(ROOT, "ak_*.py")):
    if os.path.basename(f) in allowed: continue
    for i, line in enumerate(open(f), 1):
        if re.search(r"#(D32F2F|E53935|EF5350|FDECEC|FFF9F9)\b", line, re.I) and not re.search(r"ecard|akal|tool='pen'|\"Red\"|rany|aria-pressed=\"\{\"true\" if c ==|animation:rb", line):
            left.append(f"{os.path.basename(f)}:{i}")
check("no old bright-red brand colour left (except danger places)", not left, left)
# pages, manifest, icons
r = requests.get(B + "/login")
check("pages tell the phone the wine colour", '<meta name="theme-color" content="#8E1C42">' in r.text)
m = requests.get(B + "/manifest.webmanifest").json()
check("app manifest colours", m["theme_color"] == "#8E1C42" and m["background_color"] == "#FFFBF6", m)
v = re.search(r'/app\.css\?v=([0-9a-f]+)', r.text)
check("style sheet link is there", v)
if v:
    c = requests.get(B + "/app.css?v=" + v.group(1)).text
    check("served style sheet has the design layer", "--gold:#E9A21E" in c and "--brand:#8E1C42" in c)
for n in (48, 96, 192, 512, 1024):
    p = os.path.join(ROOT, "public", f"icon-{n}.png")
    im = Image.open(p).convert("RGB")
    r_, g_, b_ = im.getpixel((n // 10, n - n // 10))
    check(f"icon {n} is wine (not bright red)", im.size == (n, n) and r_ > b_ > g_ and r_ < 200, (im.size, (r_, g_, b_)))
for f in ["store/graphics/play-icon-512.png", "store/graphics/feature-graphic-1024x500.png",
          "android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png", "android/app/src/main/res/drawable-xxxhdpi/splash.png"]:
    im = Image.open(os.path.join(ROOT, f)).convert("RGB"); w, h = im.size
    r_, g_, b_ = im.getpixel((w // 20, h - h // 20))
    check(f"{f} is wine", r_ > b_ > g_ and r_ < 200, (r_, g_, b_))
tw = open(os.path.join(ROOT, "android/twa-manifest.json")).read()
check("Android app bar colour is wine", '"themeColor": "#8E1C42"' in tw and "#D32F2F" not in tw)
# a booking page shows the new chips and steps; Hindi still loads
p1 = requests.Session(); p1.cookies.set("who", "tok-p1"); p1.cookies.set("at", "x")
h = p1.get(B + "/booking/1").text
check("booking page has progress steps", 'class="steps4"' in h)
check("Hindi dictionary still loads", requests.get(B + "/i18n/hi.json").status_code == 200)
print(f"{ok} passed, {fail} failed")
