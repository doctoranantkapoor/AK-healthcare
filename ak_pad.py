"""Kapoor Clinic prescription pad (owner 2026-12-27, with a photo of the clinic's paper pad: "डॉक्टर अनिल कपूर के लिए
प्रिस्क्रिप्शन ये वाला होना चाहिए, ये वाला प्रिस्क्रिप्शन पैड है। ऐसा कुछ करो कि जो भी डॉक्टर लिखे वो इस प्रिस्क्रिप्शन पैड पे लिख के
आए। ... डॉक्टर सिद्धार्थ कपूर का कल मैं भेज दूंगा।").

A prescription written by a doctor in PAD_DOCS looks like the clinic's paper pad, on the phone, on paper and on the
doctor's writing page: the blue "Kapoor Clinic" band with the address, the KC logo and "रविवार बन्द", the doctors'
column on the left (as printed on the pad), "Date" and R<sub>x</sub>, what the doctor wrote, and the blue footer band
with the pad's own words. Only the stationery is copied from the photo; nothing is invented.

- Dr. Siddharth's phone number, printed on the paper pad, is left out (doctors' numbers stay private in the app,
  PRIVATE_PHONES). The owner can ask to add it.
- The printed words stay as on paper in every language (translate="no"; LG_JS skips them). What the doctor wrote and
  the labels around it are translated as before.
- The pad keeps its own blue and orange (the clinic's stationery), not the app's wine colours.
- Dr. Siddharth's own pad will come later (owner, same day): add "sid" to PAD_DOCS (or give him his own column set).
"""
import ak_app as A
import ak_doctors
from ak_app import esc

PAD_DOCS = {"anil"}

ADDR = "Opp. Kamal Cinema, Palia Kalan, Kheri-262902"
CLOSED = "रविवार बन्द"
BAND = "Permitted for management\u2003Address and Identity - Not Verified"
# (name, small lines under the name, role) exactly as printed on the pad (Dr. Siddharth's phone number left out)
COLS = (("Dr. A.K. Kapoor", ("M.B.B.S., M.D. (Med.) Lko.", "U.P.M.C. 17204"), "Consulting Physician"),
        ("Dr. Siddharth Kapoor", ("M.D.S.",), "मुख व दंत रोग विशेषज्ञ"),
        ("Dr. Chandni Kapoor", ("B.D.S.",), "Dental Surgeon"))
SHARE_DOC = {"anil": "Dr. A.K. Kapoor, M.B.B.S., M.D. (Med.) Lko., U.P.M.C. 17204, Consulting Physician"}

KC = ('<svg class="pad-kcl" viewBox="0 0 72 60" aria-hidden="true"><ellipse cx="36" cy="30" rx="34" ry="28" fill="#fff" stroke="#C7D2E6" stroke-width="1.5"/>'
      '<text x="31" y="40" text-anchor="middle" font-family="Georgia,\'Times New Roman\',serif" font-size="29" font-weight="700" fill="#3D3F7E">KC</text>'
      '<path d="M47 16c6 3 7 12 2 17" fill="none" stroke="#6E9BC4" stroke-width="2" stroke-linecap="round"/><circle cx="48.5" cy="35" r="2.6" fill="#6E9BC4"/>'
      '<path d="M18 49h30" stroke="#C0392B" stroke-width="1.6" stroke-dasharray="1.5 3" stroke-linecap="round"/></svg>')

# a light stethoscope in the top right corner, like the photo on the paper pad
STETH = ('<svg class="pad-steth" viewBox="0 0 140 100" aria-hidden="true"><path d="M20 -4c6 26 30 34 54 28s40-22 70-20" fill="none" stroke="#8FA3C8" stroke-width="5" stroke-linecap="round"/>'
         '<path d="M74 24c10 6 22 8 34 8" fill="none" stroke="#8FA3C8" stroke-width="5" stroke-linecap="round"/>'
         '<circle cx="122" cy="34" r="11" fill="#D5DEEE" stroke="#8FA3C8" stroke-width="4"/><circle cx="122" cy="34" r="3.5" fill="#8FA3C8"/></svg>')
TOP = ('<div class="pad-top" translate="no"><div class="pad-name"><b>Kapoor Clinic</b>'
       f'<small>{ADDR}</small></div><div class="pad-kc">{STETH}{KC}<span lang="hi">{CLOSED}</span></div></div>')
DOCS = ('<aside class="pad-docs" translate="no">'
        + "".join(f'<div><b>{n}</b>' + "".join(f'<small>{q}</small>' for q in qs) + f'<em>{r}</em></div>' for n, qs, r in COLS)
        + '</aside>')
FOOT = f'<div class="pad-band" translate="no"><i aria-hidden="true"></i><span>{BAND}</span></div>'
RXSYM = '<div class="pad-sym" aria-hidden="true" translate="no">R<sub>x</sub></div>'

