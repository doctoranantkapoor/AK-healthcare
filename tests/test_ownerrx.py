"""Owner 2026-12-27 ("1 yes"): owner accounts that are not doctors (Dr. Anant Kapoor, Chandni Kapoor; here tok-o4)
can write a prescription in the booked doctor's name and change it. A doctor still writes as themselves and changes
only their own. The clinic sees who typed it; the patient sees only the doctor's name.
Run with NEWF=1 (booking 3 = Test Patient's clinic visit with Dr. Anil; booking 5 = past visit with Dr. Siddharth)."""
import html, os, re, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_visit as V
B = "http://localhost:5056"; ok = fail = 0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, o1, o2, o4, s1 = s("tok-p1"), s("tok-o1"), s("tok-o2"), s("tok-o4"), s("tok-s1")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]


def toast(x, r):
    t = x.get(B + r.headers.get("Location", "/")).text
    return html.unescape(" ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', t, re.S)))


# 1. an owner who is not a doctor opens the writer for Dr. Anil's booking: it is for Dr. Anil, on his pad
w = G(o4, "/notes/3/write").text
check("owner (not a doctor): the writer opens", "Write prescription" in w and 'id="rxpad"' in w, w[:300])
check("it says who it is for", "<span>You are writing for</span> Dr. Anil Kapoor." in w
      and "It goes to the patient in the doctor's name. The clinic keeps a note that you typed it." in html.unescape(w))
check("Dr. Anil's booking: on the Kapoor Clinic pad", "pad-form" in w)
check("the signature line is the doctor's, not 'your name'", html.unescape(V.SIG_PROXY) in html.unescape(w) and V.SIG_SELF not in w)
n0 = len(pushes())
r = P(o4, "/notes/3/write", {"complaint": "Fever", "diagnosis": "Viral fever", "m0_name": "Paracetamol 650 mg", "m0_dose": "1 tablet",
                             "m0_morning": "1", "m0_days": "3", "advice": "Rest."})
check("owner (not a doctor) sends it", r.status_code == 303 and r.headers.get("Location", "").endswith("/notes/3"), (r.status_code, r.headers.get("Location")))
new = [x for x in pushes()[n0:] if x.get("t") == "notes"]
check("the patient's push is in Dr. Anil's name", len(new) == 1 and new[0]["title"] == "📝 Dr. Anil Kapoor sent your prescription", new)

# 2. the patient sees Dr. Anil's prescription, nothing about who typed it
v = G(p1, "/notes/3").text
check("patient: the prescription is Dr. Anil's", "Viral fever" in v and "Paracetamol 650 mg" in v and '<div class="pad" id="rxsheet">' in v)
check("patient: no 'Typed by'", "Typed by" not in v and "Chandni" not in v.replace("Dr. Chandni Kapoor", ""))
check("patient: Dr. Anil's prescriptions list has it", "Dr. Anil Kapoor" in G(p1, "/notes").text)

# 3. the clinic sees who typed it; Dr. Anil can change it; Dr. Siddharth can't
vo1 = G(o1, "/notes/3").text
check("Dr. Anil sees 'Typed by Chandni Test'", "<span>Typed by</span> Chandni Test." in vo1 and "Only the clinic sees this." in vo1, vo1[-600:])
check("Dr. Anil can change it", 'href="/notes/3/write">Change prescription' in vo1)
vo2 = G(o2, "/notes/3").text
check("Dr. Siddharth: no Change button", "Change prescription" not in vo2)
r = P(o2, "/notes/3/write", {"diagnosis": "x"})
check("Dr. Siddharth can't change Dr. Anil's", "Only Dr. Anil Kapoor can change this prescription." in toast(o2, r))
check("... and nothing changed", "Viral fever" in G(p1, "/notes/3").text)
vo4 = G(o4, "/notes/3").text
check("the owner who typed it can change it", 'href="/notes/3/write">Change prescription' in vo4)
w = G(o4, "/notes/3/write").text
check("changing: the writer keeps Dr. Anil's name", "<span>You are writing for</span> Dr. Anil Kapoor." in w and "Change prescription" in w)
r = P(o1, "/notes/3/write", {"complaint": "Fever", "diagnosis": "Viral fever, better", "advice": "Rest."})
check("Dr. Anil changes it", r.status_code == 303)
vo1 = G(o1, "/notes/3").text
check("after Dr. Anil's change: no 'Typed by' (he typed it)", "Viral fever, better" in vo1 and "Typed by" not in vo1)

# 4. Dr. Siddharth's booking: written in his name, his usual sheet
w = G(o4, "/notes/5/write").text
check("Dr. Siddharth's booking: for Dr. Siddharth", "<span>You are writing for</span> Dr. Siddharth Kapoor." in w and "dpad-form" in w)
n0 = len(pushes())
P(o4, "/notes/5/write", {"diagnosis": "Tooth decay", "advice": "Warm salt water rinse."})
new = [x for x in pushes()[n0:] if x.get("t") == "notes"]
check("push in Dr. Siddharth's name", len(new) == 1 and new[0]["title"].startswith("📝 Dr. Siddharth Kapoor"), new)
check("patient: Dr. Siddharth's prescription", "Tooth decay" in G(p1, "/notes/5").text)
check("Dr. Siddharth sees it was typed for him and can change it", 'href="/notes/5/write">Change prescription' in G(o2, "/notes/5").text)

# 5. still no prescriptions from reception or patients
r = P(p1, "/notes/3/write", {"diagnosis": "self"})
check("a patient can't write one", "Only the clinic's doctors can write prescriptions." in toast(p1, r))
r = P(s1, "/notes/3/write", {"diagnosis": "recep"})
check("reception can't write one", "Only the clinic's doctors can write prescriptions." in toast(s1, r))
check("... nothing changed", "Viral fever, better" in G(p1, "/notes/3").text and "recep" not in G(p1, "/notes/3").text)
m = G(o4, "/manage").text
check("the owner's Bookings list offers Write prescription or shows it sent", "Prescription sent ✓" in m)

# 6. the database rule (migration) and Hindi
sql = open(os.path.join(ROOT, "supabase/migrations/20261227120000_owners_write_rx_sunday_closed.sql")).read()
stamp = sql.split("create or replace function public.visit_notes_stamp()")[1].split("$function$;")[0]
check("SQL: an owner who is not a doctor writes in the booked doctor's name",
      "new.doctor := coalesce(me, case when public.is_owner() then bdoc end);" in stamp and "ilike '%siddharth%' then 'sid'" in stamp)
check("SQL: who typed it is stamped by the database", stamp.count("new.writer := public.owner_name(auth.jwt() ->> 'email');") == 2
      and "new.writer := old.writer;" in stamp)
check("SQL: insert and update policies allow owners who are not doctors",
      sql.count("(select public.staff_doctor()) is null") == 3 and 'drop policy "clinic doctors write notes"' in sql
      and 'drop policy "the writing doctor changes them"' in sql)
check("SQL: writer columns are not granted to the app (only the trigger sets them)", "grant insert" not in sql and "grant update" not in sql)
hi = G(p1, "/i18n/hi.json").text
check("Hindi for the new lines", all(x in hi for x in ("आप इनके लिए लिख रहे हैं:", "क्लिनिक यह लिखकर रखता है कि इसे आपने टाइप किया।",
                                                     "डॉक्टर का नाम और रजिस्ट्रेशन पर्चे पर आता है।", "टाइप किया:", "यह सिर्फ़ क्लिनिक देखता है।")))
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
