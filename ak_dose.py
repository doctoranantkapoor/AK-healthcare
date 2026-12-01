"""Child medicine dose calculator, for the clinic's doctors only (/dose).

Pick an illness and the usual medicines appear with doses worked out for the child's weight and age; or pick one
medicine. The doctor can change every number. Doses are standard starting points from common paediatric references
(IAP Drug Formulary, WHO, NTEP for TB, BNF for Children, product labels); the page says to check them. Nothing is
stored: the child's details stay in the doctor's browser and go only on the printed dose slip (English or Hindi).

Owner's request (1 Dec 2026): calculate children's medicine doses by age, sex and weight, and list medicines by illness
(for example fever, tuberculosis, bone tuberculosis). Sex is used to check the weight against the usual weight for age.
"""
import json

from flask import g

import ak_app as A

app = A.app
esc = A.esc

# form: [label printed on the box, mg, mL (0 = tablet/capsule), type: liquid | drops | tab | cap]
MEDS = {
    "paracetamol": {"name": "Paracetamol", "kind": "dose", "mgkg": 15, "every": 6, "maxdose": 1000, "maxday_mgkg": 60, "maxday": 4000, "prn": True,
                    "range": "10–15 mg/kg per dose, every 4–6 hours, max 4 doses a day (60 mg/kg/day)",
                    "warnm": [3, "Under 3 months: give only after examining the baby."],
                    "forms": [["Drops 100 mg/mL", 100, 1, "drops"], ["Syrup 120 mg/5 mL", 120, 5, "liquid"], ["Syrup 125 mg/5 mL", 125, 5, "liquid"],
                              ["Syrup 250 mg/5 mL", 250, 5, "liquid"], ["Tablet 500 mg", 500, 0, "tab"]]},
    "ibuprofen": {"name": "Ibuprofen", "kind": "dose", "mgkg": 10, "every": 8, "maxdose": 400, "maxday_mgkg": 30, "maxday": 2400, "prn": True, "minm": 3, "mink": 5,
                  "range": "5–10 mg/kg per dose, every 6–8 hours, max 30 mg/kg/day",
                  "note": "Give after food. Avoid in dehydration, kidney disease, bleeding problems, or asthma made worse by NSAIDs.",
                  "forms": [["Syrup 100 mg/5 mL", 100, 5, "liquid"], ["Tablet 200 mg", 200, 0, "tab"], ["Tablet 400 mg", 400, 0, "tab"]]},
    "amoxicillin": {"name": "Amoxicillin", "kind": "day", "mgkg": 40, "doses": 3, "maxdose": 500, "maxday": 1500, "days": 5,
                    "range": "25–50 mg/kg/day in 3 doses", "note": "Ask about penicillin allergy.",
                    "forms": [["Drops 100 mg/mL", 100, 1, "drops"], ["Syrup 125 mg/5 mL", 125, 5, "liquid"], ["Syrup 250 mg/5 mL", 250, 5, "liquid"],
                              ["Capsule 250 mg", 250, 0, "cap"], ["Capsule 500 mg", 500, 0, "cap"]]},
    "amox_high": {"name": "Amoxicillin (high dose)", "kind": "day", "mgkg": 90, "doses": 2, "maxdose": 2000, "maxday": 4000, "days": 5,
                  "range": "80–90 mg/kg/day in 2 doses", "note": "Ask about penicillin allergy.",
                  "forms": [["Drops 100 mg/mL", 100, 1, "drops"], ["Syrup 250 mg/5 mL", 250, 5, "liquid"], ["Capsule 500 mg", 500, 0, "cap"]]},
    "coamox": {"name": "Amoxicillin + clavulanic acid", "kind": "day", "mgkg": 45, "doses": 2, "maxdose": 875, "maxday": 1750, "days": 5,
               "range": "25–45 mg/kg/day of amoxicillin in 2 doses (7:1 syrups); 90 mg/kg/day only with the ES 14:1 syrup",
               "note": "Dose is worked out on the amoxicillin part. Ask about penicillin allergy.",
               "forms": [["Syrup 228.5 mg/5 mL (7:1, amoxicillin 200 mg)", 200, 5, "liquid"], ["Syrup 457 mg/5 mL (7:1, amoxicillin 400 mg)", 400, 5, "liquid"],
                         ["ES syrup 642.9 mg/5 mL (14:1, amoxicillin 600 mg)", 600, 5, "liquid"]]},
    "azithromycin": {"name": "Azithromycin", "kind": "dose", "mgkg": 10, "every": 24, "maxdose": 500, "maxday": 500, "days": 3, "minm": 6,
                     "range": "10 mg/kg once a day for 3 days (max 500 mg)",
                     "forms": [["Syrup 100 mg/5 mL", 100, 5, "liquid"], ["Syrup 200 mg/5 mL", 200, 5, "liquid"], ["Tablet 250 mg", 250, 0, "tab"], ["Tablet 500 mg", 500, 0, "tab"]]},
    "cetirizine": {"name": "Cetirizine", "kind": "age", "minm": 6, "bands": [[6, 24, 2.5, 24], [24, 72, 2.5, 24], [72, 144, 5, 24], [144, 2400, 10, 24]],
                   "range": "By age: 6 months–5 years 2.5 mg, 6–11 years 5 mg, 12 years and over 10 mg, once a day",
                   "note": "Not for the common cold.",
                   "forms": [["Syrup 5 mg/5 mL", 5, 5, "liquid"], ["Tablet 10 mg", 10, 0, "tab"]]},
    "ondansetron": {"name": "Ondansetron", "kind": "dose", "mgkg": 0.15, "every": 8, "maxdose": 4, "maxday": 12, "minm": 6, "prn": True,
                    "range": "0.15 mg/kg per dose (max 4 mg), usually a single dose",
                    "forms": [["Syrup 2 mg/5 mL", 2, 5, "liquid"], ["Tablet 2 mg", 2, 0, "tab"], ["Tablet 4 mg", 4, 0, "tab"]]},
    "metronidazole": {"name": "Metronidazole", "kind": "dose", "mgkg": 7.5, "every": 8, "maxdose": 400, "maxday": 1200, "days": 5,
                      "range": "7.5 mg/kg per dose, 3 times a day", "note": "Give with food. Bitter taste.",
                      "forms": [["Suspension 200 mg/5 mL", 200, 5, "liquid"], ["Tablet 200 mg", 200, 0, "tab"], ["Tablet 400 mg", 400, 0, "tab"]]},
    "zinc": {"name": "Zinc", "kind": "age", "bands": [[0, 6, 10, 24], [6, 2400, 20, 24]], "days": 14,
             "range": "10 mg (under 6 months) or 20 mg once a day for 14 days",
             "forms": [["Syrup 20 mg/5 mL", 20, 5, "liquid"], ["Dispersible tablet 20 mg", 20, 0, "tab"]]},
    "isoniazid": {"name": "Isoniazid (H)", "kind": "dose", "mgkg": 10, "every": 24, "maxdose": 300, "maxday": 300,
                  "range": "10 mg/kg (7–15) once a day, max 300 mg", "lo": 7, "hi": 15, "note": "Give pyridoxine (vitamin B6) with it.",
                  "forms": [["Tablet 100 mg", 100, 0, "tab"], ["Tablet 300 mg", 300, 0, "tab"]]},
    "rifampicin": {"name": "Rifampicin (R)", "kind": "dose", "mgkg": 15, "every": 24, "maxdose": 600, "maxday": 600,
                   "range": "15 mg/kg (10–20) once a day, max 600 mg", "lo": 10, "hi": 20, "note": "Empty stomach. Urine and tears turn orange-red.",
                   "forms": [["Syrup 100 mg/5 mL", 100, 5, "liquid"], ["Capsule 150 mg", 150, 0, "cap"], ["Capsule 300 mg", 300, 0, "cap"], ["Capsule 450 mg", 450, 0, "cap"]]},
    "pyrazinamide": {"name": "Pyrazinamide (Z)", "kind": "dose", "mgkg": 35, "every": 24, "range": "35 mg/kg (30–40) once a day", "lo": 30, "hi": 40,
                     "forms": [["Tablet 500 mg", 500, 0, "tab"], ["Tablet 750 mg", 750, 0, "tab"]]},
    "ethambutol": {"name": "Ethambutol (E)", "kind": "dose", "mgkg": 20, "every": 24, "range": "20 mg/kg (15–25) once a day", "lo": 15, "hi": 25,
                   "note": "Check eyesight and colour vision if the child is old enough.",
                   "forms": [["Tablet 200 mg", 200, 0, "tab"], ["Tablet 400 mg", 400, 0, "tab"], ["Tablet 800 mg", 800, 0, "tab"]]},
    "custom": {"name": "Other medicine", "kind": "dose", "mgkg": 0, "every": 8, "custom": True, "range": "Enter the dose you want to use",
               "forms": [["Your strength", 100, 5, "liquid"]]},
}
TB_EN, TB_HI = "for 6 months (2 + 4)", "6 महीने तक (2 + 4)"
TB12_EN, TB12_HI = "for 12 months (2 + 10)", "12 महीने तक (2 + 10)"
Z_EN, Z_HI = "for the first 2 months only", "केवल पहले 2 महीने"
TB_PARENT = ("Give the TB medicines every day for the full time, even when the child feels well. Never stop them without asking the doctor.",
             "TB की दवाइयाँ पूरे समय तक रोज़ दें, बच्चा ठीक लगे तब भी। डॉक्टर से पूछे बिना कभी बंद न करें।")
