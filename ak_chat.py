"""Doctor chat: typed and voice messages between a patient and the doctor(s) they booked.

Owner's rules: the chat appears only AFTER the appointment (in-person visit or telehealth video call) has taken place
and it is paid (online, or confirmed by the clinic). An appointment with Dr. Anil Kapoor opens a chat with Dr. Anil
only; with Dr. Siddharth Kapoor, only Dr. Siddharth; both -> both. The patient can send messages for 7 days after
the appointment time; the chat history stays readable and the doctor can always reply.
Owner's rule (2026-12-07): every owner account can READ every patient chat (both doctors) and gets the new-message
notification, but only the doctor the patient wrote to can ANSWER (Dr. Anil Kapoor = his Yahoo and Gmail accounts,
Dr. Siddharth Kapoor = both spellings of his Gmail). All of this is enforced in the database
(`doctor_chat` policies, `chat_unlocked`, `chat_open`, `chat-audio` storage policies); this file is the app screens.

Layout: one screen at a time on phones, two panes (chat list + conversation) on tablets and computers.
"""
import json
import re
import secrets
from datetime import timedelta

from flask import g, request

import ak_app as A
from ak_calls import api, jresp, push_to, rpc  # noqa: F401  (jresp kept for symmetry)

app = A.app
esc = A.esc
DOCS = {"anil": ("Dr. Anil Kapoor", "Doctor", "kapoor.anil23@yahoo.com"),
        "sid": ("Dr. Siddharth Kapoor", "Dentist", "doctorsiddarthkapoor@gmail.com")}
# every account that belongs to each doctor (same list as staff_doctor() in SQL). Owner's decision 2026-12-07: both
# "Anil Kapoor" accounts are Dr. Anil Kapoor; Dr. Anant Kapoor's account is an owner but not one of the two doctors.
# Dr. Siddharth signs in with either spelling.
DOC_EMAILS = {"anil": ("kapoor.anil23@yahoo.com", "kapoorartianil508@gmail.com"),
              "sid": ("doctorsiddarthkapoor@gmail.com", "doctorsiddharthkapoor@gmail.com")}
EMAIL_DOC = {e: k for k, emails in DOC_EMAILS.items() for e in emails}
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# a clinic chat address: /chat/p/<patient id>_<anil|sid> (the doctor part may be left out by that doctor)
KEY_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:_(anil|sid))?")
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"}
MAX_VOICE = 300  # seconds
SEND_DAYS = 7  # the patient can send messages for this many days after the appointment (same as chat_open in SQL)


def send_days():
    """Members can send for longer (SQL chat_open uses member_chat_days)."""
    try:
        import ak_member
        return ak_member.chat_days()
    except Exception:
        return SEND_DAYS


def my_doctor():
    """The doctor this signed-in account is (owner accounts only), else None."""
    return EMAIL_DOC.get((g.user.get("email") or "").lower())


def is_owner():
    """Owner accounts read every patient chat; only the matching doctor answers."""
    return (g.user.get("email") or "").lower() in A.OWNER_EMAILS


def push_doc(doc, data, ttl=86400):
    """Notify every account of one doctor."""
    return sum(push_to(e, data, ttl=ttl) for e in DOC_EMAILS.get(doc, ()))


def doc_of(b):
    d = (b.get("doctor") or "").lower()
    return "sid" if "siddharth" in d else "anil" if "anil" in d else None


def paid(b):
    """Money received (mirrors chat_unlocked): paid online/at the clinic, or confirmed without a pay-later promise."""
    return b.get("kind") in ("appointment", "video") and b.get("status") != "cancelled" and bool(
        b.get("paid_at") or (b.get("status") == "confirmed" and not b.get("pay_later")))


def counts(b):
    """Paid, and the appointment time has come (mirrors chat_unlocked in SQL)."""
    return bool(paid(b) and A.parse_ts(b["starts_at"]) <= A.now())


def patient_access(bookings):
    """{doctor: can_send} for the doctors this patient may chat with (mirrors chat_unlocked / chat_open in SQL)."""
    n = A.now()
    out = {}
    for b in bookings:
        d = doc_of(b)
        if d and counts(b):
            out[d] = out.get(d, False) or n <= A.parse_ts(b["starts_at"]) + timedelta(days=send_days())
    return out


