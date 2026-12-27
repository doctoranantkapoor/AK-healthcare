"""Tap-a-time booking (2026-12-14). Practo, Apollo 24|7, Zocdoc and Doctolib show a row of days and the doctor's free
times; we used to show a date-and-time box. Now every booking form (video call, clinic visit, "Change date or time")
shows:
- a row of 3 days: today, tomorrow and the day after (owner 2026-12-14; "Today 15 Dec · 8 free"), then the free times of that day as buttons:
  only 10 times a day in two groups of 5 (owner 2026-12-14, `TIMES`: 11:00 AM-1:00 PM and 3:00-5:00 PM India time, every 30 minutes);
- times another patient already booked are greyed out (`busy()` reads the database function `busy_times()`, which gives
  only the doctor and the start time, never who booked);
- patients outside India see "You are not in India. Show the times in: India time | Your time New York";
- "Another time" keeps the old date-and-time box (no-JS phones see only that box).
The database refuses two bookings for one doctor less than 15 minutes apart (`bookings_no_clash`, migration
20261214090000), so two patients pressing Book together can't both get a time. An unpaid booking holds its time for
30 minutes; `clash()` is checked again when the payment starts, in case someone took the time after that.
Doctor cards show "Next free: Today, 4:30 PM" (`next_free_html`).
The picked time goes to the server as `slot` (India time, "2026-12-15T10:30"); `when()` reads it (or the old box).
"""
import json
import time
from datetime import datetime, timedelta

from flask import request

import ak_app as A
from ak_app import esc

STEP = 15                       # minutes between the times shown
# owner 2026-12-14: "बुकिंग में 5 स्लॉट आफ्टरनून के होंगे और 5 स्लॉट इवनिंग के होंगे बस", then "11 to 5 PM" -> these 10 times
# a day, per doctor (India time), in two groups of 5. The database has the same list (bookings_no_clash); change both
# together. Staff on /manage may use any time.
TIMES = ((11, 0), (11, 30), (12, 0), (12, 30), (13, 0), (15, 0), (15, 30), (16, 0), (16, 30), (17, 0))
GROUPS = (("11 AM to 1 PM", 0, 14), ("3 PM to 5 PM", 14, 24))   # (heading, from hour, to hour) for the buttons
TIMES_LINE = "Times: Monday to Saturday, 11:00 AM to 1:00 PM and 3:00 to 5:00 PM (India time). Closed on Sunday."
CLOSED = {6}                    # owner 2026-12-27: closed on Sunday (the clinic's pad: "रविवार बन्द"); Python weekday(), Monday = 0.
                                # The database refuses Sunday too (bookings_no_clash, scan_bookings_guard). Staff may still book it.
CLOSED_LINE = "Closed on Sunday."
SUN_MSG = "The clinic is closed on Sunday. Please pick another day."   # also the database's refusal
AHEAD = 2                       # owner 2026-12-14: patients book only today, tomorrow or the day after
DAYS = AHEAD + 1                # days shown in the row
GAP = timedelta(minutes=15)     # same as bookings_no_clash in the database
HOLD_NOTE = "That time is already booked"
_CACHE = {"t": 0.0, "rows": {}}
CACHE_SECS = 20


def busy(except_id=None, fresh=True):
    """{doctor name: [start times]} of bookings that hold a time. {} when the database can't be reached
    (the database still refuses a double booking)."""
    if not fresh and except_id is None and time.time() - _CACHE["t"] < CACHE_SECS:
        return _CACHE["rows"]
    body = {"p_except": int(except_id)} if except_id else {}
    try:
        r = A.http("POST", "/rest/v1/rpc/busy_times", None, data=json.dumps(body))
        rows = r.json() if r.ok else None
    except Exception:
        rows = None
    if rows is None:
        return _CACHE["rows"] if except_id is None else {}
    out = {}
    for x in rows:
        try:
            out.setdefault(x["doctor"], []).append(A.parse_ts(x["starts_at"]))
        except (KeyError, TypeError, ValueError):
            continue
    if except_id is None:
        _CACHE.update(t=time.time(), rows=out)
    return out


