"""📅 Medicine times in the phone's own calendar (improvement run 2026-12-21; idea from the redesigned Dr. Sulaiman Al
Habib app, which syncs reminders into the phone's calendar, and from patients whose web push does not arrive: iPhones
that have not added the app to the Home Screen, phones with battery savers, no internet).

On /meds a folded card "📅 Medicine times in my phone's calendar" (only when the patient has an active medicine with
a time) has one tick box, "Show the medicine names in my calendar" (on; untick it if other people see your calendar),
one button for a calendar file (.ics: iPhone, Samsung Calendar, Outlook) with one daily repeating event per dose time and
an alarm at that minute, and one button per dose time for Google Calendar (most Android phones; a daily repeating event).
The times are on the patient's own clock (A.my_tz(), like the medicine page). Nothing is stored and nothing is sent
anywhere: the file goes straight to the patient's phone. The app reminders stay the main way: only the app ticks doses.
"""
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from flask import g, redirect, request

import ak_app as A
import ak_home as H

app = A.app
MAX_TITLE = 110


def _hi():
    return request.cookies.get("akl", "en") == "hi"


def _slots(names=True):
    """{"08:00": [("Metformin", "500 mg"), …]} for the patient's active medicines (sorted by time)."""
    out = {}
    for m in A.db_get("medicines", order="created_at"):
        if not m.get("active"):
            continue
        for t in m.get("times") or []:
            out.setdefault(t, []).append((m.get("name") or "", m.get("dose") or ""))
    return dict(sorted(out.items()))


def _what(meds):
    return " + ".join((n + (" " + d if d else "")).strip() for n, d in meds)


def title(meds, names, hi=False):
    if not names:
        return "💊 दवा का समय (एके हेल्थकेयर)" if hi else "💊 Medicine time (AK Healthcare)"
    t = "💊 " + _what(meds)
    if len(t) > MAX_TITLE:
        t = t[:MAX_TITLE - 1].rstrip() + "…"
    return t + (" (एके हेल्थकेयर)" if hi else " (AK Healthcare)")


def details(meds, names, link, hi=False):
    lines = []
    if names:
        lines += ["• " + _what([m]) for m in meds]
    lines.append(("दवा लेकर एके हेल्थकेयर में ✓ लगाएँ: " if hi else "After you take it, tick it in AK Healthcare: ") + link)
    return "\n".join(lines)


def _esc(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """iCalendar lines are at most 75 bytes; longer ones go on with a space (never inside a letter)."""
    b = line.encode("utf-8")
    if len(b) <= 75:
        return [line]
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return [out[0]] + [" " + x for x in out[1:]]


def _vtimezone(tz):
    """A VTIMEZONE for zones with one offset all year (India, Nepal, the Gulf, …). Calendars know the others by name."""
    y = datetime.now(tz).year
    a, b = datetime(y, 1, 1, tzinfo=tz).utcoffset(), datetime(y, 7, 1, tzinfo=tz).utcoffset()
    if a != b:
        return []
    mins = int(a.total_seconds() // 60)
    off = ("+" if mins >= 0 else "-") + f"{abs(mins) // 60:02d}{abs(mins) % 60:02d}"
    return ["BEGIN:VTIMEZONE", f"TZID:{tz.key}", "BEGIN:STANDARD", "DTSTART:19700101T000000", f"TZOFFSETFROM:{off}",
            f"TZOFFSETTO:{off}", f"TZNAME:{datetime(y, 1, 1, tzinfo=tz).tzname() or off}", "END:STANDARD", "END:VTIMEZONE"]


def ics(slots, names, tz, uid_seed, host, link, hi=False, today=None):
    today = today or datetime.now(tz).date()
    fmt = lambda d: d.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AK Healthcare//Medicines//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:" + _esc("AK Healthcare: दवा" if hi else "AK Healthcare medicines"),
             f"X-WR-TIMEZONE:{tz.key}"] + _vtimezone(tz)
    for t, meds in slots.items():
        hh, mm = t.split(":")
        uid = hashlib.sha256(f"{uid_seed}|{t}".encode()).hexdigest()[:20]
        ttl = title(meds, names, hi)
        lines += ["BEGIN:VEVENT", f"UID:ak-med-{uid}@{host}", f"DTSTAMP:{fmt(datetime.now(timezone.utc))}",
                  f"DTSTART;TZID={tz.key}:{today.strftime('%Y%m%d')}T{hh}{mm}00", "DURATION:PT10M", "RRULE:FREQ=DAILY",
                  "SUMMARY:" + _esc(ttl), "DESCRIPTION:" + _esc(details(meds, names, link, hi)), f"URL:{link}",
                  "TRANSP:TRANSPARENT", "BEGIN:VALARM", "TRIGGER:PT0M", "ACTION:DISPLAY", "DESCRIPTION:" + _esc(ttl),
                  "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(x for line in lines for x in _fold(line)) + "\r\n"


def _link():
    """The app's /meds address; always https on the live site (behind Vercel the request itself says http)."""
    h = request.host
    return ("http://" if h.startswith(("127.0.0.1", "localhost")) else "https://") + h + "/meds"


def gcal_url(t, meds, names, tz, link, hi=False, today=None):
    """Google Calendar's 'add event' page for one dose time, repeating every day, on the patient's clock."""
    today = today or datetime.now(tz).date()
    hh, mm = (int(x) for x in t.split(":"))
    end_m = hh * 60 + mm + 10
    d = today.strftime("%Y%m%d")
    end = f"{d}T{min(end_m // 60, 23):02d}{(end_m % 60) if end_m < 1440 else 59:02d}00"
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": title(meds, names, hi), "dates": f"{d}T{hh:02d}{mm:02d}00/{end}",
        "ctz": tz.key, "recur": "RRULE:FREQ=DAILY", "details": details(meds, names, link, hi)})