def initials(name):
    parts = [p for p in re.split(r"\s+", (name or "").replace("Dr.", "").strip()) if p]
    return esc("".join(p[0] for p in parts[:2]).upper() or "P")


def when_text(ts):
    d = A.parse_ts(ts)
    n = A.now()
    return d.strftime("%I:%M %p").lstrip("0") if d.date() == n.date() else d.strftime("%d %b")


# ------------------------------------------------------------------ data
def reads():
    return {(r["patient_id"], r["doctor"]): r["last_id"] for r in A.db_get("chat_reads", select="patient_id,doctor,last_id")}


def patient_threads():
    """Chat list for a patient: one row per doctor they may chat with."""
    uid = g.user["id"]
    bookings, msgs, rd = A.par(
        lambda: A.db_get("bookings", user_id=f"eq.{uid}", select="doctor,kind,status,paid_at,starts_at", limit="200"),
        lambda: A.db_get("doctor_chat", patient_id=f"eq.{uid}", select="id,doctor,sender,kind,body,created_at", order="id.desc", limit="200"),
        reads)
    access = patient_access(bookings)
    rows = []
    for d, can in access.items():
        mine = [m for m in msgs if m["doctor"] == d]
        last = mine[0] if mine else None
        unread = sum(1 for m in mine if m["sender"] == "doctor" and m["id"] > rd.get((uid, d), 0))
        rows.append({"key": d, "href": f"/chat/d/{d}", "name": DOCS[d][0], "sub": DOCS[d][1], "last": last, "unread": unread, "can": can})
    rows.sort(key=lambda r: (r["last"] or {}).get("id", 0), reverse=True)
    return rows


def clinic_threads():
    """Chat list for owner accounts: every patient chat with either doctor, newest first (owner's rule 2026-12-07: all
    owners read, only that doctor answers). A doctor also sees their patients they can start a chat with."""
    me = my_doctor()
    msgs, bookings, rd = A.par(
        lambda: A.db_get("doctor_chat", select="id,patient_id,doctor,sender,kind,body,created_at", order="id.desc", limit="1000"),
        lambda: A.db_get("bookings", status="neq.cancelled", select="user_id,patient_name,doctor,kind,status,paid_at,starts_at",
                         order="starts_at.desc", limit="600"),
        reads)
    names, allowed = {}, []
    for b in bookings:
        names.setdefault(b["user_id"], b.get("patient_name") or "Patient")
        if me and counts(b) and doc_of(b) == me and b["user_id"] not in allowed:
            allowed.append(b["user_id"])

    def row(pid, d, last, unread):
        return {"key": f"{pid}_{d}", "pid": pid, "doc": d, "href": f"/chat/p/{pid}_{d}", "name": names.get(pid, "Patient"),
                "sub": "Patient" if last else "No messages yet", "last": last, "unread": unread, "can": d == me, "mine": d == me,
                "to": DOCS[d][0]}
    seen, rows = set(), []
    for m in msgs:
        k = (m["patient_id"], m["doctor"])
        if k in seen or m["doctor"] not in DOCS:
            continue
        seen.add(k)
        unread = sum(1 for x in msgs if (x["patient_id"], x["doctor"]) == k and x["sender"] == "patient" and x["id"] > rd.get(k, 0))
        rows.append(row(m["patient_id"], m["doctor"], m, unread))
    for pid in allowed:
        if (pid, me) not in seen:
            rows.append(row(pid, me, None, 0))
    return rows


def doctor_threads(doc=None):
    """Kept for older callers: the clinic chat list."""
    return clinic_threads()


def unread_total():
    try:
        return sum(r["unread"] for r in (clinic_threads() if is_owner() else patient_threads()))
    except Exception:
        return 0