def grid(day):
    """The times of one India day that patients can book (`TIMES`)."""
    return [datetime(day.year, day.month, day.day, h, m, tzinfo=A.TZ) for h, m in TIMES]


def on_grid(d):
    t = d.astimezone(A.TZ)
    return (t.hour, t.minute) in TIMES


def closed(day):
    """The clinic is closed on this India date (Sunday)."""
    return day.weekday() in CLOSED


def is_closed(d):
    return closed(d.astimezone(A.TZ).date())


def taken(t, times):
    return any(abs(b - t) < GAP for b in times)


def earliest():
    """The first time that can still be booked (the server accepts 10 minutes ahead; the buttons start at 15)."""
    return A.now() + timedelta(minutes=15)


def days():
    today = A.now().date()
    return [today + timedelta(days=i) for i in range(DAYS)]


PICK_MSG = "Please tap a free time. You can book only today, tomorrow or the day after."
FAR_NOTE = "today, tomorrow or the day after"   # in the database's refusal too (bookings_no_clash)


def too_far(d):
    """Owner 2026-12-14: a patient can book today, tomorrow or the day after (India dates), nothing later."""
    return d.astimezone(A.TZ).date() > A.now().date() + timedelta(days=AHEAD)


def key(t):
    return t.astimezone(A.TZ).strftime("%Y-%m-%dT%H:%M")


def next_free(doctor, b=None):
    times = (busy(fresh=False) if b is None else b).get(doctor, [])
    lo = earliest()
    for d in days():
        if closed(d):
            continue
        for t in grid(d):
            if t >= lo and not taken(t, times):
                return t
    return None


def nice(t):
    """'Today, 4:30 PM' / 'Tomorrow, 9:00 AM' / 'Wed 16 Dec, 9:00 AM' (India time; words in their own spans for Hindi)."""
    t = t.astimezone(A.TZ)
    d = (t.date() - A.now().date()).days
    hm = t.strftime("%I:%M %p").lstrip("0")
    if d == 0:
        return f"<span>Today</span>, <span>{hm}</span>"
    if d == 1:
        return f"<span>Tomorrow</span>, <span>{hm}</span>"
    return f"<span>{t.strftime('%a')} {t.day} {t.strftime('%b')}, {hm}</span>"


def next_free_html(dkey):
    """Small line for a doctor card: 'Next free: Today, 4:30 PM' (or nothing when no time is free in the 3 days)."""
    import ak_doctors
    name = ak_doctors.DOCS.get(dkey, ("",))[0]
    t = next_free(name) if name else None
    if not t:
        return ""
    return f'<span class="nextfree"><span class="nf-dot" aria-hidden="true"></span><span>Next free:</span> <b>{nice(t)}</b></span>'


def clash(b):
    """True when another booking now holds this booking's time (it was left unpaid for over 30 minutes and someone
    else booked the same time). Checked when the payment starts."""
    try:
        mine = A.parse_ts(b["starts_at"])
    except (KeyError, TypeError, ValueError):
        return False
    return taken(mine, busy(except_id=b["id"]).get(b["doctor"], []))


def when(staff=False):
    """The time picked on a booking form: the tapped time (`slot`, India time) or the old box (`when`). None if wrong
    or, for patients, later than the day after tomorrow (staff moving a booking on /manage may go further)."""
    d = _when()
    if d and not staff and (too_far(d) or not on_grid(d) or is_closed(d)):
        return None
    return d


def why():
    """What to tell a patient whose picked time was refused by when()."""
    d = _when()
    return SUN_MSG if d and is_closed(d) else PICK_MSG


def refused(msg):
    """The words for a booking the database refused because of the day (None for any other refusal)."""
    if "closed on Sunday" in msg:
        return SUN_MSG
    if FAR_NOTE in msg:
        return PICK_MSG
    return None


