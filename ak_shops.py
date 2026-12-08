"""Find a medicine shop, anywhere in the world (owner 2026-12-08: "it was saying the OpenStreetMap shop is busy ... delete
it or make it advanced", then "our app should show shops around the world plus direction path, how much to drive, ride,
walk, run, is the shop closed or open").

Why Google: the free OpenStreetMap servers were often down or overloaded, and even when they answered they had 0 shops
mapped around Palia Kalan. Google Maps knows the town's medical stores.

Two levels:
- Always (no key, nothing to pay): Google's map of medical stores (pharmacies abroad) inside the app, near the patient or
  near a typed town anywhere in the world; "Show the way" draws the road or walking route in the app with its time.
- With the Vercel env var GOOGLE_MAPS_KEY (the owner makes it in Google Cloud: Places API (New) + Routes API): a list of
  the nearest shops with Open now / Closed, today's hours, phone, distance, and minutes by car, two-wheeler, on foot and
  running (Google has no running directions: the walking route at an easy 8 km/h). The key stays on the server.
Nothing is saved: the location goes to Google only for this search (cached 15 minutes in memory per ~100 m)."""
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import request

import ak_app as A
from ak_app import app, esc

RUN_KMH = 8.0
MODES = (("DRIVE", "car"), ("TWO_WHEELER", "bike"), ("WALK", "walk"))
FIELDS = ",".join("places." + f for f in (
    "id", "displayName", "shortFormattedAddress", "formattedAddress", "location", "businessStatus",
    "currentOpeningHours.openNow", "currentOpeningHours.weekdayDescriptions", "regularOpeningHours.weekdayDescriptions",
    "internationalPhoneNumber", "nationalPhoneNumber", "googleMapsUri"))
_CACHE, _LOCK = {}, threading.Lock()


def key():
    return os.environ.get("GOOGLE_MAPS_KEY", "").strip()


def km(a, b, c, d):
    r, x, y = 6371.0, math.radians(c - a), math.radians(d - b)
    q = math.sin(x / 2) ** 2 + math.cos(math.radians(a)) * math.cos(math.radians(c)) * math.sin(y / 2) ** 2
    return 2 * r * math.asin(math.sqrt(q))


def cached(k, ttl, fn):
    now = time.time()
    with _LOCK:
        v = _CACHE.get(k)
        if v and now - v[0] < ttl:
            return v[1]
    val = fn()
    if val is not None:
        with _LOCK:
            if len(_CACHE) > 3000:
                _CACHE.clear()
            _CACHE[k] = (now, val)
    return val


def places(lat=None, lon=None, q=None, word="pharmacy"):
    """Shops from Google Places (New): near a point, or for a typed town. None when Google does not answer."""
    h = {"X-Goog-Api-Key": key(), "X-Goog-FieldMask": FIELDS, "Content-Type": "application/json"}
    if q:
        url = "https://places.googleapis.com/v1/places:searchText"
        body = {"textQuery": f"{word} in {q}", "pageSize": 15}
    else:
        url = "https://places.googleapis.com/v1/places:searchNearby"
        body = {"includedTypes": ["pharmacy", "drugstore"], "maxResultCount": 15, "rankPreference": "DISTANCE",
                "locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": 6000.0}}}
    try:
        r = requests.post(url, headers=h, json=body, timeout=(5, 12))
        data = r.json() if r.ok else None
    except (requests.RequestException, ValueError):
        data = None
    if data is None:
        return None
    out = []
    for p in data.get("places") or []:
        loc = p.get("location") or {}
        if p.get("businessStatus") == "CLOSED_PERMANENTLY" or "latitude" not in loc or "longitude" not in loc:
            continue
        cur, reg = p.get("currentOpeningHours") or {}, p.get("regularOpeningHours") or {}
        out.append({
            "id": str(p.get("id") or "")[:200],
            "name": ((p.get("displayName") or {}).get("text") or "Medical shop")[:120],
            "addr": (p.get("shortFormattedAddress") or p.get("formattedAddress") or "")[:200],
            "lat": float(loc["latitude"]), "lon": float(loc["longitude"]),
            "open": cur.get("openNow") if isinstance(cur.get("openNow"), bool) else None,
            "week": [str(x)[:80] for x in (cur.get("weekdayDescriptions") or reg.get("weekdayDescriptions") or [])][:7],
            "phone": (p.get("internationalPhoneNumber") or p.get("nationalPhoneNumber") or "")[:30],
            "maps": str(p.get("googleMapsUri") or "")[:300],
        })
    return out