# ------------------------------------------------------------------ pages
CHAT_CSS = """<style>
.wrap:has(.chatwrap){max-width:1180px}
.chatwrap{display:grid;grid-template-columns:1fr;background:var(--surface);border:1px solid var(--line);border-radius:18px;overflow:hidden;box-shadow:var(--shadow);min-height:420px}
@media (min-width:860px){.chatwrap{grid-template-columns:minmax(260px,330px) 1fr}}
@media (max-width:859px){.chatwrap.inconv .chatlist{display:none}.chatwrap:not(.inconv) .conv{display:none}}
.chatlist{border-right:1px solid var(--line);overflow-y:auto;display:flex;flex-direction:column;min-height:0}
.chatlist h1{padding:14px 16px 8px;font-size:20px;margin:0}.chatlist .muted{padding:0 16px 12px}
.ci{display:flex;gap:12px;align-items:center;padding:12px 16px;border-top:1px solid var(--line);text-decoration:none;color:inherit}
.ci:hover{background:#FFFAFA}.ci.on{background:var(--tint)}
.av{width:46px;height:46px;border-radius:50%;background:linear-gradient(135deg,#B5386A,#6E1534);color:#fff;display:grid;place-items:center;font:800 16px var(--display);flex:none}
.av.p{background:linear-gradient(135deg,#7D1839,#5C1029)}
.ci .meta{min-width:0;flex:1}.ci .top{display:flex;justify-content:space-between;gap:8px}.ci .top b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ci .tm{font-size:12px;color:var(--muted);flex:none}.ci .last{color:var(--muted);font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ci .to{display:block;font-size:12px;font-weight:700;color:#6E1534;margin-top:1px}
.ci .badge{background:#8E1C42;color:#fff;border-radius:99px;font:800 12px var(--body);min-width:22px;height:22px;display:inline-grid;place-items:center;padding:0 7px;flex:none}
.conv{display:flex;flex-direction:column;min-height:0;min-width:0}
.chead{display:flex;gap:12px;align-items:center;padding:10px 14px;border-bottom:1px solid var(--line);background:#fff}
.chead .back{display:none;font-size:22px;text-decoration:none;color:var(--ink);padding:4px 8px 4px 0}
@media (max-width:859px){.chead .back{display:block}}
.chead .who{min-width:0}.chead b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.chead .sm{color:var(--muted)}
.msgs{flex:1;overflow-y:auto;padding:14px clamp(10px,3vw,28px);background:#FFF8F4;display:flex;flex-direction:column;gap:6px;overscroll-behavior:contain}
.m{max-width:min(78%,560px);padding:8px 11px 6px;border-radius:14px;box-shadow:0 1px 1px rgba(0,0,0,.08);font-size:15px;line-height:1.42;overflow-wrap:anywhere;white-space:pre-wrap}
.m.me{align-self:flex-end;background:#F8E3EA;border-bottom-right-radius:4px}.m.them{align-self:flex-start;background:#fff;border-bottom-left-radius:4px}
.m .t{display:block;font-size:11px;color:#7A6668;text-align:right;margin-top:2px}
.m .vc{font-size:13px;font-weight:700;color:#584449;margin-bottom:4px}.m audio{display:block;width:min(260px,62vw);height:38px}
.day{align-self:center;background:rgba(255,255,255,.9);font-size:12px;font-weight:700;padding:3px 10px;border-radius:8px;color:var(--muted);margin:6px 0}
.empty{margin:auto;text-align:center;color:var(--muted);max-width:320px;padding:20px}
.compose{display:flex;gap:8px;align-items:flex-end;padding:10px;border-top:1px solid var(--line);background:#fff}
.compose textarea{flex:1;resize:none;min-height:46px;max-height:140px;border-radius:23px;padding:12px 16px;line-height:1.35}
.cbtn{width:46px;height:46px;border-radius:50%;border:0;background:#8E1C42;color:#fff;font-size:20px;display:grid;place-items:center;flex:none;cursor:pointer}
.cbtn:disabled{opacity:.5}.cbtn.mic{background:var(--accent)}
.recbar{display:flex;gap:10px;align-items:center;padding:10px 12px;border-top:1px solid var(--line);background:#fff}
.recbar .dot{width:12px;height:12px;border-radius:50%;background:#E53935;animation:rb 1s infinite}@keyframes rb{50%{opacity:.25}}
.recbar .tm{font:700 16px var(--mono);flex:1}
.closed{padding:12px 14px;border-top:1px solid var(--line);background:#FFF8F4;font-size:14px}
.cemerg{margin:0;padding:6px 12px 8px;font-size:12.5px;line-height:1.4;color:var(--muted);text-align:center;background:#fff}
.cemerg a{color:#B42318;font-weight:700;white-space:nowrap;margin-left:4px}
.nochat{display:grid;place-items:center;color:var(--muted);text-align:center;padding:30px;background:#FFF9F5}
</style>"""