def _when():
    s = (request.form.get("slot") or "").strip()
    if not s:
        return A.valid_when(request.form.get("when", ""))
    try:
        d = datetime.strptime(s, "%Y-%m-%dT%H:%M").replace(tzinfo=A.TZ)
    except ValueError:
        return None
    n = A.now()
    if not on_grid(d):
        return None
    if d < n + timedelta(minutes=10) or d > n + timedelta(days=90):
        return None
    return d


def picker(doctors, current=None, except_id=None, docsel=None, go=None, busy_rows=None):
    """The day row and time buttons. `doctors` = {form value: doctor name}; with `docsel` (the name of the doctor
    select on the form) the times follow that select, otherwise the first doctor is used. `current` = the booking's own
    time when moving it (shown as "Booked now"). `go` = [(label, fee text, address)]: no form, a tapped time shows one
    button per way to see the doctor (the doctor's page), each opening that booking form with the time already picked.
    A time in the address (`?slot=`) is picked already. Drawn by SLOT_JS; hidden until the script runs.
    `busy_rows` = {name: [taken times]} instead of the doctors' bookings (X-ray and ultrasound use their own, ak_scans)."""
    b = busy_rows if busy_rows is not None else busy(except_id=except_id)
    lo = earliest()
    ds = days()
    pre = (request.args.get("slot") or "")[:16]
    data = {
        "days": [{"d": d.isoformat(), "w": d.strftime("%a"), "n": d.day, "m": d.strftime("%b"),
                  "r": ("Today" if i == 0 else "Tomorrow" if i == 1 else ""), "c": int(closed(d))} for i, d in enumerate(ds)],
        "grid": [t.strftime("%H:%M") for t in grid(ds[0])],
        "groups": GROUPS,
        "min": key(lo),
        "taken": {},
        "docs": doctors,
        "cur": key(current) if current else "",
        "pre": pre if len(pre) == 16 else "",
        "shut": SUN_MSG,
    }
    for name in dict.fromkeys(doctors.values()):
        times = b.get(name, [])
        data["taken"][name] = [key(t) for d in ds if not closed(d) for t in grid(d) if t >= lo and taken(t, times)]
    js = json.dumps(data, separators=(",", ":"))
    sel = f' data-docsel="{esc(docsel)}"' if docsel else ""
    gos = ""
    if go:
        gos = '<div class="sp-go" hidden>' + "".join(
            f'<a class="btn{" ghost" if i else ""}" data-base="{esc(h)}" href="{esc(h)}"><span>{lab}</span>&nbsp;· {fee}</a>'
            for i, (lab, fee, h) in enumerate(go)) + "</div>"
    return (
        f'<div class="slotpick" hidden data-sp="{esc(js)}"{sel}>'
        '<input type="hidden" name="slot" value="">'
        '<div class="sp-away" hidden><p><span>You are not in India.</span> <span>Show the times in:</span></p>'
        '<span class="sp-mode" role="group"></span></div>'
        f'<div class="sp-lbl">Pick a day</div><p class="sp-note muted sm"><span>You can book only today, tomorrow or the day after.</span> <span>{CLOSED_LINE}</span></p>'
        '<div class="sp-days" role="group" aria-label="Pick a day"></div>'
        '<div class="sp-lbl">Pick a time <small class="muted sp-tz">(India time)</small></div>'
        '<div class="sp-body"></div>'
        '<p class="sp-pick" aria-live="polite" hidden><span>You picked:</span> <b></b></p>'
        f'{gos}<p class="sp-err" role="alert" hidden>Tap a time first.</p>'
        '</div>'
    )


def other_box(label_html):
    """The old date-and-time box, folded under "Another time" once the buttons are drawn."""
    return f'<details class="sp-other" open><summary class="link sm">Another time</summary>{label_html}</details>'