PYRIDOXINE = {"text": True, "name": "Pyridoxine (vitamin B6)", "en": "Pyridoxine (vitamin B6): once a day with isoniazid, as the doctor advises.",
              "hi": "पाइरिडॉक्सिन (विटामिन B6): आइसोनियाज़िड के साथ दिन में एक बार, जैसा डॉक्टर बताएँ।"}


def tb_items(long):
    d_en, d_hi = (TB12_EN, TB12_HI) if long else (TB_EN, TB_HI)
    return [{"med": "isoniazid", "role": "Whole course", "dur_en": d_en, "dur_hi": d_hi},
            {"med": "rifampicin", "role": "Whole course", "dur_en": d_en, "dur_hi": d_hi},
            {"med": "pyrazinamide", "role": "First 2 months", "dur_en": Z_EN, "dur_hi": Z_HI},
            {"med": "ethambutol", "role": "Whole course", "dur_en": d_en, "dur_hi": d_hi},
            dict(PYRIDOXINE, role="With isoniazid")]


TB_NOTES = ["Confirm the diagnosis and test for rifampicin resistance (CBNAAT / Truenat) before starting.",
            "Treat under NTEP: notify the case on Ni-kshay; medicines are free. Prefer the NTEP paediatric fixed-dose combination tablets by weight band.",
            "Over 25 kg or adolescents: use the NTEP adult weight bands.", "Check weight every month and change the dose as the child grows."]