def list_html(rows, active, doctor_view):
    if not rows:
        empty = ("No patient chats yet. A chat opens after a patient's paid appointment or video call with a doctor."
                 if doctor_view else "Chat with your doctor opens after your appointment or video call, once it is paid. "
                 "You can then chat only with the doctor you saw.")
        return f'<div class="muted sm" style="padding:16px">{esc(empty)}</div>' + ('' if doctor_view else '<div style="padding:0 16px 16px"><a class="btn" href="/visits">Book an appointment</a></div>')
    out = ""
    for r in rows:
        last = r["last"]
        prev = ("🎤 Voice message" if last and last["kind"] == "voice" else (last["body"] or "")) if last else r["sub"]
        if last and ((last["sender"] == "doctor") == doctor_view):
            prev = ("You: " if r.get("mine", True) else "Doctor: ") + prev
        badge = f'<span class="badge">{r["unread"]}</span>' if r["unread"] else ""
        tm = when_text(last["created_at"]) if last else ""
        to = f'<span class="to">For {esc(r["to"])}</span>' if r.get("to") else ""
        out += (f'<a class="ci{" on" if r["key"] == active else ""}" href="{r["href"]}"><span class="av{" p" if doctor_view else ""}">{initials(r["name"])}</span>'
                f'<span class="meta"><span class="top"><b>{esc(r["name"])}</b><span class="tm">{tm}</span></span>'
                f'<span class="top"><span class="last">{esc(prev)}</span>{badge}</span>{to}</span></a>')
    return out


def chat_page(rows, active, doctor_view, conv_html="", script=""):
    head = '<h1>Patient chats</h1>' if doctor_view else '<h1>Chat with your doctor</h1>'
    sub = ('<div class="muted sm">Every owner account can read these chats. Only the doctor the patient wrote to can answer.</div>' if doctor_view
           else '<div class="muted sm">You can chat only with the doctor you booked.</div>')
    body = (CHAT_CSS + f'<div class="chatwrap{" inconv" if conv_html else ""}" id="chatwrap"><aside class="chatlist">{head}{sub}{list_html(rows, active, doctor_view)}</aside>'
            + (conv_html or '<section class="conv nochat"><div>💬<br>Choose a chat to open it.</div></section>') + "</div>"
            + "<script>(function(){var w=document.getElementById('chatwrap');function fit(){var n=document.querySelector('nav.tabs'),"
              "top=w.getBoundingClientRect().top+window.scrollY,h=window.innerHeight-top-(n?n.offsetHeight:0)-12;w.style.height=Math.max(420,h)+'px';}"
              "fit();document.addEventListener('DOMContentLoaded',fit);window.addEventListener('load',fit);window.addEventListener('resize',fit);"
              "if(window.visualViewport)visualViewport.addEventListener('resize',fit);})();</script>")
    return A.page(body, None, True, script)