SLOT_JS = r"""<script>(function(){
function p2(n){return (n<10?'0':'')+n}
function ap(h,m){return ((h%12)||12)+':'+p2(m)+' '+(h<12?'AM':'PM')}
function ampm(hm){return ap(+hm.slice(0,2),+hm.slice(3))}
var away=new Date().getTimezoneOffset()!==-330,city='';
try{city=(Intl.DateTimeFormat().resolvedOptions().timeZone||'').split('/').pop().replace(/_/g,' ')}catch(e){}
var MO=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],WN=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
function local(k){var m=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(k);return new Date(Date.UTC(+m[1],m[2]-1,+m[3],+m[4],+m[5])-330*60000)}
function locLabel(k,day){var d=local(k),s=ap(d.getHours(),d.getMinutes()),ld=d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate());return ld===day?s:WN[d.getDay()]+' '+s}
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
document.querySelectorAll('.slotpick').forEach(function(box){
 var D;try{D=JSON.parse(box.getAttribute('data-sp'))}catch(e){return}
 var form=box.closest('form'),inp=box.querySelector('input[name=slot]'),row=box.querySelector('.sp-days'),body=box.querySelector('.sp-body'),
  pick=box.querySelector('.sp-pick'),err=box.querySelector('.sp-err'),gos=box.querySelector('.sp-go'),other=form&&form.querySelector('.sp-other'),
  oin=other&&other.querySelector('input'),sel=box.getAttribute('data-docsel'),mode=box.querySelector('.sp-mode'),aw=box.querySelector('.sp-away'),
  tzl=box.querySelector('.sp-tz'),mine=false,cur=0;
 function doc(){if(sel&&form&&form.elements[sel]){var v=form.elements[sel].value;if(D.docs[v])return D.docs[v]}for(var k in D.docs)return D.docs[k]}
 function tk(){return D.taken[doc()]||[]}
 function shut(day){return D.days.some(function(x){return x.d===day&&x.c})}
 function ok(k){return k>=D.min&&k!==D.cur&&tk().indexOf(k)<0&&!shut(k.slice(0,10))}
 function free(day){if(shut(day))return 0;var n=0;D.grid.forEach(function(g){if(ok(day+'T'+g))n++});return n}
 function first(){for(var i=0;i<D.days.length;i++)if(free(D.days[i].d))return i;return -1}
 function show(k){if(!k){pick.hidden=true;if(gos)gos.hidden=true;return}
  var d=D.days.filter(function(x){return x.d===k.slice(0,10)})[0];
  pick.querySelector('b').textContent=(d?d.w+' '+d.n+' '+d.m:k.slice(0,10))+', '+ampm(k.slice(11));pick.hidden=false;
  var y=pick.querySelector('.sp-yt');if(away){if(!y){y=el('span','sp-yt');pick.appendChild(y)}y.textContent='';y.appendChild(el('span',null,'Your time'));
   var dd=local(k);y.appendChild(document.createTextNode(': '+WN[dd.getDay()]+' '+dd.getDate()+' '+MO[dd.getMonth()]+', '+ap(dd.getHours(),dd.getMinutes())))}
  if(gos){gos.hidden=false;gos.querySelectorAll('a[data-base]').forEach(function(a){var u=a.getAttribute('data-base'),h=u.indexOf('#');
   a.href=(h<0?u:u.slice(0,h))+(u.indexOf('?')<0?'?':'&')+'slot='+encodeURIComponent(k)+(h<0?'':u.slice(h))})}}
 function choose(k){inp.value=k;if(oin)oin.value='';err.hidden=true;show(k);
  body.querySelectorAll('.sp-t').forEach(function(x){x.setAttribute('aria-pressed',x.getAttribute('data-k')===k?'true':'false')})}
 function days(){row.textContent='';D.days.forEach(function(x,i){var n=free(x.d);
   var b=el('button','sp-day'+(n?'':' full'));b.type='button';b.setAttribute('aria-pressed',i===cur?'true':'false');
   b.appendChild(el('small',null,x.r||x.w));b.appendChild(el('b',null,String(x.n)));b.appendChild(el('small',null,x.m));
   var f=el('i');if(n){f.appendChild(el('b',null,String(n)));f.appendChild(document.createTextNode(' '));f.appendChild(el('span',null,'free'))}else f.appendChild(el('span',null,x.c?'Closed':'Full'));
   b.appendChild(f);b.onclick=function(){cur=i;days();times()};row.appendChild(b)})}
 function times(){body.textContent='';var day=D.days[cur].d,t=tk(),any=false;
  if(D.days[cur].c){body.appendChild(el('p','muted sm sp-shut',D.shut));return}
  (D.groups||[['Morning',0,12],['Afternoon',12,17],['Evening',17,24]]).forEach(function(g){var wrap=el('div','sp-times'),n=0;
   D.grid.forEach(function(hm){var h=+hm.slice(0,2);if(h<g[1]||h>=g[2])return;var k=day+'T'+hm;if(k<D.min)return;
    var b=el('button','sp-t',mine?locLabel(k,day):ampm(hm));b.type='button';b.setAttribute('data-k',k);n++;
    if(k===D.cur){b.disabled=true;b.classList.add('now');b.title='Booked now'}
    else if(t.indexOf(k)>=0){b.disabled=true;b.classList.add('gone')}else any=true;
    b.setAttribute('aria-pressed',inp.value===k?'true':'false');b.onclick=function(){choose(k)};wrap.appendChild(b)});
   if(n){if(!mine)body.appendChild(el('div','sp-grp',g[0]));body.appendChild(wrap)}});
  if(!any)body.appendChild(el('p','muted sm','No free times on this day. Pick another day.'))}
 function yours(e,pre,post){e.textContent='';e.appendChild(document.createTextNode(pre));e.appendChild(el('span',null,'Your time'));
  if(city)e.appendChild(document.createTextNode(' '+city));if(post)e.appendChild(document.createTextNode(post))}
 if(away&&mode&&aw){aw.hidden=false;[0,1].forEach(function(i){var b=el('button','sp-m');b.type='button';b.setAttribute('aria-pressed',i?'false':'true');
  if(i)yours(b,'','');else b.appendChild(el('span',null,'India time'));
  b.onclick=function(){mine=!!i;mode.querySelectorAll('.sp-m').forEach(function(x,j){x.setAttribute('aria-pressed',j===i?'true':'false')});
   if(tzl){if(mine)yours(tzl,'(',')');else{tzl.textContent='';tzl.appendChild(el('span',null,'(India time)'))}}times()};mode.appendChild(b)})}
 var f=first();cur=f<0?0:f;
 if(D.pre&&ok(D.pre)){D.days.forEach(function(x,i){if(x.d===D.pre.slice(0,10))cur=i});inp.value=D.pre}
 days();times();if(inp.value)choose(inp.value);box.hidden=false;
 if(other){other.open=false;other.hidden=true;if(oin){oin.required=false;oin.value='';oin.dispatchEvent(new Event('input'));oin.addEventListener('input',function(){inp.value='';show('');
  body.querySelectorAll('.sp-t').forEach(function(x){x.setAttribute('aria-pressed','false')})})}}
 if(sel&&form&&form.elements[sel])form.elements[sel].addEventListener('change',function(){inp.value='';show('');if(!free(D.days[cur].d)){var x=first();if(x>=0)cur=x}days();times()});
 if(form)form.addEventListener('submit',function(e){if(!inp.value&&!(oin&&oin.value)){e.preventDefault();err.hidden=false;box.scrollIntoView({block:'center'})}});
 if(D.pre&&inp.value&&form&&location.hash==='#book')setTimeout(function(){box.scrollIntoView({block:'center'})},50);
})})();</script>"""

