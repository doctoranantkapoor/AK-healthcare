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
- Dr. Siddharth's own pad (owner 2026-12-28, photo: "ये है डॉक्टर सिद्धार्थ कपूर का प्रिस्क्रिप्शन पैड का पेज, ये लगा दो अब"):
  "KAPOOR DENTAL CLINIC" with the KC circle, Dr. Siddharth Kapoor and Dr. Chandni Kapoor as printed, the red
  "उपलब्ध सुविधायें" list on the left, the dental chair from the photo as the watermark in the middle (public/pads/
  sid-chair.webp), the small photo of a dentist and patient at the bottom, and the pad's three bottom lines and
  address. His mobile number and email, printed on the paper, are left out (PRIVATE_PHONES rule).
- Watermarks (owner, same day: "दोनों में जो वाटर मार्क्स है उन्हें डाल दो ... अगर ... किसी में भी वाटर मार्क नहीं है तो एक ही
  हेल्थ केयर का वाटर मार्क बना के डाल देना"): Dr. Siddharth's pad has the chair; Dr. Anil's pad has none in the
  middle, so it keeps the AK Healthcare watermark (ak_visit.RX_WM). Dr. Anil's top-right stethoscope is now the photo
  from his pad (public/pads/anil-steth.jpg) instead of a drawing.
- The local routes /pads/<name> and /js/<name> only answer test runs: on Vercel public/ is served by the CDN.
"""
import os
import re

import ak_app as A
import ak_doctors
from ak_app import esc

PAD_DOCS = {"anil", "sid"}

ADDR = "Opp. Kamal Cinema, Palia Kalan, Kheri-262902"
CLOSED = "रविवार बन्द"
BAND = "Permitted for management\u2003Address and Identity - Not Verified"
# (name, small lines under the name, role) exactly as printed on the pad (Dr. Siddharth's phone number left out)
COLS = (("Dr. A.K. Kapoor", ("M.B.B.S., M.D. (Med.) Lko.", "U.P.M.C. 17204"), "Consulting Physician"),
        ("Dr. Siddharth Kapoor", ("M.D.S.",), "मुख व दंत रोग विशेषज्ञ"),
        ("Dr. Chandni Kapoor", ("B.D.S.",), "Dental Surgeon"))
SHARE_DOC = {"anil": "Dr. A.K. Kapoor, M.B.B.S., M.D. (Med.) Lko., U.P.M.C. 17204, Consulting Physician",
             "sid": "Dr. Siddharth Kapoor, B.D.S, M.D.S (HONS), M.I.D.A, Reg. No. 8047 (U.P. State Dental Council, Lko.)"}
SHARE_NAME = {"anil": "Kapoor Clinic", "sid": "Kapoor Dental Clinic"}

KC = ('<svg class="pad-kcl" viewBox="0 0 72 60" aria-hidden="true"><ellipse cx="36" cy="30" rx="34" ry="28" fill="#fff" stroke="#C7D2E6" stroke-width="1.5"/>'
      '<text x="31" y="40" text-anchor="middle" font-family="Georgia,\'Times New Roman\',serif" font-size="29" font-weight="700" fill="#3D3F7E">KC</text>'
      '<path d="M47 16c6 3 7 12 2 17" fill="none" stroke="#6E9BC4" stroke-width="2" stroke-linecap="round"/><circle cx="48.5" cy="35" r="2.6" fill="#6E9BC4"/>'
      '<path d="M18 49h30" stroke="#C0392B" stroke-width="1.6" stroke-dasharray="1.5 3" stroke-linecap="round"/></svg>')

# the stethoscope photo in the top right corner, from the paper pad
STETH = '<img class="pad-steth" src="/pads/anil-steth.jpg?v=1" alt="" width="200" height="140">'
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
.pad-top{position:relative}.pad-steth{position:absolute;right:0;top:0;width:clamp(96px,30vw,150px);height:auto;opacity:.5;z-index:0;mix-blend-mode:multiply;-webkit-mask-image:linear-gradient(to left,#000 55%,transparent);mask-image:linear-gradient(to left,#000 55%,transparent)}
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


def sheet(key, date_txt, b, d, kind, rx_no, inner, wm=""):
    """The whole pad around what the doctor wrote (inner = the prescription's sections, signature and last lines).
    b = the booking, d = visit_notes.details (age, sex, weight ...)."""
    if key == "sid":
        return dental_sheet(date_txt, b, d, kind, rx_no, inner)
    import ak_rxfmt as F  # noqa: PLC0415
    pt = ([f'<div><span>Patient</span> <b>{esc(b.get("patient_name") or "Patient")}</b></div>']
          + ([f'<div><span>Age / Sex</span> <b>{F.age_sex(d)}</b></div>'] if F.age_sex(d) else [])
          + ([f'<div><span>Weight</span> <b>{F.val("weight", d["weight"])}</b></div>'] if d.get("weight") else [])
          + ([f'<div><span>Consultation</span> <b>{kind}</b></div>'] if kind else [])
          + ([f'<div class="rx-no"><span>Rx No.</span> <b>{rx_no}</b></div>'] if rx_no else []))  # none on a typed photo
    return ('<div class="pad" id="rxsheet">' + TOP + '<div class="pad-body">' + DOCS
            + f'<div class="pad-rx">{wm}<div class="pad-date"><span>Date</span> <b>{date_txt}</b></div>' + RXSYM
            + f'<div class="pad-pt">{"".join(pt)}</div>'
            + inner + '</div></div>' + FOOT + '</div>'
            + f'<a class="noprint pad-map sm" href="{ak_doctors.MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a>')


# ------------------------------------------------------------------ Dr. Siddharth Kapoor: Kapoor Dental Clinic pad
D_ADDR = "Address: Opp Kamal Cinema, Palia Kalan Kheri, U.P. 262902"
D_LEFT = ("Dr. Siddharth Kapoor", ("B.D.S, M.D.S (HONS)", "M.I.D.A", "Reg. No. 8047", "(U.P. State Dental Council, Lko.)"))
D_RIGHT = ("Dr. Chandni Kapoor", ("B.D.S (HONS)", "Dental Surgeon, M.I.D.A", "Reg. No. 6996", "(U.P. State Dental Council, Lko)"))
D_BAND = "आधुनिक मशीनों द्वारा दाँतों का सफल इलाज"
D_ROLE = ("आरो डेन्टल सर्जन", "दाँत एवं मुँह रोग विशेषज्ञ")
D_FAC = ("बच्चों के समस्त दाँतों की समस्याओं का इलाज", "रूट कैनाल थेरेपी (आर०सी०टी०) दाँत की नसों का इलाज",
         "अल्ट्रासोनिक जापानी स्केलर द्वारा गन्दे दाँतों की सफाई", "टेढ़े-मेढ़े व बाहर निकले हुये दाँतों को ठीक करना (Orthodontic Treatment)",
         "हिलते हुए दाँतों को इलाज (Spliting) द्वारा मजबूत करना", "अत्याधुनिक मशीन द्वारा पायरिया का इलाज",
         "टूटे हुए जबड़े को आपरेशन द्वारा ठीक करना (Plating Method)", "मुँह की समस्त बीमारियों का लेजर मशीन द्वारा इलाज",
         "कम्प्यूटराइज्ड दाँतों का एक्स-रे", "जर्मनी मशीन द्वारा दाँत के रंग का मशाला भरना", "लेजर मशीन द्वारा दाँतों की Bleaching",
         "ओरल कैन्सर डिटेक्सन क्लीनिक", "दाँत निकालने की सुविधा", "कृत्रिम बत्तीसी", "एफ.पी.डी.", "आर.पी.डी.", "इम्प्लान्ट")
D_VALID = "पर्चा केवल पाँच दिन के लिये मान्य"
D_TIME = "मिलने का समय : 9.00 बजे से 3.00 बजे, 5.00 बजे से 8.00 बजे तक"
D_ML = "मेडिकोलीगल कार्यो हेतु मान्य नही।"
D_KC = ('<svg class="dp-kc" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="31" fill="#3B2D7A"/>'
        '<circle cx="32" cy="32" r="27.5" fill="none" stroke="#fff" stroke-width="1.6"/>'
        '<text x="25" y="35" text-anchor="middle" font-family="Georgia,\'Times New Roman\',serif" font-size="27" font-weight="700" fill="#fff">K</text>'
        '<text x="39" y="51" text-anchor="middle" font-family="Georgia,\'Times New Roman\',serif" font-size="23" font-weight="700" fill="#fff">C</text></svg>')
_doc = lambda n, qs, side: (f'<div class="dp-doc {side}"><b>{n}</b>' + "".join(f"<small>{q}</small>" for q in qs) + "</div>")
D_TOP = ('<div class="dp-top" translate="no">' + D_KC + '<div class="dp-head"><b class="dp-name">KAPOOR DENTAL CLINIC</b>'
         '<div class="dp-row">' + _doc(*D_LEFT, "l")
         + f'<div class="dp-mid"><span class="dp-band" lang="hi">{D_BAND}</span>'
         + "".join(f'<em lang="hi">{r}</em>' for r in D_ROLE) + "</div>" + _doc(*D_RIGHT, "r") + "</div></div></div>")
D_SIDE = ('<aside class="dp-side" translate="no" lang="hi"><span class="dp-fac">उपलब्ध सुविधायें</span><ul>'
          + "".join(f"<li>{x}</li>" for x in D_FAC) + "</ul></aside>")
D_WM = '<img class="dp-wm" src="/pads/sid-chair.webp?v=1" alt="" aria-hidden="true" width="560" height="513">'
D_CORNER = '<img class="dp-corner" src="/pads/sid-corner.jpg?v=1" alt="" width="264" height="190">'
D_FOOT = ('<div class="dp-foot" translate="no" lang="hi">'
          f'<p class="dp-valid">{D_VALID}</p><div class="dp-time">{D_TIME}</div><p class="dp-ml">{D_ML} <span>({CLOSED})</span></p>'
          f'<div class="dp-addr" lang="en">{D_ADDR}</div></div>')


def dental_sheet(date_txt, b, d, kind, rx_no, inner):
    import ak_rxfmt as F  # noqa: PLC0415
    place = esc(b.get("patient_place") or "")
    line = lambda lab, v, cls="": f'<span class="dp-f {cls}"><i translate="no">{lab}</i> <b>{v or "&nbsp;"}</b></span>'
    pt = ('<div class="dp-pt">'
          '<div>' + line("मरीज का नाम", esc(b.get("patient_name") or "Patient"), "grow")
          + line("आयु", F.val("age", d["age"]) if d.get("age") else "") + line("लिंग", f'<span>{esc(d["sex"])}</span>' if d.get("sex") else "") + "</div>"
          '<div>' + line("पता", place, "grow") + line("दिनांक", date_txt) + "</div>"
          '<div class="dp-sub">' + (f'<span><span>Consultation</span> <b>{kind}</b></span>' if kind else "")
          + (f'<span><span>Weight</span> <b>{F.val("weight", d["weight"])}</b></span>' if d.get("weight") else "")
          + (f'<span class="rx-no"><span>Rx No.</span> <b>{rx_no}</b></span>' if rx_no else "") + '</div></div>')
    return ('<div class="pad dpad" id="rxsheet">' + D_TOP + '<div class="pad-body">' + D_SIDE
            + f'<div class="pad-rx dp-rx">{D_WM}{pt}<div class="dp-sym" aria-hidden="true" translate="no">R<sub>x</sub></div>'
            + inner + D_CORNER + '</div></div>' + D_FOOT + '</div>'
            + f'<a class="noprint pad-map sm" href="{ak_doctors.MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a>')


def top(key):
    """The pad's top for the doctor's writing page."""
    return D_TOP if key == "sid" else TOP


def foot(key):
    return D_FOOT if key == "sid" else FOOT


DPAD_CSS = """
.dpad,.dpad-form{--dn:#2C2470;--dr:#C62828;--dy:#FFE34D}
.dp-top{display:flex;align-items:center;gap:10px;padding:12px 12px 8px;border-bottom:1.5px solid #3B2D7A;background:#fff}
.dp-kc{flex:none;width:clamp(54px,15vw,78px);height:auto}
.dp-head{flex:1;min-width:0}
.dp-name{display:block;font:900 clamp(16px,5vw,40px)/1 'Arial Black','Helvetica Neue',Arial,sans-serif;color:var(--dn);letter-spacing:.01em}
.dp-row{display:flex;align-items:flex-start;gap:6px;margin-top:4px}
.dp-doc{flex:1;min-width:0}.dp-doc.r{text-align:right}.dp-doc.l{text-align:left}
.dp-doc b{display:block;color:var(--dn);font-weight:700;font-size:clamp(10px,2.9vw,14px)}
.dp-doc small{display:block;color:#33334A;font-size:clamp(7.5px,2.05vw,9.5px);line-height:1.25;font-weight:600}
.dp-mid{flex:none;max-width:42%;text-align:center;display:flex;flex-direction:column;align-items:center;gap:1px}
.dp-band{display:inline-block;background:linear-gradient(90deg,#3B2D7A,#6A5FB0);color:#fff;font-weight:700;font-size:clamp(8px,2.3vw,11px);padding:2px 8px;border-radius:3px}
.dp-mid em{font-style:normal;color:var(--dr);font-weight:700;font-size:clamp(8.5px,2.4vw,11px)}
.dp-side{flex:none;width:28%;padding:12px 6px 12px 6px;border-right:1.5px solid #3B2D7A}
.dp-fac{display:block;width:max-content;max-width:100%;margin:0 auto 8px;background:var(--dr);color:#fff;font-weight:800;border-radius:7px;padding:3px 10px;font-size:clamp(10px,2.9vw,14px)}
.dp-side ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.dp-side li{position:relative;padding-left:12px;font-size:clamp(8.5px,2.35vw,11.5px);line-height:1.35;color:#22232E;font-weight:600}
.dp-side li::before{content:"";position:absolute;left:1px;top:.45em;width:7px;height:7px;border-radius:50%;background:var(--dr)}
.dp-rx{position:relative;isolation:isolate}
.dp-wm{position:absolute;left:50%;top:44%;width:min(88%,520px);height:auto;transform:translate(-50%,-50%);opacity:.42;z-index:-1;pointer-events:none}
.dp-pt{display:flex;flex-direction:column;gap:6px;font-size:14px}
.dp-pt>div{display:flex;gap:6px 10px;flex-wrap:wrap;align-items:flex-end}
.dp-f{display:inline-flex;gap:4px;align-items:flex-end;min-width:0}.dp-f.grow{flex:1 1 60%}
.dp-f i{font-style:normal;color:#33334A;font-weight:700;white-space:nowrap}
.dp-f b{flex:1;min-width:36px;border-bottom:1.5px dotted #6B6E7C;padding:0 4px}
.dp-sub{font-size:13px;color:#4A4C5C}.dp-sub>span{margin-right:12px}
.dp-sym{font:700 28px/1 Georgia,'Times New Roman',serif;color:#22232E}.dp-sym sub{font-size:19px;vertical-align:-6px}
.dp-corner{align-self:flex-end;width:clamp(110px,30%,170px);height:auto;margin-top:auto;border-radius:4px 4px 0 0}
.dp-foot{text-align:center;border-top:1.5px solid #3B2D7A;margin-top:0}
.dp-foot p{margin:4px 6px;font-weight:700;font-size:clamp(10.5px,3vw,14px);color:#22232E}
.dp-time{background:var(--dy);color:var(--dr);font-weight:800;font-size:clamp(10.5px,3vw,15px);padding:5px 8px}
.dp-ml span{color:var(--dr)}
.dp-addr{border-top:1.5px solid #3B2D7A;padding:6px 8px;font-weight:600;font-size:clamp(10px,2.8vw,13.5px);color:#22232E}
.dpad .pad-rx .rx-sec small{color:var(--dn)}
.pad-form.dpad-form .dp-top{margin:-18px -18px 0}.pad-form.dpad-form .dp-foot{margin:12px -18px -18px}
@media print{.dpad .pad-body{flex:1}}
"""
A.CSS_PARTS.append(DPAD_CSS)


@A.app.get("/pads/<name>")
def pad_picture(name):
    """Local test runs only: on Vercel, public/pads/ is served by the CDN before the app is asked."""
    p = os.path.join(A.PUBLIC_DIR, "pads", name)
    if not re.fullmatch(r"(anil-steth\.jpg|sid-corner\.jpg|sid-chair\.webp)", name) or not os.path.isfile(p):
        return ("", 404)
    r = A.app.response_class(open(p, "rb").read(), mimetype="image/webp" if name.endswith(".webp") else "image/jpeg")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


@A.app.get("/js/<name>")
def js_file(name):
    """Local test runs only (public/js/ on Vercel): html2canvas for Share PDF."""
    p = os.path.join(A.PUBLIC_DIR, "js", name)
    if name != "html2canvas.min.js" or not os.path.isfile(p):
        return ("", 404)
    r = A.app.response_class(open(p, "rb").read(), mimetype="text/javascript")
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r


def share_head(key):
    """First lines of the Share text for a pad prescription."""
    return [f"Prescription · {SHARE_NAME.get(key, 'Kapoor Clinic')}", SHARE_DOC.get(key, ""), ADDR]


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