CONV_JS = r"""<script>(function(){
var C=__CFG__,$=function(i){return document.getElementById(i);};
var box=$('msgs'),ta=$('ctext'),send=$('csend'),mic=$('cmic'),comp=$('compose'),recbar=$('recbar'),rtm=$('rtm'),closed=$('cclosed');
var last=0,lastDay='',first=true,rec=null,chunks=[],t0=0,timer=null,mime='',stream=null,busy=false;
function E(s){var d=document.createElement('div');d.textContent=s==null?'':s;return d.innerHTML;}
function fmt(s){s=Math.max(0,s|0);return Math.floor(s/60)+':'+('0'+s%60).slice(-2);}
function add(m){if($('m'+m.id))return;var em=$('cempty');if(em)em.remove();
if(m.day!==lastDay){var dd=document.createElement('div');dd.className='day';dd.textContent=m.day;box.appendChild(dd);lastDay=m.day;}
var d=document.createElement('div');d.id='m'+m.id;d.className='m '+(m.me?'me':'them');
if(m.kind==='voice'){d.innerHTML='<div class="vc">🎤 Voice message · '+fmt(m.secs)+'</div><audio controls preload="metadata" src="'+E(m.url)+'"></audio>';}
else{d.textContent=m.body;}
var t=document.createElement('span');t.className='t';t.textContent=m.time;d.appendChild(t);box.appendChild(d);if(m.id>last)last=m.id;}
function bottom(){box.scrollTop=box.scrollHeight;}
function setCan(c){comp.hidden=!c;if(closed)closed.hidden=c;}
function markRead(){if(last)fetch(C.api+'/read',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({last:last})}).catch(function(){});}
function load(){fetch(C.api+'/msgs?after='+last,{headers:{Accept:'application/json'}}).then(function(r){return r.json();}).then(function(j){
if(j.error)return;var near=box.scrollHeight-box.scrollTop-box.clientHeight<120,got=(j.msgs||[]).length;(j.msgs||[]).forEach(add);
if(got&&(near||first))bottom();if(got)markRead();if(first&&!got){var em=$('cempty');if(em)em.textContent=j.can_send?'No messages yet. Type a message, or tap 🎤 to send a voice message.':'No messages yet.';}setCan(!!j.can_send);first=false;}).catch(function(){}).then(function(){setTimeout(load,document.hidden?15000:4000);});}
function toggle(){var has=ta.value.trim().length>0;send.hidden=!has;mic.hidden=has;}
function grow(){ta.style.height='auto';ta.style.height=Math.min(140,ta.scrollHeight)+'px';}
ta.addEventListener('input',function(){toggle();grow();});
ta.addEventListener('keydown',function(e){if(e.key==='Enter'&&!e.shiftKey&&!matchMedia('(pointer:coarse)').matches){e.preventDefault();doSend();}});
function doSend(){var v=ta.value.trim();if(!v||busy)return;busy=true;send.disabled=true;
fetch(C.api+'/text',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify({text:v})}).then(function(r){return r.json();}).then(function(j){
if(j.msg){add(j.msg);bottom();ta.value='';toggle();grow();markRead();}else{alert(j.error||'Could not send. Please try again.');}}).catch(function(){alert('No internet connection. Please try again.');}).then(function(){busy=false;send.disabled=false;ta.focus();});}
send.onclick=doSend;
function recUI(on){comp.hidden=on;recbar.hidden=!on;}
function tick(){var s=Math.round((Date.now()-t0)/1000);rtm.textContent=fmt(s);if(s>=C.max){stopRec(true);}}
mic.onclick=function(){if(!navigator.mediaDevices||!window.MediaRecorder){alert('Voice messages are not supported in this browser. Please type your message.');return;}
navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}}).then(function(s){stream=s;
var ts=['audio/mp4;codecs=mp4a.40.2','audio/mp4;codecs=aac','audio/webm;codecs=opus','audio/webm','audio/mp4','audio/ogg;codecs=opus'],i;mime='';for(i=0;i<ts.length;i++){if(MediaRecorder.isTypeSupported(ts[i])){mime=ts[i];break;}}
rec=new MediaRecorder(s,mime?{mimeType:mime,audioBitsPerSecond:32000}:{});mime=(rec.mimeType||mime||'audio/webm').split(';')[0];chunks=[];
rec.ondataavailable=function(e){if(e.data&&e.data.size)chunks.push(e.data);};
rec.onstop=function(){if(stream)stream.getTracks().forEach(function(t){t.stop();});clearInterval(timer);recUI(false);if(rec._send)upload(Math.max(1,Math.round((Date.now()-t0)/1000)));};
rec.start(1000);t0=Date.now();rtm.textContent='0:00';recUI(true);timer=setInterval(tick,250);}).catch(function(){alert('Please allow the microphone to record a voice message.');});};
function stopRec(sendIt){if(!rec||rec.state==='inactive')return;rec._send=sendIt;rec.stop();}
$('rcancel').onclick=function(){stopRec(false);};$('rsend').onclick=function(){stopRec(true);};
function upload(secs){var blob=new Blob(chunks,{type:mime});if(!blob.size)return;var d=document.createElement('div');d.className='m me';d.id='upl';d.textContent='🎤 Sending voice message…';box.appendChild(d);bottom();
fetch(C.api+'/voice?secs='+secs,{method:'POST',headers:{'Content-Type':mime},body:blob}).then(function(r){return r.json();}).then(function(j){var u=$('upl');if(u)u.remove();
if(j.msg){add(j.msg);bottom();markRead();}else{alert(j.error||'Could not send the voice message.');}}).catch(function(){var u=$('upl');if(u)u.remove();alert('No internet connection. Please try again.');});}
toggle();load();})();</script>"""