A.CSS_PARTS.append("""
.slotpick{margin:2px 0 4px}
.sp-top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.sp-lbl{font-weight:700;font-size:14px;margin:8px 0 6px;display:block}.sp-top .sp-lbl{margin-bottom:6px}
.sp-lbl small{font-weight:500}
.sp-note{margin:-4px 0 8px}
.sp-days{display:flex;gap:8px;overflow-x:auto;padding:2px 2px 8px;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch}
.sp-day{flex:0 0 auto;min-width:66px;border:1.5px solid var(--line);border-radius:14px;background:#fff;padding:7px 6px 6px;text-align:center;font:inherit;color:inherit;cursor:pointer;scroll-snap-align:start;line-height:1.15}
.sp-day small{display:block;font-size:12px;color:var(--muted);font-weight:600}
.sp-day>b{display:block;font-size:19px;margin:1px 0}
.sp-day i{display:block;font-style:normal;font-size:11.5px;color:#5C1029;margin-top:3px;font-weight:600}
.sp-day.full{opacity:.55}.sp-day.full i{color:var(--muted)}
.sp-shut{margin:6px 0 2px}
.sp-day[aria-pressed=true]{border-color:var(--accent);background:#FBEEF2;box-shadow:0 0 0 2px #FBEEF2}
.sp-grp{font-size:12.5px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin:10px 0 6px}
.sp-times{display:grid;grid-template-columns:repeat(auto-fill,minmax(82px,1fr));gap:8px}
.sp-t{border:1.5px solid var(--line);border-radius:10px;background:#fff;color:inherit;padding:9px 2px;font:inherit;font-size:14px;font-weight:600;cursor:pointer;min-height:42px}
.sp-t:hover:not(:disabled){border-color:var(--accent)}
.sp-t[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:#fff}
.sp-t.gone{background:#F8F4F3;color:#B4A6AB;text-decoration:line-through;cursor:not-allowed;border-style:dashed}
.sp-t.now{background:#FFF8F4;color:#5C1029;border-color:#EEDFE0;cursor:default}
.sp-pick{margin:10px 0 0;font-size:14px}.sp-pick .sp-yt{display:block;color:var(--muted);font-size:13px}
.sp-err{margin:8px 0 0;color:#6E1534;font-weight:600;font-size:14px}
.sp-go{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.sp-away{background:#FFF8F4;border:1px solid #EEDFE0;border-radius:12px;padding:9px 10px;margin:2px 0 6px}
.sp-away p{margin:0 0 7px;font-size:13.5px}
.sp-mode{display:flex;border:1.5px solid var(--line);border-radius:999px;overflow:hidden;background:#fff}
.sp-m{flex:1 1 0;border:0;background:#fff;font:inherit;font-size:13.5px;font-weight:700;padding:8px 8px;color:inherit;cursor:pointer}
.sp-m[aria-pressed=true]{background:var(--accent);color:#fff}
.sp-other{margin-top:8px}.sp-other summary{cursor:pointer;list-style:none;display:inline-block;margin-bottom:4px}
.sp-other summary::-webkit-details-marker{display:none}
.nextfree{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;color:#5C1029;background:#FFF8F4;border:1px solid #EEDFE0;border-radius:999px;padding:2px 9px;margin-top:4px;width:max-content;max-width:100%}
.nextfree b,.bk-who .nextfree b,.dochead .nextfree b{font-weight:700;font-size:12.5px;line-height:1.3;display:inline}
.nextfree span,.bk-who .nextfree span{display:inline;font-size:inherit;color:inherit;white-space:nowrap}.nf-dot{width:7px;height:7px;border-radius:50%;background:var(--accent);flex:none}
""")