CONDS = {
    "fever": {"syn": ['bukhar', 'बुखार', 'pyrexia'], "name": "Fever", "items": [{"med": "paracetamol", "role": "First choice"}, {"med": "ibuprofen", "role": "Alternative (over 3 months)"}],
              "notes": ["Treat the child's comfort, not the number. Look for the cause.", "Do not alternate paracetamol and ibuprofen routinely."],
              "red": ["Under 3 months with fever of 38 °C or more: examine urgently.", "Drowsy, stiff neck, rash that does not fade, fits, fast breathing or dehydration: refer."],
              "parent": ("See the doctor again if the fever lasts more than 3 days, or if the child is very sleepy, has fits, a rash, trouble breathing, or stops drinking.",
                         "अगर बुखार 3 दिन से ज़्यादा रहे, या बच्चा बहुत सुस्त हो, झटके आएँ, दाने हों, साँस लेने में दिक्कत हो, या पीना बंद कर दे, तो फिर से डॉक्टर को दिखाएँ।")},
    "toothache": {"syn": ['tooth pain', 'dental pain', 'दाँत दर्द'], "name": "Toothache", "items": [{"med": "ibuprofen", "role": "First choice for tooth pain"}, {"med": "paracetamol", "role": "Alternative"}],
                  "notes": ["Pain medicine is a bridge: the tooth needs treatment."],
                  "red": ["Facial swelling, fever or trouble opening the mouth: treat as a dental infection."],
                  "parent": ("Pain medicine helps for now. The tooth still needs treatment at the clinic.",
                             "दर्द की दवा अभी आराम देगी। दाँत का इलाज क्लिनिक में करवाना ज़रूरी है।")},
    "dental_infection": {"syn": ['dental abscess', 'tooth abscess', 'abscess', 'tooth infection'], "name": "Dental infection or abscess", "items": [
        {"med": "amoxicillin", "role": "First choice, with treatment of the tooth"},
        {"med": "metronidazole", "role": "Add for a severe infection", "off": True},
        {"med": "azithromycin", "role": "If allergic to penicillin", "off": True},
        {"med": "ibuprofen", "role": "For pain"}],
        "notes": ["Antibiotics only for spreading swelling, fever or an unwell child. Drain or treat the tooth.", "Review in 2 to 3 days."],
        "red": ["Swelling spreading to the eye or neck, trouble swallowing or breathing: send to hospital now."],
        "parent": ("Finish all the antibiotic. Go to hospital at once if the swelling spreads to the eye or neck, or the child has trouble swallowing or breathing.",
                   "एंटीबायोटिक का पूरा कोर्स करें। अगर सूजन आँख या गर्दन तक फैले, या निगलने या साँस लेने में दिक्कत हो, तो तुरंत अस्पताल जाएँ।")},
    "ear": {"syn": ['ear infection', 'otitis media', 'otitis', 'ear pain'], "name": "Ear infection (acute otitis media)", "items": [
        {"med": "amox_high", "role": "First choice: 7 days (10 days under 2 years)", "set": {"days": 7, "days_u2": 10}},
        {"med": "coamox", "role": "If no better in 48–72 hours or amoxicillin in the last 30 days", "off": True, "form": 2,
         "set": {"mgkg": 90, "maxdose": 2000, "maxday": 4000, "days": 7, "days_u2": 10,
                 "range": "90 mg/kg/day of amoxicillin in 2 doses, only with the ES 14:1 syrup"}},
        {"med": "paracetamol", "role": "For pain"}],
        "notes": ["Over 2 years with mild symptoms: pain relief and review in 48 hours is an option."],
        "red": ["Swelling or redness behind the ear, stiff neck or drowsiness: refer."],
        "parent": ("Finish all the antibiotic. Come back if there is no improvement in 2 to 3 days, or if there is swelling behind the ear.",
                   "एंटीबायोटिक का पूरा कोर्स करें। 2 से 3 दिन में आराम न हो, या कान के पीछे सूजन हो, तो फिर से दिखाएँ।")},
    "throat": {"syn": ['sore throat', 'strep throat', 'pharyngitis', 'tonsillitis'], "name": "Sore throat (likely strep)", "items": [
        {"med": "amoxicillin", "role": "First choice: 10 days", "set": {"mgkg": 50, "doses": 2, "maxdose": 500, "maxday": 1000, "days": 10,
                                                                         "range": "Strep throat: 50 mg/kg/day in 1–2 doses for 10 days, max 1,000 mg a day"}},
        {"med": "azithromycin", "role": "If allergic to penicillin: 5 days", "off": True,
         "set": {"mgkg": 12, "days": 5, "range": "Strep throat: 12 mg/kg once a day for 5 days, max 500 mg"}},
        {"med": "paracetamol", "role": "For pain"}],
        "notes": ["Most sore throats are viral and need no antibiotic."],
        "red": ["Drooling, cannot swallow, muffled voice or trouble breathing: refer urgently."],
        "parent": ("Finish the full course of the antibiotic, even if the child feels better.", "बच्चा ठीक लगे तब भी एंटीबायोटिक का पूरा कोर्स दें।")},
    "pneumonia": {"syn": ['chest infection'], "name": "Pneumonia (not severe)", "items": [{"med": "amox_high", "role": "First choice: 5 days"}, {"med": "paracetamol", "role": "For fever"}],
                  "notes": ["For a child well enough to treat at home."],
                  "red": ["Chest indrawing, oxygen below 92%, cannot drink, very sleepy, or under 2 months: refer to hospital."],
                  "parent": ("Finish all the antibiotic. Go to hospital at once if breathing gets faster or harder, the lips look blue, or the child cannot drink.",
                             "एंटीबायोटिक का पूरा कोर्स करें। अगर साँस तेज़ या भारी हो जाए, होंठ नीले लगें, या बच्चा पी न सके, तो तुरंत अस्पताल जाएँ।")},
    "allergy": {"syn": ['itching', 'hives', 'urticaria', 'allergic rhinitis'], "name": "Allergy, itching or hives", "items": [{"med": "cetirizine", "role": "First choice"}],
                "notes": ["Not for the common cold."],
                "red": ["Swelling of the lips or tongue, wheeze or trouble breathing: anaphylaxis, give adrenaline and call 112."],
                "parent": ("Call 112 at once if the lips or tongue swell or the child has trouble breathing.",
                           "अगर होंठ या जीभ सूजे या साँस लेने में दिक्कत हो, तो तुरंत 112 पर कॉल करें।")},
    "cold": {"syn": ['cough', 'cold', 'common cold', 'khansi', 'खाँसी'], "name": "Cough and cold", "items": [{"med": "paracetamol", "role": "Only if fever or discomfort"}],
             "notes": ["No antibiotics. Saline nose drops, warm fluids, honey only over 1 year.", "Avoid cough and cold syrups under 4 years."],
             "red": ["Fast breathing, chest indrawing, wheeze or fever over 3 days: re-examine."],
             "parent": ("Colds get better on their own in about a week. Give plenty of fluids. Come back if breathing is fast or hard, or fever lasts more than 3 days.",
                        "सर्दी-ज़ुकाम लगभग एक हफ़्ते में अपने आप ठीक हो जाता है। खूब पानी और तरल दें। अगर साँस तेज़ या भारी हो, या बुखार 3 दिन से ज़्यादा रहे, तो फिर से दिखाएँ।")},
    "diarrhoea": {"syn": ['diarrhea', 'loose motions', 'loose motion', 'vomiting', 'gastroenteritis', 'dast', 'दस्त'], "name": "Loose motions and vomiting", "items": [
        {"text": True, "name": "ORS", "role": "First choice",
         "en": "ORS: after each loose stool give 50–100 mL (under 2 years) or 100–200 mL (2 to 10 years), in small sips.",
         "hi": "ORS: हर पतले दस्त के बाद 50–100 mL (2 साल से छोटे) या 100–200 mL (2 से 10 साल), छोटे-छोटे घूँट में।"},
        {"med": "zinc", "role": "For 14 days"},
        {"med": "ondansetron", "role": "Only if vomiting stops ORS (over 6 months), usually one dose", "off": True}],
        "notes": ["No antibiotics unless there is blood in the stool.", "Keep breastfeeding and normal food."],
        "red": ["Sunken eyes, very sleepy, cannot drink, very little urine: severe dehydration, refer for IV fluids."],
        "parent": ("Give ORS after every loose stool and keep feeding. Come back at once if the child is very sleepy, cannot drink, passes very little urine, or there is blood in the stool.",
                   "हर पतले दस्त के बाद ORS दें और खाना-पीना जारी रखें। अगर बच्चा बहुत सुस्त हो, पी न सके, पेशाब बहुत कम हो, या मल में खून हो, तो तुरंत दिखाएँ।")},
    "tb": {"syn": ['tuberculosis', 'tb', 'pulmonary tb', 'lung tb'], "name": "Tuberculosis (lungs and most other TB)", "items": tb_items(False),
           "notes": ["2 months of HRZE (intensive phase), then 4 months of HRE (continuation phase), daily."] + TB_NOTES,
           "red": ["Breathlessness, coughing blood, severe weight loss, or no improvement after 2 months: review and test for drug resistance."],
           "parent": TB_PARENT},
    "tb_bone": {"syn": ['bone tb', 'spine tb', 'spinal tb', "pott's disease", 'joint tb', 'osteoarticular tb'], "name": "Bone and joint TB (including spine)", "items": tb_items(True),
                "notes": ["2 months of HRZE, then 10 months of HRE (12 months in all), daily.", "Orthopaedic review; immobilise or operate as advised."] + TB_NOTES,
                "red": ["Spine TB with weakness of the legs, or loss of bladder or bowel control: urgent referral."],
                "parent": TB_PARENT},
    "tb_brain": {"syn": ['tb meningitis', 'tubercular meningitis', 'brain tb'], "name": "TB meningitis (hospital care)", "items": tb_items(True),
                 "notes": ["Admit to hospital. 2 months of HRZE, then 10 months of HRE, with steroids as per NTEP."] + TB_NOTES,
                 "red": ["This is an emergency: start treatment in hospital."], "parent": TB_PARENT},
}