def conv_html(api_base, title, sub, back_href, doctor_view, avatar_name, can_send, closed_text):
    return (f'<section class="conv"><div class="chead"><a class="back" href="{back_href}" aria-label="Back to chats">←</a>'
            f'<span class="av{" p" if doctor_view else ""}">{initials(avatar_name)}</span><span class="who"><b>{esc(title)}</b><span class="sm">{esc(sub)}</span></span></div>'
            '<div class="msgs" id="msgs" aria-live="polite"><div class="empty" id="cempty">Loading messages…</div></div>'
            f'<div class="compose" id="compose"{"" if can_send else " hidden"}><textarea id="ctext" rows="1" maxlength="2000" placeholder="Type a message" aria-label="Message"></textarea>'
            '<button class="cbtn" id="csend" type="button" aria-label="Send" hidden>➤</button>'
            '<button class="cbtn mic" id="cmic" type="button" aria-label="Record a voice message">🎤</button></div>'
            '<div class="recbar" id="recbar" hidden><span class="dot"></span><span class="tm" id="rtm">0:00</span>'
            '<button class="btn ghost sm" type="button" id="rcancel">Cancel</button><button class="btn sm" type="button" id="rsend" style="background:#8E1C42">Send ➤</button></div>'
            f'<div class="closed" id="cclosed"{" hidden" if can_send else ""}>{esc(closed_text)}</div>'
            # patients only: chat is never for emergencies (MyChart, Spruce; detail audit 9, fixed 2026-12-29)
            + ("" if doctor_view else '<p class="cemerg"><span>Not for emergencies. In an emergency, call 108 at once.</span> '
                                      '<a href="tel:108">Call 108</a></p>')
            + '</section>')


def conv_script(api_base, doctor_view):
    cfg = {"api": api_base, "max": MAX_VOICE, "doctor": doctor_view}
    return CONV_JS.replace("__CFG__", json.dumps(cfg))


@app.get("/chat")
@A.authed
def chat_home():
    clinic = is_owner()
    rows = clinic_threads() if clinic else patient_threads()
    return chat_page(rows, None, clinic)


@app.get("/chat/d/<doc>")
@A.authed
def chat_with_doctor(doc):
    """Patient's chat with one doctor: only if they booked that doctor."""
    if doc not in DOCS:
        return A.go("/chat", "Chat not found.", True)
    rows = patient_threads()
    row = next((r for r in rows if r["key"] == doc), None)
    if not row:
        return A.go("/chat", f"Chat with {DOCS[doc][0]} opens after your paid appointment or video call with them.", True)
    api_base = f"/api/chat/d/{doc}"
    html = conv_html(api_base, DOCS[doc][0], DOCS[doc][1], "/chat", False, DOCS[doc][0], row["can"],
                     f"You could send messages for {send_days()} days after your appointment. Your messages stay here to read. "
                     "To chat again, book another appointment or video call.")
    return chat_page(rows, doc, False, html, conv_script(api_base, False))


@app.get("/chat/p/<pid>")
@A.authed
def chat_with_patient(pid):
    """One patient's chat with one doctor, for owner accounts. Only that doctor can answer; the others read."""
    if not is_owner():
        return A.go("/chat", "That page is for the doctors only.", True)
    m = KEY_RE.fullmatch(pid)
    if not m:
        return A.go("/chat", "Chat not found.", True)
    me, p = my_doctor(), m.group(1)
    rows = clinic_threads()
    doc = m.group(2) or me or next((r["doc"] for r in rows if r["pid"] == p), None)
    row = next((r for r in rows if r["pid"] == p and r["doc"] == doc), None)
    if not row:
        return A.go("/chat", "This patient has no booking with you, so you cannot chat with them." if doc and doc == me
                    else "Chat not found.", True)
    api_base = f"/api/chat/p/{p}_{doc}"
    if doc == me:
        can, closed = bool(rpc("chat_unlocked", p=p, d=doc)), "This patient has no paid booking with you."
    else:
        can, closed = False, f"Only {DOCS[doc][0]} can answer this chat. You can read it."
    html = conv_html(api_base, row["name"], f"Patient · chat with {DOCS[doc][0]}", "/chat", True, row["name"], can, closed)
    return chat_page(rows, row["key"], True, html, conv_script(api_base, True))