# The picker's words (also listed here so other languages can be made from them: ak_lang reads the app's strings).
WORDS = (
    ("Pick a day", "दिन चुनें"), ("Pick a time", "समय चुनें"), ("(India time)", "(भारत का समय)"),
    ("Today", "आज"), ("Tomorrow", "कल"), ("free", "खाली"), ("Full", "भरा है"),
    ("Morning", "सुबह"), ("Afternoon", "दोपहर"), ("Evening", "शाम"),
    ("Mon", "सोम"), ("Tue", "मंगल"), ("Wed", "बुध"), ("Thu", "गुरु"), ("Fri", "शुक्र"), ("Sat", "शनि"), ("Sun", "रवि"),
    ("Jan", "जनवरी"), ("Feb", "फ़रवरी"), ("Mar", "मार्च"), ("Apr", "अप्रैल"), ("May", "मई"), ("Jun", "जून"),
    ("Jul", "जुलाई"), ("Aug", "अगस्त"), ("Sep", "सितंबर"), ("Oct", "अक्टूबर"), ("Nov", "नवंबर"), ("Dec", "दिसंबर"),
    ("Another time", "कोई और समय"),
    ("You can book only today, tomorrow or the day after.", "आप सिर्फ़ आज, कल या परसों की बुकिंग कर सकते हैं।"),
    ("Please tap a free time. You can book only today, tomorrow or the day after.", "कोई खाली समय दबाएँ। आप सिर्फ़ आज, कल या परसों की बुकिंग कर सकते हैं।"), ("India time", "भारत का समय"),
    ("You are not in India.", "आप भारत में नहीं हैं।"), ("Show the times in:", "समय दिखाएँ:"), ("Your time", "आपका समय"),
    ("You picked:", "आपने चुना:"), ("Tap a time first.", "पहले कोई समय दबाएँ।"), ("Booked now", "अभी यही बुक है"),
    ("No free times on this day. Pick another day.", "इस दिन कोई समय खाली नहीं है। कोई और दिन चुनें।"),
    ("Closed", "बंद"), (CLOSED_LINE, "रविवार को क्लिनिक बंद रहता है।"),
    (SUN_MSG, "रविवार को क्लिनिक बंद रहता है। कोई और दिन चुनें।"),
    ("Next free:", "अगला खाली समय:"),
    # booking forms
    ("Tap a free day and time.", "खाली दिन और समय दबाएँ।"),
    ("Choose the doctor, tap a free time, then pay. It is confirmed automatically once the payment goes through. You can change the time later without paying again.",
     "डॉक्टर चुनें, खाली समय दबाएँ, फिर पैसे दें। पैसे जाते ही बुकिंग अपने आप पक्की हो जाती है। बाद में बिना दोबारा पैसे दिए समय बदल सकते हैं।"),
    ("Choose the doctor, tap a free time, then pay. The clinic then confirms it. You can change the time later without paying again.",
     "डॉक्टर चुनें, खाली समय दबाएँ, फिर पैसे दें। फिर क्लिनिक बुकिंग पक्की करता है। बाद में बिना दोबारा पैसे दिए समय बदल सकते हैं।"),
    # the doctor's page (/doctors/<anil|sid>)
    ("Book a time", "समय बुक करें"), ("Book this doctor for", "इन परेशानियों में दिखाएँ"),
    ("Video call inside this app", "इसी ऐप में वीडियो कॉल"),
    ("10 minutes, from your phone or computer. No WhatsApp or phone line needed.", "10 मिनट, अपने फ़ोन या कंप्यूटर से। व्हाट्सऐप या फ़ोन कॉल की ज़रूरत नहीं।"),
    ("Kapoor Clinic, Palia Kalan.", "कपूर क्लिनिक, पलिया कलाँ।"),
    ("Free chat for 7 days after your visit", "दिखाने के बाद 7 दिन तक फ़्री चैट"),
    ("Write or send a voice message to the doctor.", "डॉक्टर को लिखकर या बोलकर मैसेज भेजें।"),
    ("Prescription in the app", "पर्चा ऐप में"),
    ("The doctor's notes and medicines, with reminders for each dose.", "डॉक्टर की बातें और दवाएँ, हर खुराक की याद के साथ।"),
    ("Share this doctor", "यह डॉक्टर शेयर करें"), ("Link copied", "लिंक कॉपी हो गया"),
    (TIMES_LINE, "समय: सोमवार से शनिवार, सुबह 11 से दोपहर 1 बजे, और दोपहर 3 से शाम 5 बजे (भारत का समय)। रविवार बंद।"),
    ("11 AM to 1 PM", "सुबह 11 से दोपहर 1 बजे"),
    ("3 PM to 5 PM", "दोपहर 3 से शाम 5 बजे"),
    ("Questions", "सवाल"),
    ("How do I book this doctor?", "इन डॉक्टर की बुकिंग कैसे करें?"),
    ("Tap a free day and time above, then choose a video call or a clinic visit and pay in the app.",
     "ऊपर खाली दिन और समय दबाएँ, फिर वीडियो कॉल या क्लिनिक चुनें और ऐप में पैसे दें।"),
    ("The booking is confirmed as soon as the payment goes through.", "पैसे जाते ही बुकिंग पक्की हो जाती है।"),
    ("The clinic confirms it once your payment is checked.", "पैसे देखकर क्लिनिक बुकिंग पक्की करता है।"),
    ("How does the video call work?", "वीडियो कॉल कैसे होती है?"),
    ("At your time, open the booking and tap Start video call. The doctor answers inside this app, so you don't need WhatsApp or a phone line. A consultation is 10 minutes.",
     "अपने समय पर बुकिंग खोलें और “वीडियो कॉल शुरू करें” दबाएँ। डॉक्टर इसी ऐप में जवाब देते हैं, व्हाट्सऐप या फ़ोन कॉल की ज़रूरत नहीं। डॉक्टर 10 मिनट देखते हैं।"),
    ("Where is the clinic?", "क्लिनिक कहाँ है?"),
    ("Can I change or cancel my booking?", "क्या बुकिंग बदल या कैंसिल हो सकती है?"),
    ("Yes. You can move it to another free time at no cost. If you cancel 24 hours or more before, you get your money back in full.",
     "हाँ। किसी और खाली समय पर बिना पैसे के बदल सकते हैं। 24 घंटे या उससे पहले कैंसिल करें तो पूरे पैसे वापस मिलते हैं।"),
    ("Can I ask the doctor something after my visit?", "दिखाने के बाद क्या डॉक्टर से कुछ पूछ सकते हैं?"),
    ("Yes. After a paid appointment, you can write or send a voice message to the doctor in the app for 7 days.",
     "हाँ। पैसे देकर दिखाने के बाद 7 दिन तक ऐप में डॉक्टर को लिखकर या बोलकर मैसेज भेज सकते हैं।"),
    ("What if it is an emergency?", "इमरजेंसी हो तो क्या करें?"),
    ("Do not wait for a booking. Call 108 now.", "बुकिंग का इंतज़ार न करें। अभी 108 पर कॉल करें।"),
    ("Add your qualifications, experience, languages and a few lines about you, so patients know who they are booking.",
     "अपनी डिग्री, अनुभव, भाषाएँ और अपने बारे में दो लाइन लिखें, ताकि मरीज़ जानें कि वे किसे दिखा रहे हैं।"),
    ("That time is already booked. Please pick another time.", "यह समय पहले से बुक है। कोई और समय चुनें।"),
    ("Someone else booked this time while this booking was waiting for payment. Please pick a new time under Change date or time, then pay.",
     "पैसे देने से पहले यह समय किसी और ने बुक कर लिया। नीचे “दिन या समय बदलें” में नया समय चुनें, फिर पैसे दें।"),
)
import ak_home  # noqa: E402
ak_home.HI = json.dumps({**json.loads(ak_home.HI), **{ak_home._hash(en): hi for en, hi in WORDS}}, ensure_ascii=False, separators=(",", ":"))