def _names():
    return request.args.get("names") == "1"


@app.get("/meds/calendar.ics")
@A.authed
def meds_ics():
    slots = _slots()
    if not slots:
        return A.go("/meds", "Add a medicine with a time first.", True)
    tz = A.my_tz()
    link = _link()
    body = ics(slots, _names(), tz, g.user.get("id") or g.user.get("email") or "me", request.host, link, _hi())
    r = app.response_class(body, mimetype="text/calendar")
    r.headers["Content-Disposition"] = 'attachment; filename="ak-healthcare-medicine-times.ics"'
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/meds/gcal")
@A.authed
def meds_gcal():
    slots = _slots()
    t = request.args.get("t", "")
    if t not in slots:
        return A.go("/meds", "Add a medicine with a time first.", True)
    link = _link()
    return redirect(gcal_url(t, slots[t], _names(), A.my_tz(), link, _hi()))


def card(meds):
    """The folded card on /meds (nothing when no active medicine has a time)."""
    times = sorted({t for m in meds if m.get("active") for t in (m.get("times") or [])})
    if not times:
        return ""
    gbtn = "".join(f'<button class="btn ghost sm" name="t" value="{t}" formaction="/meds/gcal" formtarget="_blank">'
                   f'{A.t12(t)}</button>' for t in times)
    return (
        '<details class="card" id="medcal"><summary><h3>📅 Medicine times in my phone\'s calendar</h3></summary>'
        '<p class="sm">Your phone\'s own calendar then rings at each dose time, every day. It works without internet and '
        'on every phone, also on iPhone.</p>'
        '<form method="get" action="/meds/calendar.ics" class="form">'
        '<label class="tick-row" style="flex-direction:row;align-items:center;gap:8px"><input type="checkbox" name="names" '
        'value="1" checked style="width:auto"><span>Show the medicine names in my calendar</span></label>'
        '<p class="muted sm">Untick this if other people can see your calendar. It then only says “Medicine time”.</p>'
        '<button class="btn">📅 <span>Add to my calendar</span></button>'
        '<p class="muted sm">iPhone, Samsung Calendar and Outlook: open the file and tap Add all.</p>'
        '<p class="sm"><b>Google Calendar</b> <span>(most Android phones): tap each time and then Save.</span></p>'
        f'<div class="row medcal-g">{gbtn}</div></form>'
        '<p class="muted sm">Keep the app reminders on too: only the app can tick your doses. When you change a medicine '
        'or its time, add it again and delete the old one in your calendar.</p></details>'
    )


A.CSS_PARTS.append(".medcal-g{gap:8px;flex-wrap:wrap;margin:4px 0 10px}#medcal form>*{margin-block:8px}#medcal form>.btn{margin-block:6px 10px}")
HI_PAIRS = (
    ("📅 Medicine times in my phone's calendar", "📅 दवा का समय, फ़ोन के कैलेंडर में"),
    ("Your phone's own calendar then rings at each dose time, every day. It works without internet and on every phone, "
     "also on iPhone.", "तब आपके फ़ोन का अपना कैलेंडर हर दिन दवा के हर समय पर बजेगा। यह बिना इंटरनेट के भी चलता है, हर फ़ोन पर, "
     "आईफ़ोन पर भी।"),
    ("Show the medicine names in my calendar", "मेरे कैलेंडर में दवा के नाम दिखाएँ"),
    ("Untick this if other people can see your calendar. It then only says “Medicine time”.",
     "अगर आपका कैलेंडर दूसरे लोग भी देखते हैं, तो यह टिक हटा दें। तब उसमें बस “दवा का समय” लिखा आएगा।"),
    ("Add to my calendar", "मेरे कैलेंडर में जोड़ें"),
    ("iPhone, Samsung Calendar and Outlook: open the file and tap Add all.",
     "आईफ़ोन, सैमसंग कैलेंडर और आउटलुक: फ़ाइल खोलें और Add all दबाएँ।"),
    ("Google Calendar", "गूगल कैलेंडर"),
    ("(most Android phones): tap each time and then Save.", "(ज़्यादातर एंड्रॉयड फ़ोन): हर समय को दबाएँ, फिर Save दबाएँ।"),
    ("Keep the app reminders on too: only the app can tick your doses. When you change a medicine or its time, add it "
     "again and delete the old one in your calendar.",
     "ऐप के रिमाइंडर भी चालू रखें: खुराक पर ✓ सिर्फ़ ऐप में लगता है। जब आप कोई दवा या उसका समय बदलें, तो इसे फिर से "
     "जोड़ें और कैलेंडर से पुराना हटा दें।"),
    ("Add a medicine with a time first.", "पहले समय के साथ एक दवा जोड़ें।"),
    ("Add a medicine", "दवा जोड़ें"),
    ("Mon", "सोम"), ("Tue", "मंगल"), ("Wed", "बुध"), ("Thu", "गुरु"), ("Fri", "शुक्र"), ("Sat", "शनि"), ("Sun", "रवि"),
)


def _merge():
    """Add our Hindi only where the app has none yet (existing wording wins)."""
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