# ------------------------------------------------------------------ API
def thread(side, key):
    """(patient_id, doctor, my_role) for this request, or a 404."""
    if side == "d" and key in DOCS:
        return g.user["id"], key, "patient"
    m = KEY_RE.fullmatch(key) if side == "p" and is_owner() else None
    if m:
        me = my_doctor()
        doc = m.group(2) or me
        if doc:
            # "viewer": an owner reading another doctor's chat (they cannot send; the database refuses it too)
            return m.group(1), doc, "doctor" if doc == me else "viewer"
    raise A.Fail("Chat not found", 404)


def sign_audio(paths):
    if not paths:
        return {}
    r = A.http("POST", "/storage/v1/object/sign/chat-audio", g.user["token"], data=json.dumps({"expiresIn": 6 * 3600, "paths": paths}))
    if not r.ok:
        return {}
    out = {}
    for p, s in zip(paths, r.json()):
        u = s.get("signedURL") or s.get("signedUrl") or ""
        if u:
            out[p] = A.SB_URL + "/storage/v1" + u if u.startswith("/") else u
    return out


def msg_json(m, role, urls):
    d = A.parse_ts(m["created_at"])
    n = A.now()
    day = "Today" if d.date() == n.date() else d.strftime("%a %d %b").replace(" 0", " ")
    side = "doctor" if role == "viewer" else role  # owners reading a chat see the clinic side on the right
    return {"id": m["id"], "me": m["sender"] == side, "kind": m["kind"], "body": m.get("body") or "",
            "url": urls.get(m.get("audio_path") or "", ""), "secs": m.get("audio_secs") or 0,
            "time": d.strftime("%I:%M %p").lstrip("0"), "day": day}


def can_send(pid, doc, role):
    if role == "viewer":
        return False
    return bool(rpc("chat_open" if role == "patient" else "chat_unlocked", p=pid, d=doc))


def only_doctor(doc, role):
    if role == "viewer":
        raise A.Fail(f"Only {DOCS[doc][0]} can answer this chat.", 403)


@app.get("/api/chat/<side>/<key>/msgs")
@api
def api_chat_msgs(side, key):
    pid, doc, role = thread(side, key)
    try:
        after = max(0, int(request.args.get("after", "0")))
    except ValueError:
        after = 0
    if after:
        rows = A.db_get("doctor_chat", patient_id=f"eq.{pid}", doctor=f"eq.{doc}", id=f"gt.{after}", order="id.asc", limit="200")
    else:
        rows = list(reversed(A.db_get("doctor_chat", patient_id=f"eq.{pid}", doctor=f"eq.{doc}", order="id.desc", limit="300")))
    urls = sign_audio([m["audio_path"] for m in rows if m.get("audio_path")])
    out = {"msgs": [msg_json(m, role, urls) for m in rows], "can_send": can_send(pid, doc, role)}
    if not rows and not after:
        out["empty"] = True
    return out


def notify(pid, doc, role, preview):
    if role == "patient":
        # every owner account is told (owner's rule 2026-12-07); only the doctor named in the title can answer
        push_to("owners", {"t": "chat", "tag": f"chat-{pid}-{doc}", "title": f"💬 {g.user.get('name') or 'A patient'} → {DOCS[doc][0]}",
                           "body": preview, "url": f"/chat/p/{pid}_{doc}"}, ttl=86400)
    else:
        push_to(pid, {"t": "chat", "tag": f"chat-{doc}", "title": f"💬 {DOCS[doc][0]}", "body": preview, "url": f"/chat/d/{doc}"}, ttl=86400)


def insert(row):
    r = A.http("POST", "/rest/v1/doctor_chat", g.user["token"], data=json.dumps(row), headers={"Prefer": "return=representation"})
    if r.status_code in (401, 403) or (r.status_code == 400 and "row-level" in r.text):
        raise A.Fail("You cannot send messages in this chat right now.", 403)
    if not r.ok:
        raise A.Fail(A.err_msg(r), r.status_code)
    return r.json()[0]


