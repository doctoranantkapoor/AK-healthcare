"""Find a medicine shop anywhere (2026-12-08): Google's map in the app (no key), and with GOOGLE_MAPS_KEY a list of the
nearest shops with Open now / Closed, today's hours, phone, and minutes by car, two-wheeler, walk and run, plus the way
there drawn in the app. The harness answers for Google Places and Routes (fake shops, fake times)."""
import json, os, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, place=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if place: x.cookies.set("akcc", place)
    return x


p1, n1 = s("tok-p1", "IN-UP"), s("tok-n1", "RU")
page = p1.get(B + "/shops?med=Metformin").text
check("the page has the in-app map, the search box and the way-there buttons", 'id="shopmap"' in page and 'id="areaform"' in page
      and 'data-f="w"' in page and "Start in Google Maps" in page)
check("no OpenStreetMap servers any more", "overpass" not in page and "nominatim" not in page and "leaflet" not in page)
check("India searches for medical stores", 'window.AKSHOPW="medical store"' in page)
check("abroad it searches for pharmacies", 'window.AKSHOPW="pharmacy"' in n1.get(B + "/shops").text)
check("the medicine typed elsewhere is filled in", 'value="Metformin"' in page)

d = p1.get(B + "/api/shops?lat=28.4436&lon=80.5872").json()
sh = d.get("shops") or []
names = [x["name"] for x in sh]
check("shops come back nearest first", names[:3] == ["City Medical Store", "New Life Pharmacy", "Care Chemist"], names)
check("shops that closed for good are left out", "Old Closed Chemist" not in names)
a = sh[0] if sh else {}
check("open or closed is shown", a.get("open") is True and sh[2].get("open") is False and sh[1].get("open") is None, [x.get("open") for x in sh])
check("today's hours come with the shop", len(a.get("week") or []) == 7)
check("the phone number comes with the shop", a.get("phone") == "05871 000000")
t = a.get("t") or {}
check("minutes by car, two-wheeler and on foot", (t.get("car"), t.get("bike"), t.get("walk")) == (6, 5, 17), t)
check("running time from the walking route at 8 km/h", t.get("run") == 9, t)
check("road distance in km", t.get("road_km") == 1.2, t)
calls = json.loads(requests.get(B + "/fake/shop-calls").text)
modes = sorted(c["body"].get("travelMode") for c in calls if "routes" in c["url"])
check("Google is asked for car, two-wheeler and walking routes", modes == ["DRIVE", "TWO_WHEELER", "WALK"], modes)
check("the key stays on the server (never in the page)", "test-maps-key" not in page and all(c["key"] == "test-maps-key" for c in calls))
n_before = len(calls)
p1.get(B + "/api/shops?lat=28.4436&lon=80.5872")
check("a second search at the same place is served from memory (no new Google calls)",
      len(json.loads(requests.get(B + "/fake/shop-calls").text)) == n_before)
d = p1.get(B + "/api/shops?q=Lakhimpur").json()
calls = json.loads(requests.get(B + "/fake/shop-calls").text)
check("a typed town searches Google by text", any(c["body"].get("textQuery") == "medical store in Lakhimpur" for c in calls) and d.get("shops"))
n1.get(B + "/api/shops?q=" + requests.utils.quote("Tverskaya, Moscow"))
calls = json.loads(requests.get(B + "/fake/shop-calls").text)
check("anywhere in the world: a patient in Russia searches pharmacies there",
      any(c["body"].get("textQuery") == "pharmacy in Tverskaya, Moscow" for c in calls))
check("a bad place is refused", p1.get(B + "/api/shops?lat=999&lon=1").status_code == 400)
check("signed-out visitors cannot use the search", requests.get(B + "/api/shops?lat=28&lon=80", allow_redirects=False).status_code in (302, 303, 401))

import ak_app, ak_shops  # noqa: E402
with ak_app.app.test_request_context("/"):
    old = os.environ.pop("GOOGLE_MAPS_KEY", None)
    check("without a key the list is off and the free map still works", ak_shops.key() == "")
    if old: os.environ["GOOGLE_MAPS_KEY"] = old

r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "shops_pw.js")], capture_output=True, text=True, timeout=120)
for line in r.stdout.splitlines():
    if line.startswith(("PASS", "FAIL")):
        check("browser: " + line[5:], line.startswith("PASS"), line)
if "PASS" not in r.stdout:
    check("browser run", False, r.stdout[-300:] + r.stderr[-300:])
print(f"\n{ok} passed, {fail} failed")