def times(lat, lon, shops):
    """Minutes by car, two-wheeler and on foot (Google Routes), and running (the walking route at 8 km/h)."""
    if not shops:
        return {}
    h = {"X-Goog-Api-Key": key(), "Content-Type": "application/json",
         "X-Goog-FieldMask": "originIndex,destinationIndex,duration,distanceMeters,condition"}
    dests = [{"waypoint": {"location": {"latLng": {"latitude": s["lat"], "longitude": s["lon"]}}}} for s in shops]
    origin = [{"waypoint": {"location": {"latLng": {"latitude": lat, "longitude": lon}}}}]

    def one(mode):
        try:
            r = requests.post("https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix", headers=h,
                              json={"origins": origin, "destinations": dests, "travelMode": mode}, timeout=(5, 12))
            d = r.json() if r.ok else []
        except (requests.RequestException, ValueError):
            d = []
        return d if isinstance(d, list) else []
    with ThreadPoolExecutor(len(MODES)) as ex:
        got = dict(zip([m for m, _ in MODES], ex.map(one, [m for m, _ in MODES])))
    res = {}
    for mode, short in MODES:
        for e in got.get(mode) or []:
            i = e.get("destinationIndex", 0) if isinstance(e, dict) else None
            if not isinstance(i, int) or not 0 <= i < len(shops) or e.get("condition") != "ROUTE_EXISTS":
                continue
            try:
                secs = float(str(e.get("duration") or "0s").rstrip("s"))
            except ValueError:
                continue
            t = res.setdefault(shops[i]["id"], {})
            t[short] = max(1, round(secs / 60))
            if short == "walk" and e.get("distanceMeters"):
                t["run"] = max(1, round(e["distanceMeters"] / 1000 / RUN_KMH * 60))
            if short == "car" and e.get("distanceMeters"):
                t["road_km"] = round(e["distanceMeters"] / 1000, 1)
    return res