@app.post("/api/chat/<side>/<key>/text")
@api
def api_chat_text(side, key):
    pid, doc, role = thread(side, key)
    only_doctor(doc, role)
    text = str((request.get_json(silent=True) or {}).get("text", "")).strip()[:2000]
    if not text:
        raise A.Fail("Type a message first.")
    m = insert({"patient_id": pid, "doctor": doc, "sender": role, "kind": "text", "body": text})
    notify(pid, doc, role, text[:140])
    return {"msg": msg_json(m, role, {})}


@app.post("/api/chat/<side>/<key>/voice")
@api
def api_chat_voice(side, key):
    pid, doc, role = thread(side, key)
    only_doctor(doc, role)
    ctype = (request.headers.get("Content-Type") or "").split(";")[0].strip()
    if ctype not in AUDIO_TYPES:
        raise A.Fail("This kind of recording is not supported.")
    data = request.get_data(cache=False)
    if not data or len(data) > 4_000_000:
        raise A.Fail("The voice message is too long. Please keep it under 5 minutes.", 413)
    try:
        secs = min(MAX_VOICE, max(1, int(request.args.get("secs", "1"))))
    except ValueError:
        secs = 1
    path = f"{pid}/{doc}/{secrets.token_hex(10)}.{AUDIO_TYPES[ctype]}"
    r = A.http("POST", f"/storage/v1/object/chat-audio/{path}", g.user["token"], data=data, headers={"Content-Type": ctype})
    if not r.ok:
        raise A.Fail("You cannot send messages in this chat right now." if r.status_code in (400, 403) else A.err_msg(r), 403 if r.status_code in (400, 403) else 502)
    m = insert({"patient_id": pid, "doctor": doc, "sender": role, "kind": "voice", "audio_path": path, "audio_secs": secs})
    notify(pid, doc, role, "🎤 Voice message")
    return {"msg": msg_json(m, role, sign_audio([path]))}


@app.post("/api/chat/<side>/<key>/read")
@api
def api_chat_read(side, key):
    pid, doc, _ = thread(side, key)
    try:
        last = int((request.get_json(silent=True) or {}).get("last", 0))
    except (TypeError, ValueError):
        last = 0
    if last > 0:
        A.http("POST", "/rest/v1/chat_reads", g.user["token"], params={"on_conflict": "user_id,patient_id,doctor"},
               data=json.dumps({"patient_id": pid, "doctor": doc, "last_id": last}),
               headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    return {"ok": True}


# ------------------------------------------------------------------ entry points elsewhere in the app
def home_card():
    """Home page card: the patient's doctor chats (or the doctor's patient chats) with unread counts."""
    try:
        clinic = is_owner()
        rows = clinic_threads() if clinic else patient_threads()
    except Exception:
        return ""
    if not rows:
        return ""
    unread = sum(r["unread"] for r in rows)
    if clinic:
        tag = f'<span class="chip" style="background:#8E1C42;color:#fff">{unread} new</span>' if unread else ""
        return (f'<a class="card rowlink" href="/chat" style="border-color:#8E1C42"><div class="between"><b>💬 Patient chats</b>{tag}</div>'
                '<span class="muted sm">Messages from patients to both doctors</span></a>')
    items = ""
    for r in rows:
        tag = f'<span class="chip" style="background:#8E1C42;color:#fff">{r["unread"]} new</span>' if r["unread"] else '<span class="link">Chat</span>'
        items += f'<a class="item rowlink" href="{r["href"]}"><div><b>💬 {esc(r["name"])}</b><div class="muted sm">{esc(r["sub"])}</div></div>{tag}</a>'
    return f'<div class="card"><div class="between"><h3>Chat with your doctor</h3><a class="link" href="/chat">Open</a></div>{items}</div>'


def booking_chat_button(b):
    d = doc_of(b)
    if not d or not paid(b):
        return ""
    if not counts(b):
        return f'<p class="muted sm">💬 <span>{esc(DOCS[d][0])}</span>: <span>chat opens after your appointment.</span></p>'
    return f'<div class="row"><a class="btn ghost" href="/chat/d/{d}">💬 Chat with {esc(DOCS[d][0])}</a></div>'