PAD_CSS = """
.pad,.pad-form{--pb:#5A5DAA;--po:#E2803A}
.pad{background:#fff;border:1px solid #DCDDEB;border-radius:6px;overflow:hidden;box-shadow:var(--shadow);
display:flex;flex-direction:column;position:relative;isolation:isolate;color:#22232E;font-size:15px}
.pad-top{display:flex;align-items:stretch;min-height:96px;background:linear-gradient(115deg,#E9EEF7 0,#F7F9FC 70%)}
.pad-name{flex:1;background:var(--pb);color:#fff;padding:14px 16px 16px;border-bottom:4px solid var(--po);
border-bottom-right-radius:120px 46px;display:flex;flex-direction:column;justify-content:center;gap:4px}
.pad-name b{font:700 clamp(27px,8.4vw,40px)/1.05 Georgia,'Times New Roman',serif;letter-spacing:.01em}
.pad-name small{font-size:clamp(10px,2.9vw,12.5px);font-weight:700;opacity:.95}
.pad-top{position:relative}.pad-steth{position:absolute;right:-6px;top:-4px;width:clamp(96px,30vw,150px);height:auto;opacity:.45;z-index:0}
.pad-kc{position:relative;z-index:1;flex:none;width:clamp(84px,24vw,118px);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:8px 6px}
.pad-kcl{width:100%;max-width:84px;height:auto}.pad-kc span{color:#A2372C;font-weight:700;font-size:clamp(12px,3.4vw,15px)}
.pad-body{display:flex;min-height:420px;position:relative}
.pad-docs{flex:none;width:31%;padding:16px 8px 16px 6px;border-right:1.5px solid #6F8FB8;display:flex;flex-direction:column;gap:22px;text-align:right}
.pad-docs b{display:block;color:#9A2B2E;font:700 clamp(11px,3.3vw,14px)/1.2 Georgia,'Times New Roman',serif}
.pad-docs small{display:block;color:#6B6E7C;font-size:clamp(8.5px,2.4vw,11px);line-height:1.35}
.pad-docs em{display:block;font-style:normal;color:#3B3C48;font-weight:700;font-size:clamp(9px,2.6vw,11.5px);margin-top:1px}
.pad-rx{flex:1;min-width:0;padding:12px 12px 14px 14px;display:flex;flex-direction:column;gap:12px;position:relative;isolation:isolate}
.pad-date{text-align:right;color:#4A4C5C;font-size:14px}.pad-date b{display:inline-block;min-width:96px;border-bottom:1px solid #8D90A3;text-align:center;color:#22232E}
.pad-sym{font:700 30px/1 Georgia,'Times New Roman',serif;color:#3D3F7E;margin:-6px 0 -2px}.pad-sym sub{font-size:22px;vertical-align:-6px;margin-left:1px}
.pad-pt{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px}.pad-pt span{color:#6B6E7C}
.pad-rx .rx-sec small{color:#5A5DAA}.pad-rx .rx-sig{border-top-color:#C9CCE0}
.pad-rx .rxsym{color:#3D3F7E}.pad-form .rxsym{color:#3D3F7E}
.pad-form .pad-name{border-bottom-right-radius:140px 46px}
.pad-band{display:flex;align-items:stretch;min-height:34px;background:var(--pb);color:#fff;margin-top:auto}
.pad-band i{flex:none;width:18%;background:var(--po);clip-path:polygon(0 0,100% 0,78% 100%,0 100%)}
.pad-band span{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;padding:6px 10px;font-weight:700;font-size:clamp(10px,2.9vw,13px)}
.pad-form .pad-top{margin:-18px -18px 0}.pad-form .pad-band{margin:0 -18px -18px}
.pad-map{display:inline-block;margin-top:8px;font-weight:700;color:var(--brand)}
@media print{body:has(.pad) .phead{display:none!important}
.pad{border:0;box-shadow:none;border-radius:0;min-height:25.6cm;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.pad *{-webkit-print-color-adjust:exact;print-color-adjust:exact}.pad-body{flex:1}}
"""
A.CSS_PARTS.append(PAD_CSS)


def on(key):
    """True when this doctor's prescriptions use the Kapoor Clinic pad."""
    return key in PAD_DOCS


def sheet(date_txt, patient, kind, inner, wm=""):
    """The whole pad around what the doctor wrote (inner = the prescription's sections, signature and last lines)."""
    return ('<div class="pad">' + TOP + '<div class="pad-body">' + DOCS
            + f'<div class="pad-rx">{wm}<div class="pad-date"><span>Date</span> <b>{date_txt}</b></div>' + RXSYM
            + f'<div class="pad-pt"><div><span>Patient</span> <b>{esc(patient)}</b></div><div><span>Consultation</span> <b>{kind}</b></div></div>'
            + inner + '</div></div>' + FOOT + '</div>'
            + f'<a class="noprint pad-map sm" href="{ak_doctors.MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a>')


def share_head(key):
    """First lines of the Share text for a pad prescription."""
    return ["Prescription · Kapoor Clinic", SHARE_DOC.get(key, ""), ADDR]


# Hindi for labels on the pad that had none (the pad's printed words stay as on paper)
HI_PAIRS = (("Follow-up", "फ़ॉलो-अप"),
            # owner 2026-12-27: owners who are not doctors write prescriptions in the booked doctor's name (ak_visit.write_as)
            ("You are writing for", "आप इनके लिए लिख रहे हैं:"),
            ("It goes to the patient in the doctor's name. The clinic keeps a note that you typed it.",
             "यह पर्चा डॉक्टर के नाम से मरीज़ को जाता है। क्लिनिक यह लिखकर रखता है कि इसे आपने टाइप किया।"),
            ("The doctor's name and registration go on the prescription.", "डॉक्टर का नाम और रजिस्ट्रेशन पर्चे पर आता है।"),
            ("Typed by", "टाइप किया:"), ("Only the clinic sees this.", "यह सिर्फ़ क्लिनिक देखता है।"))


def _merge():
    import json  # noqa: PLC0415
    import ak_home as H  # noqa: PLC0415
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