# WHO median weight for age (kg), at 0, 3, 6, 9, 12, 18, 24, 36 … 120 months; used only to check the weight entered
WHO = {"m": [0, 3, 6, 9, 12, 18, 24, 36, 48, 60, 72, 84, 96, 108, 120],
       "boy": [3.3, 6.4, 7.9, 8.9, 9.6, 10.9, 12.2, 14.3, 16.3, 18.3, 20.5, 22.9, 25.4, 28.1, 31.2],
       "girl": [3.2, 5.8, 7.3, 8.2, 8.9, 10.2, 11.5, 13.9, 16.1, 18.2, 20.2, 22.4, 25.0, 28.2, 31.9]}


def allowed():
    """Owners and clinic staff only: this is a prescribing aid, not for parents."""
    email = (g.user.get("email") or "").lower()
    if email in A.OWNER_EMAILS:
        return True
    try:
        return bool(A.db_get("staff", email=f"eq.{email}", select="email"))
    except Exception:
        return False


DOSE_CSS = """<style>
.dose-in{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.dose-in .wide{grid-column:1/-1}
@media (min-width:700px){.dose-in{grid-template-columns:2fr 1fr 1fr 1fr 1fr}.dose-in .wide{grid-column:auto}}
.wcheck{font-size:13px;color:var(--muted)}.wcheck.bad{color:var(--accent);font-weight:700}
.drow{border:1px solid var(--line);border-radius:16px;padding:12px 14px;display:flex;flex-direction:column;gap:8px;background:#fff}
.drow.off{opacity:.75}.drow-h{display:flex;gap:10px;align-items:flex-start;justify-content:space-between}
.drow-h label{flex-direction:row;align-items:center;gap:10px;font-weight:800;font-size:16px}
.drole{font-size:12px;font-weight:800;color:var(--accent);background:var(--tint);border-radius:99px;padding:3px 10px;white-space:nowrap}
.dres{background:#FFF7F7;border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:4px}
.dres .big2{font-size:20px;font-weight:900;color:var(--ink)}.dres .why{font-size:13px;color:var(--muted)}
.dwarn{color:var(--accent);font-size:13px;font-weight:700}.dmsg{color:var(--accent);font-weight:800}
.dset{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:8px}.dset label{font-size:12px}
.dnotes{margin:0;padding-left:18px;display:flex;flex-direction:column;gap:4px;font-size:14px}.dred li{color:var(--accent)}
#slip{border:2px dashed var(--line);border-radius:16px;padding:16px;background:#fff;display:flex;flex-direction:column;gap:8px}
#slip ol{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px}#slip .sh{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:14px}
@media print{body *{visibility:hidden!important}#slip,#slip *{visibility:visible!important}#slip{position:absolute;left:0;top:0;width:100%;border:0;font-size:15px}.noprint{display:none!important}}
</style>"""

