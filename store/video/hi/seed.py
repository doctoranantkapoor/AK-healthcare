# Sample data for the Hindi video (fake harness only; sample patient, no real data)
import requests
B = "http://localhost:5056"
def s(tok):
    x = requests.Session(); x.cookies.set("who", tok); x.cookies.set("at", "x"); x.cookies.set("aklq", "1"); x.cookies.set("akcc", "IN-UP"); return x
o2, p1, o1 = s("tok-o2"), s("tok-p1"), s("tok-o1")
r = o2.post(B + "/notes/5/write", data={
    "complaint": "नीचे बाईं दाढ़ में दर्द, 3 दिन से",
    "diagnosis": "दाढ़ में गहरा कीड़ा लगा है। दाढ़ निकाली गई।",
    "m0_name": "पैरासिटामोल 650", "m0_dose": "1 गोली", "m0_days": "3", "m0_morning": "1", "m0_evening": "1", "m0_food": "after",
    "m1_name": "क्लोरहेक्सिडिन माउथवॉश", "m1_dose": "2 चम्मच से कुल्ला", "m1_days": "7", "m1_night": "1",
    "tests": "", "advice": "24 घंटे गर्म चीज़ें न खाएँ। ज़ोर से कुल्ला न करें।", "care": "extraction",
    "followup": "", "send": "1"}, allow_redirects=False)
print("note", r.status_code, r.headers.get("location"))
for name, dose, times, note, stock in [("अम्लोडिपिन 5", "1 गोली", ["08:00"], "बीपी के लिए", "24"),
                                       ("मेटफ़ॉर्मिन 500", "1 गोली", ["08:00", "20:00"], "खाने के बाद", "40"),
                                       ("विटामिन डी3", "1 कैप्सूल", ["14:00"], "", "")]:
    r = p1.post(B + "/meds/add", data={"name": name, "dose": dose, "t": times, "notes": note, "stock": stock}, allow_redirects=False)
    print("med", name, r.status_code)
html = p1.get(B + "/meds").text
import re
ids = sorted(set(int(i) for i in re.findall(r'name="id" value="(\d+)"', html)))
print("med ids", ids)
if ids:
    p1.post(B + "/meds/dose", data={"id": ids[0], "slot": "08:00"}); p1.post(B + "/meds/dose", data={"id": ids[1], "slot": "08:00"})
r = p1.post(B + "/api/chat/d/anil/text", json={"text": "नमस्ते डॉक्टर साहब, आज सुबह बीपी 138/88 था। दवा समय पर ले रही हूँ।"}); print("chat p", r.status_code)
r = o1.post(B + "/api/chat/p/11111111-1111-4111-8111-111111111111_anil/text", json={"text": "बहुत अच्छा। दवा ऐसे ही लेती रहिए और हर सुबह बीपी लिखिए। अगले हफ़्ते फिर देखेंगे।"}); print("chat d", r.status_code)
for kind, v1, v2 in [("bp", "138", "88"), ("sugar", "118", "")]:
    pass

# two times already booked tomorrow with Dr. Anil (by another sample patient), so the booking step shows crossed-out times
import datetime as _dt
p2 = s("tok-p2")
tom = (_dt.datetime.now(_dt.timezone(_dt.timedelta(hours=5, minutes=30))) + _dt.timedelta(days=1)).date()
for hm in ("11:30", "15:30"):
    r = p2.post(B + "/book", data={"ok": "1", "service": "anil", "phone": "9876543211", "slot": f"{tom}T{hm}"}, allow_redirects=False)
    print("busy", hm, r.status_code, r.headers.get("location"))