def _num(v, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi and math.isfinite(x) else None


@app.get("/api/shops")
@A.authed
def api_shops():
    if not key():
        return {"error": "nokey"}, 503
    lat, lon = _num(request.args.get("lat"), -90, 90), _num(request.args.get("lon"), -180, 180)
    q = " ".join((request.args.get("q") or "").split())[:80]
    if not q and (lat is None or lon is None):
        return {"error": "where"}, 400
    import ak_place
    word = "medical store" if ak_place.where_cc() in ("", "IN") else "pharmacy"
    if q:
        shops = cached(("q", q.lower(), word), 900, lambda: places(q=q, word=word))
    else:
        shops = cached(("n", round(lat, 3), round(lon, 3)), 900, lambda: places(lat, lon))
    if shops is None:
        return {"error": "busy"}, 502
    shops = [dict(s) for s in shops]
    if lat is not None and lon is not None:
        for s in shops:
            s["km"] = round(km(lat, lon, s["lat"], s["lon"]), 2)
        shops.sort(key=lambda s: s["km"])
        near = [s for s in shops if s["km"] <= 40][:6]  # travel times for the nearest few (Google counts each one)
        tt = cached(("t", round(lat, 3), round(lon, 3), tuple(s["id"] for s in near)), 900, lambda: times(lat, lon, near)) or {}
        for s in shops:
            if s["id"] in tt:
                s["t"] = tt[s["id"]]
    return {"shops": shops[:12]}


SHOPS_JS = r"""<script>(function(){
var $=function(i){return document.getElementById(i)},W=window.AKSHOPW||'medical store',st=$('shopstat'),me=null,cur=null;
function say(t){st.textContent=t}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function mapq(q,ll){$('shopmap').src='https://www.google.com/maps?q='+encodeURIComponent(q)+(ll?'&ll='+ll+'&z=14':'&z=13')+'&output=embed'}
function show(q,ll,open,where){mapq(q,ll);$('shopres').hidden=false;$('shopopen').href=open;$('shopwhere').textContent=where;$('way').hidden=true;
 var m=($('medname').value||'').trim();$('shopmed').hidden=!m;$('shopmedn').textContent=m;say('');
 setTimeout(function(){$('shopres').scrollIntoView({behavior:'smooth',block:'start'})},60)}
function today(w){if(!w||!w.length)return '';var d=(new Date().getDay()+6)%7,x=w[d]||'';return x.replace(/^[^:]+:\s*/,'')}
function nav(s,mode){return 'https://www.google.com/maps/dir/?api=1'+(me?'&origin='+me:'')+'&destination='+s.lat+','+s.lon+
 (s.id?'&destination_place_id='+encodeURIComponent(s.id):'')+'&travelmode='+mode}
function way(s,f){cur=s;$('way').hidden=false;$('wayname').textContent=s.name;
 [].forEach.call(document.querySelectorAll('#waymodes button'),function(b){b.setAttribute('aria-pressed',b.dataset.f===f?'true':'false')});
 if(me)$('shopmap').src='https://www.google.com/maps?saddr='+me+'&daddr='+s.lat+','+s.lon+'&dirflg='+f+'&output=embed';
 $('waygo').href=nav(s,f==='w'?'walking':f==='b'?'bicycling':'driving');
 $('shopmap').scrollIntoView({behavior:'smooth',block:'center'})}
[].forEach.call(document.querySelectorAll('#waymodes button'),function(b){b.onclick=function(){if(cur)way(cur,b.dataset.f)}});
function list(shops){var out=$('shoplist');out.textContent='';if(!shops||!shops.length)return;
 shops.forEach(function(s){var c=el('div','shop');var top=el('div','between');top.appendChild(el('b','',s.name));
  top.appendChild(el('span','chip'+(s.open===true?' good':s.open===false?' bad':''),s.open===true?'Open now':s.open===false?'Closed now':'Hours not listed'));
  c.appendChild(top);
  var line=[];if(s.km!=null)line.push((s.t&&s.t.road_km?s.t.road_km:s.km).toFixed(1)+' km');if(s.addr)line.push(s.addr);
  if(line.length)c.appendChild(el('div','muted sm',line.join(' · ')));
  var td=today(s.week);if(td)c.appendChild(el('div','muted sm','Today: '+td));
  if(s.t){var tr=el('div','tt');[['car','🚗','Car'],['bike','🏍️','Bike or scooter'],['walk','🚶','Walk'],['run','🏃','Run']].forEach(function(m){
   if(s.t[m[0]]!=null){var x=el('span','',m[1]+' '+s.t[m[0]]+' min');x.title=m[2];x.setAttribute('aria-label',m[2]+': '+s.t[m[0]]+' min');tr.appendChild(x)}});
   c.appendChild(tr)}
  var row=el('div','row');
  if(s.phone){var a=el('a','btn sm','Call');a.href='tel:'+s.phone.replace(/[^0-9+]/g,'');row.appendChild(a)}
  var b=el('button','btn sm ghost','Show the way');b.type='button';b.onclick=function(){way(s,'d')};row.appendChild(b);
  c.appendChild(row);out.appendChild(c)});
 var m=($('medname').value||'').trim();say(shops.length+' shops, nearest first.'+(m?' Call to ask if they have '+m+'.':''))}
function api(qs){fetch('/api/shops?'+qs,{credentials:'same-origin'}).then(function(r){return r.ok?r.json():{}}).then(function(d){list(d.shops)}).catch(function(){})}
$('useloc').onclick=function(){
 if(!navigator.geolocation){say('This phone cannot share its location. Type your area below instead.');$('area').focus();return}
 say('Getting your location...');
 navigator.geolocation.getCurrentPosition(function(p){me=p.coords.latitude.toFixed(5)+','+p.coords.longitude.toFixed(5);
  show(W,me,'https://www.google.com/maps/search/'+encodeURIComponent(W)+'/@'+me+',15z','Near you');$('shoplist').textContent='';
  api('lat='+p.coords.latitude.toFixed(5)+'&lon='+p.coords.longitude.toFixed(5))},
 function(er){say(er&&er.code===1?'Location is turned off for this site. Allow it in your browser settings, or type your area below.':'Could not get your location. Switch on GPS and try again, or type your area below.');$('area').focus()},
 {enableHighAccuracy:true,timeout:20000,maximumAge:120000})};
$('areaform').onsubmit=function(e){e.preventDefault();var a=$('area').value.trim();if(!a){$('area').focus();return}
 var q=W+' near '+a;me=null;show(q,'','https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(q),a);$('shoplist').textContent='';
 api('q='+encodeURIComponent(a))};
})();</script>"""

A.CSS_PARTS.append("""
.shop{border-top:1px solid var(--line);padding:12px 0;display:flex;flex-direction:column;gap:4px}.shop:first-child{border-top:0}
.shop .row{margin-top:4px}.tt{display:flex;flex-wrap:wrap;gap:6px 12px;font-weight:700;font-size:14.5px}
#waymodes{display:flex;gap:6px;flex-wrap:wrap}#waymodes button[aria-pressed=true]{background:var(--accent);color:#fff}
""")


@app.get("/shops")
@A.authed
def shops():
    import ak_place
    word = "medical store" if ak_place.where_cc() in ("", "IN") else "pharmacy"  # the words Google understands there
    body = (
        '<h1>Find a medicine shop</h1>'
        '<div class="card form"><label>Medicine you need (optional)'
        f'<input id="medname" maxlength="80" autocomplete="off" placeholder="For example: Metformin 500" value="{esc(request.args.get("med", "")[:80])}"></label>'
        '<button type="button" class="btn" id="useloc">Find shops near me</button>'
        '<form id="areaform" class="row" style="gap:8px;margin:0"><input id="area" maxlength="80" aria-label="Area, town or city" '
        'placeholder="Or type your town or area" style="flex:1;min-width:0"><button class="btn ghost">Search</button></form>'
        '<div class="muted sm" id="shopstat" role="status">Tap Find shops near me to see the medical shops around you on the map.</div></div>'
        '<div id="shopres" class="card" hidden><h3>Medical shops</h3><div class="muted sm" id="shopwhere"></div>'
        '<div id="way" hidden style="margin-top:8px"><div class="sm"><span>The way to</span> <b id="wayname"></b></div>'
        '<div id="waymodes" style="margin-top:6px"><button type="button" class="btn sm ghost" data-f="d">🚗 Car or bike</button>'
        '<button type="button" class="btn sm ghost" data-f="w">🚶 Walk or run</button>'
        '<button type="button" class="btn sm ghost" data-f="b">🚲 Cycle</button>'
        '<a id="waygo" class="btn sm" target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps">Start in Google Maps</a></div>'
        '<div class="muted sm">The map shows the route and how long it takes.</div></div>'
        '<iframe id="shopmap" title="Map of medical shops" style="width:100%;height:380px;border:0;border-radius:14px;margin:8px 0"></iframe>'
        '<div id="shoplist"></div>'
        '<a id="shopopen" class="btn" target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps">Open in Google Maps</a>'
        '<p class="muted sm">Google Maps shows every shop, whether it is open now, its phone number and the way there.</p>'
        '<p class="sm" id="shopmed" hidden><span>Call the shop first and ask if they have</span> <b id="shopmedn"></b></p></div>'
        '<p class="muted sm">The map comes from Google Maps. The app cannot see what a shop has in stock, so please call first. '
        'Your location is used only for this search and is not saved by the app. It is sent to Google Maps to show the shops.</p>'
    )
    return A.page(body, "/meds", True, f'<script>window.AKSHOPW="{word}"</script>' + SHOPS_JS)