DOSE_JS = r"""<script>
(function(){
var D=JSON.parse(document.getElementById('dosedata').textContent),M=D.meds,C=D.conds,W=D.who;
function $(i){return document.getElementById(i);}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e;}
function num(v){var n=parseFloat(String(v).replace(',','.'));return isNaN(n)?0:n;}
function child(){var y=num($('ay').value),mo=num($('am').value);return {m:Math.round(y*12+mo),w:num($('wt').value),sex:$('sx').value,name:$('cn').value.trim(),y:y,mo:mo};}
function median(sex,m){var a=W.m,v=W[sex];if(m>a[a.length-1])return 0;for(var i=1;i<a.length;i++){if(m<=a[i]){var f=(m-a[i-1])/(a[i]-a[i-1]);return v[i-1]+f*(v[i]-v[i-1]);}}return v[0];}
function ageTxt(m){var y=Math.floor(m/12),r=m%12;return (y?y+(y>1?' years':' year'):'')+(y&&r?' ':'')+(r||!y?r+(r===1?' month':' months'):'');}
function ageOld(m){return m>=12?Math.floor(m/12)+'-year-old':m+'-month-old';}
function wcheck(){var c=child(),n=$('wnote');n.className='wcheck';n.textContent='';if(!(c.w>0))return;
 if(c.w<1||c.w>150){n.className='wcheck bad';n.textContent='Please check the weight.';return;}
 var md=median(c.sex,c.m);if(!md){n.textContent='';return;}
 var who=(c.sex==='girl'?'girl':'boy');
 if(c.w<0.6*md||c.w>1.6*md){n.className='wcheck bad';n.textContent='This weight is unusual for a '+ageOld(c.m)+' '+who+' (usual about '+md.toFixed(1)+' kg). Please check the weight.';}
 else n.textContent='Usual weight for a '+ageOld(c.m)+' '+who+': about '+md.toFixed(1)+' kg.';}
function dayCap(cfg,w){var c=0;if(cfg.maxday_mgkg)c=w*cfg.maxday_mgkg;if(cfg.maxday)c=c?Math.min(c,cfg.maxday):cfg.maxday;return c;}
function r1(x){return Math.round(x*100)/100;}
function calc(cfg,c,fi){
 var r={warn:[]},per,every,doses,lim=Infinity;
 if(cfg.minm&&c.m<cfg.minm){r.msg='Not recommended under '+ageTxt(cfg.minm)+'.';return r;}
 if(cfg.kind==='age'){var b=null;(cfg.bands||[]).forEach(function(x){if(c.m>=x[0]&&c.m<x[1])b=x;});
  if(!b){r.msg='No standard dose at this age.';return r;}per=b[2];every=b[3];doses=Math.round(24/every);lim=per;}
 else{
  if(!(c.w>0)){r.msg='Enter the weight to work out the dose.';return r;}
  if(cfg.mink&&c.w<cfg.mink){r.msg='Not recommended under '+cfg.mink+' kg.';return r;}
  if(!(cfg.mgkg>0)){r.msg='Enter the dose in mg/kg.';return r;}
  if(cfg.kind==='day'){doses=Math.max(1,Math.round(cfg.doses||1));every=24/doses;var day=c.w*cfg.mgkg;
   if(cfg.maxday&&day>cfg.maxday){day=cfg.maxday;r.warn.push('Kept within the maximum of '+cfg.maxday+' mg a day.');}per=day/doses;}
  else{every=Math.max(1,cfg.every||24);doses=Math.max(1,Math.round(24/every));per=c.w*cfg.mgkg;}
  if(cfg.maxdose&&per>cfg.maxdose){per=cfg.maxdose;r.warn.push('Kept within the maximum single dose of '+cfg.maxdose+' mg.');}
  var dc=dayCap(cfg,c.w);if(dc&&per*doses>dc+1e-9){per=dc/doses;r.warn.push('Kept within '+r1(dc)+' mg a day.');}
  lim=Math.min(cfg.maxdose||Infinity,dc?dc/doses:Infinity);if(lim===Infinity)lim=per*1.1;}
 var f=cfg.forms[fi]||cfg.forms[0],liquid=f[2]>0,step=f[3]==='drops'?0.1:f[3]==='cap'?1:0.5,unitMg=liquid?f[1]/f[2]:f[1];
 var raw=per/unitMg,u=Math.round(raw/step)*step;if(u*unitMg>lim+1e-9)u=Math.floor(raw/step+1e-9)*step;u=Math.round(u*10)/10;
 if(u<=0){r.msg=liquid?'Too small to measure with this form. Choose drops or a weaker syrup.':'Too small for a whole or half tablet. Choose a syrup.';return r;}
 var given=u*unitMg;if(given<0.8*per)r.warn.push('This form gives less than the target dose. Consider another strength.');
 r.ok=true;r.target=per;r.given=given;r.units=u;r.liquid=liquid;r.type=f[3];r.form=f[0];r.doses=doses;r.every=every;r.day=given*doses;r.mgkg=c.w>0?given/c.w:0;
 if(cfg.lo&&c.w>0&&(r.mgkg<cfg.lo-0.05||r.mgkg>cfg.hi+0.05))r.warn.push('This is '+r.mgkg.toFixed(1)+' mg/kg, outside '+cfg.lo+'–'+cfg.hi+' mg/kg. Try another strength.');
 if(cfg.warnm&&c.m<cfg.warnm[0])r.warn.push(cfg.warnm[1]);
 if(c.w>=40||c.m>=144)r.warn.push('Older child: compare with adult dosing.');
 return r;}
function frac(u){var w=Math.floor(u+1e-9),h=u-w>=0.49?'½':'';return (w?String(w):'')+h||'0';}
function amount(r,lang){if(r.liquid)return (Math.round(r.units*10)/10)+' mL';var t=frac(r.units);
 if(lang==='hi')return t+(r.type==='cap'?' कैप्सूल':' गोली');return t+(r.type==='cap'?' capsule':' tablet')+(r.units>1?'s':'');}
function freq(r,cfg,lang){var n=r.doses,e=Math.round(r.every);
 if(cfg.prn)return lang==='hi'?'ज़रूरत हो तो हर '+e+' घंटे में, 24 घंटे में '+n+' बार से ज़्यादा नहीं':'every '+e+' hours if needed, not more than '+n+' times in 24 hours';
 var en={1:'once a day',2:'twice a day (every 12 hours)',3:'3 times a day (every 8 hours)',4:'4 times a day (every 6 hours)'},hi={1:'दिन में एक बार',2:'दिन में दो बार (हर 12 घंटे)',3:'दिन में तीन बार (हर 8 घंटे)',4:'दिन में चार बार (हर 6 घंटे)'};
 return (lang==='hi'?hi:en)[n]||(lang==='hi'?'हर '+e+' घंटे में':'every '+e+' hours');}
function dur(cfg,lang){if(lang==='hi'&&cfg.dur_hi)return ' '+cfg.dur_hi;if(lang!=='hi'&&cfg.dur_en)return ' '+cfg.dur_en;
 var d=(cfg.days_u2&&child().m<24)?cfg.days_u2:cfg.days;if(d)return lang==='hi'?' '+d+' दिन तक':' for '+d+' days';return '';}
function line(row,lang){var cfg=row.cfg;if(cfg.text)return lang==='hi'?cfg.hi:cfg.en;var nm=cfg.custom?(row.cname||'Medicine'):cfg.name;
 if(row.own)return nm+': '+row.own;var r=row.r;if(!r||!r.ok)return '';
 return lang==='hi'?nm+' ('+r.form+'): '+amount(r,'hi')+' '+freq(r,cfg,'hi')+dur(cfg,'hi')+' दें।':nm+' ('+r.form+'): give '+amount(r,'en')+' '+freq(r,cfg,'en')+dur(cfg,'en')+'.';}
var rows=[],cond=null,CN={},MN={};
function bare(t){return String(t||'').toLowerCase().replace(/\s*\(.*\)\s*$/,'').trim();}
Object.keys(C).forEach(function(k){CN[C[k].name.toLowerCase()]=k;CN[bare(C[k].name)]=k;(C[k].syn||[]).forEach(function(w){CN[w.toLowerCase()]=k;});});
Object.keys(M).forEach(function(k){if(M[k].custom)return;MN[M[k].name.toLowerCase()]=k;MN[bare(M[k].name)]=k;MN[k]=k;});
function cfgOf(it){if(it.text)return it;var b=JSON.parse(JSON.stringify(M[it.med]));if(it.set)for(var k in it.set)b[k]=it.set[k];if(it.dur_en){b.dur_en=it.dur_en;b.dur_hi=it.dur_hi;}return b;}
function makeRow(it,box){
 var cfg=cfgOf(it),row={cfg:cfg,fi:it.form||0,on:!it.off,pick:it.form!=null},d=el('div','drow'+(it.off?' off':''));row.el=d;
 var h=el('div','drow-h'),lb=el('label'),cb=el('input');cb.type='checkbox';cb.checked=row.on;cb.title='Put on the dose slip';
 cb.onchange=function(){row.on=cb.checked;d.classList.toggle('off',!cb.checked);slip();};lb.appendChild(cb);row.title=el('span',null,cfg.custom?(it.cname||cfg.name):cfg.name);lb.appendChild(row.title);h.appendChild(lb);
 if(it.role)h.appendChild(el('span','drole',it.role));d.appendChild(h);
 if(cfg.text){d.appendChild(el('div','dres',cfg.en));box.appendChild(d);rows.push(row);return row;}
 var fs=el('select');fs.setAttribute('aria-label','Form');cfg.forms.forEach(function(f,i){var o=el('option',null,f[0]);o.value=i;fs.appendChild(o);});fs.value=row.fi;
 fs.onchange=function(){row.fi=+fs.value;row.pick=true;upd(row);};row.fs=fs;d.appendChild(fs);
 row.out=el('div','dres');d.appendChild(row.out);
 var dt=el('details'),sm=el('summary','link',cfg.custom?'Strength and dose':'Change dose settings');dt.appendChild(sm);if(cfg.custom)dt.open=true;
 var g2=el('div','dset');function fld(lab,key,step){var l=el('label',null,lab),i=el('input');i.type='number';i.step=step||'any';i.min='0';i.value=cfg[key]==null?'':cfg[key];
  i.oninput=function(){cfg[key]=num(i.value);upd(row);};l.appendChild(i);g2.appendChild(l);}
 if(cfg.custom){row.cname=it.cname||'';var nl=el('label',null,'Medicine name'),ni=el('input');ni.value=row.cname;ni.oninput=function(){row.cname=ni.value.trim();row.title.textContent=row.cname||cfg.name;upd(row);};nl.appendChild(ni);g2.appendChild(nl);
  var ol=el('label','wide',"Or write the dose yourself"),oi=el('input');oi.placeholder='For example: 5 mL twice a day for 5 days';oi.maxLength=200;
  oi.oninput=function(){row.own=oi.value.trim();upd(row);};ol.appendChild(oi);d.insertBefore(ol,row.out);
  var sl=el('label',null,'Strength (mg)'),si=el('input');si.type='number';si.value=cfg.forms[0][1];si.oninput=function(){cfg.forms[0][1]=num(si.value)||1;cfg.forms[0][0]=fname();upd(row);};sl.appendChild(si);g2.appendChild(sl);
  var vl=el('label',null,'In mL (0 for a tablet)'),vi=el('input');vi.type='number';vi.value=cfg.forms[0][2];vi.oninput=function(){cfg.forms[0][2]=num(vi.value);cfg.forms[0][3]=num(vi.value)>0?'liquid':'tab';cfg.forms[0][0]=fname();upd(row);};vl.appendChild(vi);g2.appendChild(vl);
  function fname(){return cfg.forms[0][2]>0?cfg.forms[0][1]+' mg/'+cfg.forms[0][2]+' mL':'Tablet '+cfg.forms[0][1]+' mg';}cfg.forms[0][0]=fname();
  var ml=el('label',null,'Dose is'),ms=el('select');[['dose','mg/kg per dose'],['day','mg/kg per day']].forEach(function(p){var o=el('option',null,p[1]);o.value=p[0];ms.appendChild(o);});
  ms.onchange=function(){cfg.kind=ms.value;if(cfg.kind==='day'&&!cfg.doses)cfg.doses=3;upd(row);};ml.appendChild(ms);g2.appendChild(ml);}
 if(cfg.kind!=='age'){fld(cfg.kind==='day'?'mg/kg per day':'mg/kg per dose','mgkg');
  if(cfg.kind==='day'||cfg.custom)fld('Doses a day','doses','1');if(cfg.kind==='dose'||cfg.custom)fld('Every (hours)','every','1');
  fld('Max per dose (mg)','maxdose');fld('Max per day (mg)','maxday');}
 if(!cfg.dur_en)fld('Days','days','1');
 dt.appendChild(g2);d.appendChild(dt);box.appendChild(d);rows.push(row);upd(row);return row;}
function autoForm(row,c){if(row.pick||row.cfg.custom)return;var best=-1,bs=-1e9;
 row.cfg.forms.forEach(function(f,i){var r=calc(row.cfg,c,i);if(!r.ok)return;var s=0,v=r.units;
  if(r.liquid){s=(v>=2&&v<=10)?50:(v<2?20-(2-v)*5:20-(v-10));if(r.type==='drops')s=v<=2?45:5;if(c.m>=96)s-=25;}
  else{s=(v>=0.5&&v<=2)?(c.m>=72?60:10):0;}
  s-=Math.abs(r.given-r.target)/Math.max(r.target,1)*40;if(s>bs){bs=s;best=i;}});
 if(best>=0)row.fi=best;if(row.fs)row.fs.value=row.fi;}
function upd(row){if(row.cfg.text)return;var c=child();autoForm(row,c);var r=calc(row.cfg,c,row.fi);row.r=r;var o=row.out;o.textContent='';
 if(row.own){o.appendChild(el('div','big2',row.own));o.appendChild(el('div','why','Written by you. The slip uses these words.'));if(row.cfg.note)o.appendChild(el('div','why',row.cfg.note));slip();return;}
 if(!r.ok){o.appendChild(el('div','dmsg',row.cfg.custom&&!(row.cfg.mgkg>0)?'Enter the strength and mg/kg below, or write the dose yourself.':r.msg));}
 else{var big=el('div','big2',amount(r,'en')+' = '+r1(r.given)+' mg');o.appendChild(big);
  o.appendChild(el('div',null,freq(r,row.cfg,'en')+dur(row.cfg,'en')+'. Up to '+r1(r.day)+' mg a day.'));
  o.appendChild(el('div','why',(r.mgkg?(row.cfg.kind==='day'?r1(r.mgkg*r.doses)+' mg/kg/day ('+r1(r.mgkg)+' mg/kg per dose). ':r1(r.mgkg)+' mg/kg per dose. '):'')+(row.cfg.custom?'Your own dose.':'Standard: '+row.cfg.range+'.')));
  r.warn.forEach(function(w){o.appendChild(el('div','dwarn',w));});}
 if(row.cfg.note)o.appendChild(el('div','why',row.cfg.note));
 slip();}
function showCond(){var q=$('condq').value.trim(),k=CN[q.toLowerCase()]||CN[bare(q)],box=$('crows');box.textContent='';rows=rows.filter(function(r){return r.manual;});
 cond=k?C[k]:(q?{name:q,own:true,items:[],notes:[],red:[]}:null);
 $('cinfo').hidden=!cond||cond.own;$('cown').hidden=!(cond&&cond.own);if(!cond||cond.own){slip();return;}
 cond.items.forEach(function(it){makeRow(it,box);});
 var n=$('cnotes'),rd=$('cred');n.textContent='';rd.textContent='';cond.notes.forEach(function(t){n.appendChild(el('li',null,t));});cond.red.forEach(function(t){rd.appendChild(el('li',null,t));});slip();}
function addManual(){var q=$('medq').value.trim();if(!q)return;var k=MN[q.toLowerCase()]||MN[bare(q)];
 var row=k?makeRow({med:k},$('mrows')):makeRow({med:'custom',cname:q},$('mrows'));row.manual=true;$('medq').value='';slip();}
function slip(){var lang=document.querySelector('input[name=sl]:checked').value,c=child(),ol=$('slist');ol.textContent='';
 rows.forEach(function(r){if(!r.on)return;var t=line(r,lang);if(t)ol.appendChild(el('li',null,t));});
 $('sempty').hidden=ol.children.length>0;
 var who=(c.name?c.name+' · ':'')+(c.m?ageTxt(c.m):'')+(c.w?' · '+c.w+' kg':'');
 $('swho').textContent=lang==='hi'?(c.name?c.name+' · ':'')+(c.m?Math.floor(c.m/12)+' साल '+(c.m%12)+' महीने':'')+(c.w?' · '+c.w+' kg':''):who;
 $('sfor').textContent=cond?(lang==='hi'?'बीमारी: ':'For: ')+cond.name:'';$('sfor').hidden=!cond;
 var pw=$('spar');pw.textContent=cond&&cond.parent?(lang==='hi'?cond.parent[1]:cond.parent[0]):'';
 $('stitle').textContent=lang==='hi'?'दवा की पर्ची':'Medicine dose slip';
 $('skeep').textContent=lang==='hi'?'हर बार दवा के साथ दिया गया नापने वाला कप या सिरिंज इस्तेमाल करें। दवाइयाँ बच्चों की पहुँच से दूर रखें।':'Measure with the cup or syringe that comes with the medicine. Keep medicines out of children\'s reach.';}
function all(){wcheck();rows.forEach(upd);slip();}
['ay','am','wt','sx','cn'].forEach(function(i){$(i).addEventListener('input',all);$(i).addEventListener('change',all);});
$('condq').addEventListener('change',showCond);
$('condq').addEventListener('input',function(){var q=$('condq').value.trim().toLowerCase();if(!q||CN[q])showCond();});
$('condq').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();showCond();}});
$('madd').onclick=addManual;$('medq').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();addManual();}});
document.querySelectorAll('input[name=sl]').forEach(function(r){r.onchange=slip;});
$('sprint').onclick=function(){window.print();};
all();
})();
</script>"""


@app.get("/dose")
@A.authed
def dose_page():
    if not allowed():
        return A.go("/", "That page is for the clinic's doctors.", True)
    data = json.dumps({"meds": MEDS, "conds": CONDS, "who": WHO}, ensure_ascii=False).replace("</", "<\\/")
    conds = "".join(f'<option value="{esc(v["name"])}"></option>' for v in CONDS.values())
    meds = "".join(f'<option value="{esc(v["name"])}"></option>' for v in MEDS.values() if not v.get("custom"))
    body = (
        DOSE_CSS + '<h2>Child dose calculator</h2>'
        '<div class="card form noprint"><h3>The child</h3><div class="dose-in">'
        '<label class="wide">Name (only for the slip)<input id="cn" maxlength="60" autocomplete="off"></label>'
        '<label>Age: years<input id="ay" type="number" min="0" max="18" step="1" inputmode="numeric" value="2"></label>'
        '<label>and months<input id="am" type="number" min="0" max="11" step="1" inputmode="numeric" value="0"></label>'
        '<label>Sex<select id="sx"><option value="boy">Boy</option><option value="girl">Girl</option></select></label>'
        '<label>Weight (kg)<input id="wt" type="number" min="0" step="0.1" inputmode="decimal" placeholder="12.5"></label>'
        '</div><div id="wnote" class="wcheck"></div>'
        '<div class="muted sm">Weigh the child: doses are worked out from the weight. Nothing you type here is saved.</div></div>'
        '<div class="card form noprint"><h3>Medicines for an illness</h3>'
        '<label>Illness<input id="condq" list="condlist" autocomplete="off" maxlength="80" placeholder="Type any illness, or choose one"></label>'
        f'<datalist id="condlist">{conds}</datalist>'
        '<div class="muted sm" id="cown" hidden>Your own illness. Add its medicines in the next box: type any medicine name.</div>'
        '<div id="crows" style="display:flex;flex-direction:column;gap:10px"></div>'
        '<div id="cinfo" hidden><div class="lbl">Doctor\'s notes</div><ul class="dnotes" id="cnotes"></ul>'
        '<div class="lbl" style="margin-top:8px">Warning signs</div><ul class="dnotes dred" id="cred"></ul></div></div>'
        '<div class="card form noprint"><h3>Add a medicine</h3>'
        f'<div class="row"><input id="medq" list="medlist" autocomplete="off" maxlength="80" placeholder="Type any medicine name, or choose one" style="flex:1;min-width:0">'
        f'<button class="btn sm" type="button" id="madd">Add</button></div><datalist id="medlist">{meds}</datalist>'
        '<div class="muted sm">Not in the list? Type its name and tap Add, then enter the strength and dose, or write the dose yourself.</div>'
        '<div id="mrows" style="display:flex;flex-direction:column;gap:10px"></div></div>'
        '<div class="card"><div class="between noprint"><h3>Dose slip for the parents</h3>'
        '<div class="row" style="gap:6px"><label style="flex-direction:row;gap:6px;align-items:center;font-weight:600"><input type="radio" name="sl" value="en" checked style="width:auto">English</label>'
        '<label style="flex-direction:row;gap:6px;align-items:center;font-weight:600"><input type="radio" name="sl" value="hi" style="width:auto">हिन्दी</label></div></div>'
        f'<div id="slip"><div class="sh"><b id="stitle">Medicine dose slip</b><span>{esc(A.now().strftime("%d %b %Y"))}</span></div>'
        f'<div class="sh"><span id="swho"></span><span>{esc(g.user.get("name") or "")} · AK Healthcare</span></div>'
        '<p id="sfor" style="font-weight:700;margin:0" hidden></p><ol id="slist"></ol><p class="muted sm" id="sempty">Tick the medicines to put on the slip.</p>'
        '<p id="spar" style="font-weight:700"></p><p class="muted sm" id="skeep"></p></div>'
        '<div class="row noprint"><button class="btn" type="button" id="sprint">Print the slip</button></div></div>'
        '<p class="muted sm noprint">Doses are standard starting points from common references (IAP Drug Formulary, WHO, NTEP for TB, BNF for Children, '
        'product labels). Check the dose, allergies, kidney and liver function and local guidelines before prescribing. You can change every number.</p>'
        f'<script type="application/json" id="dosedata">{data}</script>'
    )
    return A.page(body, "/", True, DOSE_JS)
