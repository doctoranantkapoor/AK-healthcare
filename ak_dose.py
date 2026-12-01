"""Child medicine dose calculator, for the two owner accounts only (/dose).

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
    "dental_infection": {"syn": ["dental infection", 'dental abscess', 'tooth abscess', 'abscess', 'tooth infection'], "name": "Dental infection or abscess", "items": [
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
    "allergy": {"syn": ["allergy", "allergic", 'itching', 'hives', 'urticaria', 'allergic rhinitis'], "name": "Allergy, itching or hives", "items": [{"med": "cetirizine", "role": "First choice"}],
                "notes": ["Not for the common cold."],
                "red": ["Swelling of the lips or tongue, wheeze or trouble breathing: anaphylaxis, give adrenaline and call 112."],
                "parent": ("Call 112 at once if the lips or tongue swell or the child has trouble breathing.",
                           "अगर होंठ या जीभ सूजे या साँस लेने में दिक्कत हो, तो तुरंत 112 पर कॉल करें।")},
    "cold": {"syn": ['cough', 'cold', 'common cold', 'khansi', 'खाँसी'], "name": "Cough and cold", "items": [{"med": "paracetamol", "role": "Only if fever or discomfort"}],
             "notes": ["No antibiotics. Saline nose drops, warm fluids, honey only over 1 year.", "Avoid cough and cold syrups under 4 years."],
             "red": ["Fast breathing, chest indrawing, wheeze or fever over 3 days: re-examine."],
             "parent": ("Colds get better on their own in about a week. Give plenty of fluids. Come back if breathing is fast or hard, or fever lasts more than 3 days.",
                        "सर्दी-ज़ुकाम लगभग एक हफ़्ते में अपने आप ठीक हो जाता है। खूब पानी और तरल दें। अगर साँस तेज़ या भारी हो, या बुखार 3 दिन से ज़्यादा रहे, तो फिर से दिखाएँ।")},
    "diarrhoea": {"syn": ["diarrhoea", 'diarrhea', 'loose motions', 'loose motion', 'vomiting', 'gastroenteritis', 'dast', 'दस्त'], "name": "Loose motions and vomiting", "items": [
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

# ------------------------------------------------------------------ more medicines (owner's request: many illnesses by area)
MEDS.update({
    "cefixime": {"name": "Cefixime", "kind": "day", "mgkg": 8, "doses": 2, "maxdose": 200, "maxday": 400, "days": 7,
                 "range": "8 mg/kg/day in 1–2 doses, max 400 mg a day",
                 "forms": [["Syrup 50 mg/5 mL", 50, 5, "liquid"], ["Syrup 100 mg/5 mL", 100, 5, "liquid"], ["Tablet 200 mg", 200, 0, "tab"]]},
    "acyclovir": {"name": "Acyclovir", "kind": "dose", "mgkg": 20, "every": 6, "maxdose": 800, "maxday": 3200, "days": 5, "minm": 24,
                  "range": "20 mg/kg per dose, 4 times a day for 5 days, max 800 mg per dose",
                  "forms": [["Suspension 400 mg/5 mL", 400, 5, "liquid"], ["Tablet 400 mg", 400, 0, "tab"], ["Tablet 800 mg", 800, 0, "tab"]]},
    "prednisolone": {"name": "Prednisolone", "kind": "dose", "mgkg": 1, "every": 24, "maxdose": 40, "maxday": 40, "days": 3,
                     "range": "1–2 mg/kg once a day (max 40 mg), 3 days for an asthma attack", "note": "Give with food in the morning.",
                     "forms": [["Syrup 5 mg/5 mL", 5, 5, "liquid"], ["Syrup 15 mg/5 mL", 15, 5, "liquid"], ["Tablet 5 mg", 5, 0, "tab"], ["Tablet 10 mg", 10, 0, "tab"], ["Tablet 20 mg", 20, 0, "tab"]]},
    "dexamethasone": {"name": "Dexamethasone", "kind": "dose", "mgkg": 0.15, "every": 24, "maxdose": 10, "maxday": 10,
                      "once_en": "once (a single dose)", "once_hi": "एक बार (एक ही खुराक)", "range": "0.15–0.6 mg/kg once for croup",
                      "forms": [["Injection 4 mg/mL, given by mouth", 4, 1, "drops"], ["Tablet 0.5 mg", 0.5, 0, "tab"]]},
    "albendazole": {"name": "Albendazole", "kind": "age", "minm": 12, "bands": [[12, 24, 200, 24], [24, 2400, 400, 24]],
                    "once_en": "once (a single dose)", "once_hi": "एक बार (एक ही खुराक)", "range": "1–2 years 200 mg, 2 years and over 400 mg, once",
                    "forms": [["Suspension 200 mg/5 mL", 200, 5, "liquid"], ["Chewable tablet 400 mg", 400, 0, "tab"]]},
})


def txt(name, en, hi, role=""):
    return {"text": True, "name": name, "en": en, "hi": hi, "role": role}


EMERGENCY_PARENT = ("This needs hospital care now. Call 112 or go to the nearest hospital.",
                    "इसके लिए अभी अस्पताल में इलाज ज़रूरी है। 112 पर कॉल करें या नज़दीकी अस्पताल जाएँ।")
HEADACHE_PARENT = ("Rest in a quiet, dark room and drink water. Come back if headaches get worse, wake the child from sleep, or come with vomiting, weakness or blurred vision.",
                   "शांत, अँधेरे कमरे में आराम करें और पानी पिएँ। अगर सिरदर्द बढ़े, नींद से जगा दे, या उल्टी, कमज़ोरी या धुंधला दिखने के साथ हो, तो फिर से दिखाएँ।")

CONDS.update({
    # fever
    "typhoid": {"syn": ["enteric fever", "typhoid"], "name": "Typhoid fever", "items": [
        {"med": "azithromycin", "role": "First choice: 7 days",
         "set": {"mgkg": 20, "maxdose": 1000, "maxday": 1000, "days": 7, "range": "Typhoid: 20 mg/kg once a day for 7 days, max 1,000 mg"}},
        {"med": "cefixime", "role": "Alternative: 14 days", "off": True,
         "set": {"mgkg": 20, "doses": 2, "maxdose": 400, "maxday": 800, "days": 14, "range": "Typhoid: 20 mg/kg/day in 2 doses for 14 days"}},
        {"med": "paracetamol", "role": "For fever"}],
        "notes": ["Confirm with a blood culture when possible; Widal alone is not reliable.", "Follow the IAP typhoid guideline and local resistance."],
        "red": ["Severe stomach pain, bleeding, drowsiness, or not eating or drinking: hospital."],
        "parent": ("Finish all the antibiotic. Give plenty of fluids. Come back if the fever is not better in 5 days, or if there is stomach pain, vomiting or drowsiness.",
                   "एंटीबायोटिक का पूरा कोर्स करें। खूब तरल दें। अगर 5 दिन में बुखार कम न हो, या पेट दर्द, उल्टी या सुस्ती हो, तो फिर से दिखाएँ।")},
    "dengue": {"syn": ["dengue fever"], "name": "Dengue", "items": [
        {"med": "paracetamol", "role": "Only paracetamol for fever"},
        txt("Fluids", "Plenty of fluids: ORS, coconut water, juices and soups.", "खूब तरल: ORS, नारियल पानी, जूस और सूप।", "Most important")],
        "notes": ["Never give ibuprofen, aspirin or other NSAIDs (bleeding risk).", "Check platelets and haematocrit daily in the critical phase (day 3 to 7)."],
        "red": ["Warning signs: stomach pain, repeated vomiting, bleeding, lethargy or restlessness, big liver, low urine: admit."],
        "parent": ("Give only paracetamol for fever, never ibuprofen or aspirin. Give plenty of fluids. Go to hospital at once if there is stomach pain, repeated vomiting, bleeding, or the child is very sleepy or restless.",
                   "बुखार के लिए केवल पैरासिटामोल दें, आइबुप्रोफ़ेन या एस्पिरिन कभी नहीं। खूब तरल दें। अगर पेट दर्द, बार-बार उल्टी, खून आना हो, या बच्चा बहुत सुस्त या बेचैन हो, तो तुरंत अस्पताल जाएँ।")},
    "malaria": {"syn": ["malaria"], "name": "Malaria", "items": [{"med": "paracetamol", "role": "For fever"}],
                "notes": ["Confirm with a rapid test or blood smear before treating.",
                          "Treat as per the national drug policy (NVBDCP) chart by age: P. vivax with chloroquine and primaquine (check G6PD); P. falciparum with ACT.",
                          "Antimalarial doses come from the NVBDCP age chart, so they are not worked out here."],
                "red": ["Drowsiness, fits, unable to drink, jaundice, very pale, breathing difficulty: severe malaria, admit."],
                "parent": ("Give the malaria medicines exactly as the doctor wrote. Go to hospital at once if the child is very sleepy, has fits, cannot drink, or turns yellow.",
                           "मलेरिया की दवाइयाँ ठीक वैसे ही दें जैसे डॉक्टर ने लिखा है। अगर बच्चा बहुत सुस्त हो, झटके आएँ, पी न सके, या पीला पड़ जाए, तो तुरंत अस्पताल जाएँ।")},
    "chickenpox": {"syn": ["varicella", "chicken pox"], "name": "Chickenpox", "items": [
        {"med": "paracetamol", "role": "For fever"},
        {"med": "cetirizine", "role": "For itching (over 6 months)"},
        txt("Calamine lotion", "Calamine lotion on the itchy spots, as needed.", "खुजली वाले दानों पर ज़रूरत के अनुसार कैलामाइन लोशन लगाएँ।", "For itching"),
        {"med": "acyclovir", "role": "Only if high risk (over 12 years, skin or lung disease)", "off": True}],
        "notes": ["Avoid ibuprofen (linked with serious skin infections) and aspirin.", "Acyclovir works best if started within 24 hours of the rash."],
        "red": ["Spots that become red, hot and painful, breathing difficulty, drowsiness or a weak immune system: review urgently."],
        "parent": ("Keep nails short and the skin clean. Do not give ibuprofen or aspirin. Come back if spots become red, swollen and painful, or the child has trouble breathing or is very sleepy.",
                   "नाखून छोटे और त्वचा साफ़ रखें। आइबुप्रोफ़ेन या एस्पिरिन न दें। अगर दाने लाल, सूजे और दर्द वाले हों, या साँस लेने में दिक्कत हो या बच्चा बहुत सुस्त हो, तो फिर से दिखाएँ।")},
    "uti": {"syn": ["urine infection", "urinary tract infection", "uti"], "name": "Urine infection (UTI)", "items": [
        {"med": "cefixime", "role": "First choice: 7–10 days", "set": {"days": 10}},
        {"med": "paracetamol", "role": "For fever"}],
        "notes": ["Send a urine culture before the first dose.", "Under 3 months, vomiting or very unwell: admit for IV antibiotics."],
        "red": ["Under 3 months, cannot keep fluids down, or no better in 48 hours: hospital."],
        "parent": ("Finish all the antibiotic and give plenty of water. Come back if the fever is not better in 2 days, or there is vomiting or back pain.",
                   "एंटीबायोटिक का पूरा कोर्स करें और खूब पानी दें। अगर 2 दिन में बुखार कम न हो, या उल्टी या कमर दर्द हो, तो फिर से दिखाएँ।")},
    # headache
    "tension_headache": {"syn": ["headache", "sir dard", "सिरदर्द", "tension headache"], "name": "Tension headache", "items": [
        {"med": "paracetamol", "role": "First choice"}, {"med": "ibuprofen", "role": "Alternative"}],
        "notes": ["Ask about sleep, screen time, water, school stress and eyesight.", "Pain medicine on no more than 2–3 days a week, to avoid overuse headache."],
        "red": ["Danger signs: see 'Headache with danger signs'."], "parent": HEADACHE_PARENT},
    "migraine": {"syn": ["migraine"], "name": "Migraine", "items": [
        {"med": "ibuprofen", "role": "First choice, at the start of the headache"}, {"med": "paracetamol", "role": "Alternative"},
        {"med": "ondansetron", "role": "If vomiting", "off": True}],
        "notes": ["Treat early in the attack. A headache diary helps find triggers.", "Frequent attacks: consider preventive treatment with a specialist."],
        "red": ["First or worst headache, weakness, confusion or changes in vision: refer."], "parent": HEADACHE_PARENT},
    "sinusitis": {"syn": ["sinus", "sinusitis"], "name": "Sinusitis", "items": [
        {"med": "amox_high", "role": "Only if 10 days or more, severe, or getting worse: 10 days", "set": {"days": 10}},
        {"med": "paracetamol", "role": "For pain"},
        txt("Saline", "Saline nose drops or spray, 2–3 times a day.", "सलाइन नाक की बूँदें या स्प्रे, दिन में 2–3 बार।")],
        "notes": ["Most sinus symptoms are from a cold and get better without antibiotics."],
        "red": ["Swelling or redness around the eye, severe headache, or drowsiness: refer urgently."],
        "parent": ("Finish all the antibiotic if given. Come back if there is swelling around the eye, a bad headache, or no improvement in 3 days.",
                   "अगर एंटीबायोटिक दी गई है तो उसका पूरा कोर्स करें। अगर आँख के आसपास सूजन, तेज़ सिरदर्द हो, या 3 दिन में आराम न हो, तो फिर से दिखाएँ।")},
    "headache_danger": {"emergency": True, "name": "Headache with danger signs", "items": [],
                        "notes": ["Sudden severe headache, headache with fever and stiff neck, morning vomiting, headache that wakes the child, weakness, fits, or changes in vision.",
                                  "Refer urgently for examination and brain imaging; think of meningitis, bleeding or raised pressure."],
                        "red": ["Do not give home treatment and wait: send to hospital now."], "parent": EMERGENCY_PARENT},
    # joints and bones
    "sprain": {"syn": ["sprain", "injury", "joint pain", "jodon ka dard", "जोड़ों का दर्द", "moch", "मोच"], "name": "Sprain or minor injury", "items": [
        {"med": "ibuprofen", "role": "First choice for pain and swelling"}, {"med": "paracetamol", "role": "Alternative"},
        txt("Rest and ice", "Rest, ice (wrapped in cloth) for 15 minutes 3–4 times a day, and keep the limb raised for 2 days.",
            "आराम करें, कपड़े में लपेटी बर्फ़ दिन में 3–4 बार 15 मिनट लगाएँ, और 2 दिन तक हाथ या पैर ऊँचा रखें।")],
        "notes": ["X-ray if the child cannot bear weight, there is bone tenderness, or deformity."],
        "red": ["Deformity, numbness, cold or pale limb: emergency."],
        "parent": ("Rest, ice wrapped in a cloth for 15 minutes a few times a day, and keep the limb raised. Come back if the child cannot use the limb or the pain gets worse.",
                   "आराम करें, कपड़े में लपेटी बर्फ़ दिन में कुछ बार 15 मिनट लगाएँ, और हाथ या पैर ऊँचा रखें। अगर बच्चा उसे इस्तेमाल न कर पाए या दर्द बढ़े, तो फिर से दिखाएँ।")},
    "growing_pains": {"syn": ["growing pains", "leg pain"], "name": "Growing pains", "items": [{"med": "paracetamol", "role": "On painful nights only"}],
                      "notes": ["Both legs, evening or night, gone by morning, normal examination and normal walking.", "Gentle massage and stretching help."],
                      "red": ["Limp, swelling, fever, pain in one place, weight loss or night sweats: investigate (blood count, X-ray)."],
                      "parent": ("Growing pains come at night in both legs and are gone by morning. Come back if there is limping, swelling, fever, or pain in one place only.",
                                 "बढ़ने वाला दर्द रात में दोनों पैरों में होता है और सुबह तक ठीक हो जाता है। अगर लंगड़ाना, सूजन, बुखार हो, या दर्द एक ही जगह हो, तो फिर से दिखाएँ।")},
    "jia": {"syn": ["arthritis", "juvenile arthritis", "jia"], "name": "Juvenile arthritis (JIA)", "items": [{"med": "ibuprofen", "role": "For pain and swelling, with food"}],
            "notes": ["A swollen joint for 6 weeks or more in a child under 16: refer to a paediatric rheumatologist.", "Eye check (uveitis) is needed even without eye symptoms."],
            "red": ["Single hot joint with fever: think of septic arthritis."],
            "parent": ("Give the medicine with food. Keep the follow-up with the child specialist.", "दवा खाने के साथ दें। बच्चों के विशेषज्ञ के पास नियमित दिखाते रहें।")},
    "septic_arthritis": {"emergency": True, "syn": ["septic arthritis", "bone infection", "osteomyelitis"], "name": "Septic arthritis or bone infection", "items": [],
                         "notes": ["Hot, swollen, very painful joint or bone with fever and refusal to move it.", "Hospital now: blood tests, aspiration, IV antibiotics."],
                         "red": ["Do not wait: send to hospital today."], "parent": EMERGENCY_PARENT},
    # heart
    "rheumatic": {"syn": ["rheumatic fever", "rheumatic heart disease", "rhd"], "name": "Rheumatic fever (prevention injections)", "items": [
        txt("Benzathine penicillin G", "Benzathine penicillin G, deep injection in the muscle: 6 lakh units (under 30 kg) or 12 lakh units (30 kg and over), every 3 weeks.",
            "बेंज़ाथीन पेनिसिलिन G, मांसपेशी में गहरा इंजेक्शन: 6 लाख यूनिट (30 kg से कम) या 12 लाख यूनिट (30 kg या ज़्यादा), हर 3 हफ़्ते में।", "Every 3 weeks")],
        "notes": ["Secondary prevention for years (at least 5 years or till 18–21 years; longer if the heart is affected).",
                  "Give in a place ready to treat anaphylaxis; ask about penicillin allergy.", "Acute rheumatic fever and carditis: treat with a paediatric cardiologist."],
        "red": ["Breathlessness, swelling or chest pain: urgent cardiology review."],
        "parent": ("The injection must be given every 3 weeks for many years. Do not miss it.", "यह इंजेक्शन कई साल तक हर 3 हफ़्ते में लगवाना ज़रूरी है। कभी न छोड़ें।")},
    "endocarditis": {"syn": ["endocarditis", "endocarditis prophylaxis", "heart patient dental", "antibiotic before dental"],
                     "name": "Before dental treatment for a heart patient (endocarditis prevention)", "items": [
        {"med": "amoxicillin", "role": "One dose before the treatment",
         "set": {"kind": "dose", "mgkg": 50, "every": 24, "maxdose": 2000, "maxday": 2000, "days": 0,
                 "once_en": "once, 30–60 minutes before the dental treatment", "once_hi": "एक बार, दाँत के इलाज से 30–60 मिनट पहले",
                 "range": "50 mg/kg once (max 2 g), 30–60 minutes before"}},
        {"med": "azithromycin", "role": "If allergic to penicillin", "off": True,
         "set": {"mgkg": 15, "maxdose": 500, "maxday": 500, "days": 0, "once_en": "once, 30–60 minutes before the dental treatment",
                 "once_hi": "एक बार, दाँत के इलाज से 30–60 मिनट पहले", "range": "15 mg/kg once (max 500 mg), 30–60 minutes before"}}],
        "notes": ["Only for high-risk hearts: artificial valve, past endocarditis, certain congenital heart disease, heart transplant with valve disease.",
                  "Only for procedures on the gums, the tooth root area or breaks in the lining of the mouth."],
        "red": ["Fever for days after dental work in a heart patient: check for endocarditis."],
        "parent": ("Give this one dose 30 to 60 minutes before the dental treatment.", "यह एक खुराक दाँत के इलाज से 30 से 60 मिनट पहले दें।")},
    "mi": {"emergency": True, "syn": ["heart attack", "myocardial infarction", "mi", "chest pain", "dil ka daura", "दिल का दौरा"],
           "name": "Heart attack (myocardial infarction)", "items": [],
           "notes": ["Very rare in children (after Kawasaki disease or rare inherited conditions). Chest pain in children is usually from muscles, acidity or anxiety.",
                     "Suspected heart attack: call 112, oxygen if low, ECG and troponin in hospital.",
                     "Adults (not children): chew aspirin 300 mg at once if not allergic, while waiting for the ambulance.",
                     "Do not give aspirin to children unless a specialist advises it (Kawasaki disease is the exception)."],
           "red": ["Chest pain with sweating, breathlessness, fainting, or a very fast or irregular pulse: call 112 now."], "parent": EMERGENCY_PARENT},
    "heart_failure": {"emergency": True, "syn": ["heart failure", "chf"], "name": "Heart failure", "items": [],
                      "notes": ["Signs: fast breathing, sweating and tiring during feeds, poor weight gain, big liver, swelling.",
                                "Refer to a paediatric cardiologist; treatment (diuretics and others) is started in hospital."],
                      "red": ["Breathless at rest, blue lips or not feeding: hospital now."], "parent": EMERGENCY_PARENT},
    "kawasaki": {"emergency": True, "syn": ["kawasaki"], "name": "Kawasaki disease", "items": [],
                 "notes": ["Fever 5 days or more with red eyes, red cracked lips, rash, swollen hands and feet, or a neck gland.",
                           "Treat in hospital: IVIG and aspirin within the first 10 days protect the heart arteries."],
                 "red": ["Suspected Kawasaki disease: refer today."], "parent": EMERGENCY_PARENT},
    "svt": {"emergency": True, "syn": ["svt", "fast heartbeat", "palpitations", "tachycardia"], "name": "Very fast heartbeat (SVT)", "items": [],
            "notes": ["Sudden very fast heartbeat (often over 220 a minute in babies, over 180 in children), pale, sweaty, unwell.",
                      "Hospital now: ECG; vagal manoeuvres and adenosine under monitoring."],
            "red": ["Fainting, breathlessness or poor colour: call 112."], "parent": EMERGENCY_PARENT},
    # breathing and chest
    "asthma": {"syn": ["asthma", "asthma attack", "wheeze", "dama", "दमा"], "name": "Asthma attack (mild to moderate)", "items": [
        txt("Salbutamol inhaler", "Salbutamol inhaler 100 mcg with a spacer: 2–6 puffs (under 6 years) or 4–10 puffs (6 years and over), one puff at a time; repeat every 20 minutes in the first hour if needed.",
            "सालब्यूटामोल इनहेलर 100 mcg स्पेसर के साथ: 2–6 पफ़ (6 साल से छोटे) या 4–10 पफ़ (6 साल और बड़े), एक बार में एक पफ़; ज़रूरत हो तो पहले घंटे में हर 20 मिनट पर दोहराएँ।", "First choice"),
        {"med": "prednisolone", "role": "3 days"}],
        "notes": ["Check inhaler and spacer technique. Plan regular preventer treatment if attacks are frequent."],
        "red": ["Cannot speak in sentences, oxygen below 92%, blue lips, silent chest or tiring: hospital now."],
        "parent": ("Use the inhaler with the spacer as shown. Go to hospital at once if the child cannot speak in sentences, the lips look blue, or the inhaler does not help.",
                   "इनहेलर को स्पेसर के साथ वैसे ही इस्तेमाल करें जैसा बताया गया है। अगर बच्चा पूरे वाक्य न बोल पाए, होंठ नीले लगें, या इनहेलर से आराम न मिले, तो तुरंत अस्पताल जाएँ।")},
    "croup": {"syn": ["croup", "barking cough"], "name": "Croup (barking cough)", "items": [{"med": "dexamethasone", "role": "One dose"}],
              "notes": ["Keep the child calm on the parent's lap. No antibiotics, no cough syrups."],
              "red": ["Noisy breathing at rest, chest indrawing, drooling, blue lips or drowsiness: hospital now."],
              "parent": ("Keep the child calm. Go to hospital at once if there is noisy breathing at rest, the skin between the ribs pulls in, or the lips look blue.",
                         "बच्चे को शांत रखें। अगर आराम में भी साँस में आवाज़ हो, पसलियों के बीच त्वचा अंदर खिंचे, या होंठ नीले लगें, तो तुरंत अस्पताल जाएँ।")},
    "bronchiolitis": {"syn": ["bronchiolitis"], "name": "Bronchiolitis (babies)", "items": [
        txt("Saline nose drops", "Saline nose drops: 2–3 drops in each nostril before feeds.", "दूध पिलाने से पहले हर नथुने में 2–3 बूँद सलाइन नेज़ल ड्रॉप डालें।", "Comfort")],
        "notes": ["Usually under 2 years, from a virus. No antibiotics, no salbutamol, no steroids and no cough syrups.", "Small, frequent feeds."],
        "red": ["Fast breathing, chest indrawing, oxygen below 92%, feeding less than half, or pauses in breathing: hospital."],
        "parent": ("Give small, frequent feeds and saline nose drops. Go to hospital at once if breathing is fast or hard, feeding is less than half, or the lips look blue.",
                   "थोड़ा-थोड़ा बार-बार दूध पिलाएँ और नाक में सलाइन ड्रॉप डालें। अगर साँस तेज़ या भारी हो, आधे से कम दूध पिए, या होंठ नीले लगें, तो तुरंत अस्पताल जाएँ।")},
    # stomach
    "dysentery": {"syn": ["dysentery", "blood in stool", "bloody diarrhoea"], "name": "Dysentery (blood in stool)", "items": [
        {"med": "azithromycin", "role": "First choice: 3 days"},
        txt("ORS", "ORS: after each loose stool give 50–100 mL (under 2 years) or 100–200 mL (2 to 10 years), in small sips.",
            "ORS: हर पतले दस्त के बाद 50–100 mL (2 साल से छोटे) या 100–200 mL (2 से 10 साल), छोटे-छोटे घूँट में।"),
        {"med": "zinc", "role": "For 14 days"}],
        "notes": ["Most likely shigella. Check local resistance; send a stool culture if available."],
        "red": ["Dehydration, very sleepy, under 2 months, or no better in 2 days: hospital."],
        "parent": ("Finish all the antibiotic, give ORS and keep feeding. Come back if the blood does not stop in 2 days or the child becomes very sleepy.",
                   "एंटीबायोटिक का पूरा कोर्स करें, ORS दें और खाना जारी रखें। अगर 2 दिन में खून बंद न हो या बच्चा बहुत सुस्त हो जाए, तो फिर से दिखाएँ।")},
    "worms": {"syn": ["worms", "kide", "कीड़े", "deworming"], "name": "Worms (deworming)", "items": [{"med": "albendazole", "role": "One dose"}],
              "notes": ["Routine deworming every 6 months in many areas (National Deworming Day)."],
              "red": ["Severe stomach pain with vomiting and a swollen stomach: rule out obstruction."],
              "parent": ("One dose is enough. Wash hands before eating and after the toilet, and keep nails short.",
                         "एक खुराक काफ़ी है। खाने से पहले और शौच के बाद हाथ धोएँ, और नाखून छोटे रखें।")},
    # skin
    "scabies": {"syn": ["scabies", "khujli", "खुजली"], "name": "Scabies", "items": [
        txt("Permethrin 5% cream", "Permethrin 5% cream: apply from the neck down to the toes (also scalp and face under 2 years), wash off after 8–12 hours, and repeat after 7 days.",
            "पर्मेथ्रिन 5% क्रीम: गर्दन से पैर की उँगलियों तक लगाएँ (2 साल से छोटे बच्चों में सिर और चेहरे पर भी), 8–12 घंटे बाद धो दें, और 7 दिन बाद दोहराएँ।", "First choice"),
        {"med": "cetirizine", "role": "For itching (over 6 months)"}],
        "notes": ["Treat all family members on the same day. Under 2 months: ask a specialist."],
        "red": ["Crusted or infected sores with fever: treat the infection too."],
        "parent": ("Treat everyone in the house on the same day. Wash clothes and bedding in hot water. Itching can last 2 to 4 weeks after treatment.",
                   "घर के सभी लोगों का इलाज एक ही दिन करें। कपड़े और चादरें गर्म पानी में धोएँ। इलाज के बाद 2 से 4 हफ़्ते तक खुजली रह सकती है।")},
    "impetigo": {"syn": ["impetigo", "skin infection"], "name": "Impetigo (skin sores)", "items": [
        txt("Mupirocin ointment", "Mupirocin 2% ointment: apply 3 times a day for 5 days.", "म्यूपिरोसिन 2% मलहम: दिन में 3 बार, 5 दिन तक लगाएँ।", "First choice")],
        "notes": ["Widespread sores or fever: an oral antibiotic is needed (for example cephalexin)."],
        "red": ["Spreading redness, fever or an unwell child: review urgently."],
        "parent": ("Keep the sores clean and covered, and wash hands often. Come back if it spreads or there is fever.",
                   "घावों को साफ़ और ढका रखें, और बार-बार हाथ धोएँ। अगर फैले या बुखार हो, तो फिर से दिखाएँ।")},
    # teeth and mouth
    "teething": {"syn": ["teething"], "name": "Teething", "items": [{"med": "paracetamol", "role": "Only if very uncomfortable (over 3 months)"}],
                 "notes": ["Avoid teething gels with benzocaine or salicylates in babies."],
                 "red": ["High fever or diarrhoea are not from teething: look for another cause."],
                 "parent": ("Teething does not cause high fever or diarrhoea; if these happen, see the doctor. A clean, cool teether can help.",
                            "दाँत निकलने से तेज़ बुखार या दस्त नहीं होते; ऐसा हो तो डॉक्टर को दिखाएँ। साफ़, ठंडा टीथर मदद कर सकता है।")},
    "mouth_ulcers": {"syn": ["mouth ulcer", "mouth ulcers", "chhale", "छाले", "stomatitis"], "name": "Mouth ulcers", "items": [{"med": "paracetamol", "role": "For pain"}],
                     "notes": ["Usually viral and heal in 1–2 weeks. Soft, cool food and plenty of fluids."],
                     "red": ["Not drinking, fewer wet nappies, or ulcers lasting over 2 weeks: review."],
                     "parent": ("Give soft, cool foods and plenty of fluids. Come back if the child cannot drink or the ulcers last more than 2 weeks.",
                                "नरम, ठंडा खाना और खूब तरल दें। अगर बच्चा पी न सके या छाले 2 हफ़्ते से ज़्यादा रहें, तो फिर से दिखाएँ।")},
})

# body areas for the illness picker (an illness can be in more than one area)
CATS = {"fever": "Fever", "head": "Headache", "joint": "Joints and bones", "heart": "Heart", "chest": "Breathing and chest",
        "stomach": "Stomach and gut", "skin": "Skin and allergy", "ent": "Ear, nose and throat", "teeth": "Teeth and mouth",
        "urine": "Urine and kidney", "tb": "Tuberculosis"}
COND_CATS = {
    "fever": ["fever"], "typhoid": ["fever"], "dengue": ["fever"], "malaria": ["fever"], "chickenpox": ["fever", "skin"], "uti": ["fever", "urine"],
    "tension_headache": ["head"], "migraine": ["head"], "sinusitis": ["head", "ent"], "headache_danger": ["head"],
    "sprain": ["joint"], "growing_pains": ["joint"], "jia": ["joint"], "septic_arthritis": ["joint"], "tb_bone": ["joint", "tb"], "rheumatic": ["joint", "heart"],
    "endocarditis": ["heart", "teeth"], "mi": ["heart"], "heart_failure": ["heart"], "kawasaki": ["heart", "fever"], "svt": ["heart"],
    "pneumonia": ["chest"], "cold": ["chest", "ent"], "asthma": ["chest"], "croup": ["chest"], "bronchiolitis": ["chest"], "tb": ["chest", "tb"],
    "diarrhoea": ["stomach"], "dysentery": ["stomach"], "worms": ["stomach"],
    "allergy": ["skin"], "scabies": ["skin"], "impetigo": ["skin"],
    "ear": ["ent"], "throat": ["ent"],
    "toothache": ["teeth"], "dental_infection": ["teeth"], "teething": ["teeth"], "mouth_ulcers": ["teeth"],
    "tb_brain": ["tb"],
}
for _k, _v in CONDS.items():
    _v["cats"] = COND_CATS.get(_k, [])

# WHO median weight for age (kg), at 0, 3, 6, 9, 12, 18, 24, 36 … 120 months; used only to check the weight entered
WHO = {"m": [0, 3, 6, 9, 12, 18, 24, 36, 48, 60, 72, 84, 96, 108, 120],
       "boy": [3.3, 6.4, 7.9, 8.9, 9.6, 10.9, 12.2, 14.3, 16.3, 18.3, 20.5, 22.9, 25.4, 28.1, 31.2],
       "girl": [3.2, 5.8, 7.3, 8.2, 8.9, 10.2, 11.5, 13.9, 16.1, 18.2, 20.2, 22.4, 25.0, 28.2, 31.9]}


def allowed():
    """The two owner accounts only (owner's decision, 1 Dec 2026): this is a prescribing aid, not for staff or parents."""
    return (g.user.get("email") or "").lower() in A.OWNER_EMAILS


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
.cats,.ills{display:flex;flex-wrap:wrap;gap:8px}.ills:empty{display:none}
.cats button,.ills button{font:inherit;font-size:14px;font-weight:700;border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:99px;padding:8px 14px;cursor:pointer}
.cats button.on{background:var(--accent);border-color:var(--accent);color:#fff}.ills button{background:var(--tint);border-color:#F6D5D5}
.ills button.on{background:#fff;border-color:var(--accent);color:var(--accent);box-shadow:0 0 0 2px var(--accent) inset}.ills button.em::before{content:"🚑 "}
.cemerg{background:var(--accent);color:#fff;border-radius:12px;padding:10px 12px;font-weight:800}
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
 var raw=per/unitMg,u=Math.round(raw/step)*step,dn=Math.floor(raw/step+1e-9)*step;if(u*unitMg>lim+1e-9)u=dn;
 if(u*unitMg>per*1.1&&dn>0&&dn*unitMg>=per*0.8)u=dn;u=Math.round(u*10)/10;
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
function freq(r,cfg,lang){if(cfg.once_en)return lang==='hi'?cfg.once_hi:cfg.once_en;var n=r.doses,e=Math.round(r.every);
 if(cfg.prn)return lang==='hi'?'ज़रूरत हो तो हर '+e+' घंटे में, 24 घंटे में '+n+' बार से ज़्यादा नहीं':'every '+e+' hours if needed, not more than '+n+' times in 24 hours';
 var en={1:'once a day',2:'twice a day (every 12 hours)',3:'3 times a day (every 8 hours)',4:'4 times a day (every 6 hours)'},hi={1:'दिन में एक बार',2:'दिन में दो बार (हर 12 घंटे)',3:'दिन में तीन बार (हर 8 घंटे)',4:'दिन में चार बार (हर 6 घंटे)'};
 return (lang==='hi'?hi:en)[n]||(lang==='hi'?'हर '+e+' घंटे में':'every '+e+' hours');}
function dur(cfg,lang){if(cfg.once_en)return '';if(lang==='hi'&&cfg.dur_hi)return ' '+cfg.dur_hi;if(lang!=='hi'&&cfg.dur_en)return ' '+cfg.dur_en;
 var d=(cfg.days_u2&&child().m<24)?cfg.days_u2:cfg.days;if(d)return lang==='hi'?' '+d+' दिन तक':' for '+d+' days';return '';}
function line(row,lang){var cfg=row.cfg;if(cfg.text)return lang==='hi'?cfg.hi:cfg.en;var nm=cfg.custom?(row.cname||'Medicine'):cfg.name;
 if(row.own)return nm+': '+row.own;var r=row.r;if(!r||!r.ok)return '';
 return lang==='hi'?nm+' ('+r.form+'): '+amount(r,'hi')+' '+freq(r,cfg,'hi')+dur(cfg,'hi')+' दें।':nm+' ('+r.form+'): give '+amount(r,'en')+' '+freq(r,cfg,'en')+dur(cfg,'en')+'.';}
var rows=[],cond=null,CN={},MN={},CATS=D.cats;
function showCat(k){document.querySelectorAll('#cats button').forEach(function(b){b.classList.toggle('on',b.dataset.k===k);});
 var box=$('ills');box.textContent='';Object.keys(C).forEach(function(ck){if((C[ck].cats||[]).indexOf(k)<0)return;
  var b=el('button','ill'+(C[ck].emergency?' em':''),C[ck].name);b.type='button';b.dataset.k=ck;
  b.onclick=function(){$('condq').value=C[ck].name;showCond();};box.appendChild(b);});}
function bare(t){return String(t||'').toLowerCase().replace(/\s*\(.*\)\s*$/,'').trim();}
Object.keys(C).forEach(function(k){CN[k.replace(/_/g,' ')]=k;CN[C[k].name.toLowerCase()]=k;CN[bare(C[k].name)]=k;CN[bare(C[k].name).split(',')[0]]=k;(C[k].syn||[]).forEach(function(w){CN[w.toLowerCase()]=k;});});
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
  s-=Math.abs(r.given-r.target)/Math.max(r.target,1)*80;if(r.given>r.target*1.1)s-=30;if(row.cfg.hi&&r.mgkg>row.cfg.hi+0.05)s-=40;if(row.cfg.lo&&r.mgkg&&r.mgkg<row.cfg.lo-0.05)s-=40;if(s>bs){bs=s;best=i;}});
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
 $('cinfo').hidden=!cond||cond.own;$('cown').hidden=!(cond&&cond.own);$('cemerg').hidden=!(cond&&cond.emergency);
 document.querySelectorAll('#ills button').forEach(function(b){b.classList.toggle('on',!!cond&&C[b.dataset.k]===cond);});if(!cond||cond.own){slip();return;}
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
document.querySelectorAll('#cats button').forEach(function(b){b.onclick=function(){showCat(b.dataset.k);};});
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
        return A.go("/", "That page is only for the clinic's doctors.", True)
    data = json.dumps({"meds": MEDS, "conds": CONDS, "who": WHO, "cats": CATS}, ensure_ascii=False).replace("</", "<\\/")
    cats = "".join(f'<button type="button" data-k="{k}">{esc(v)}</button>' for k, v in CATS.items())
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
        f'<div class="lbl">Choose an area</div><div class="cats" id="cats">{cats}</div><div class="ills" id="ills"></div>'
        '<label>Or type any illness<input id="condq" list="condlist" autocomplete="off" maxlength="80" placeholder="For example: fever, bone TB, heart attack"></label>'
        '<div class="cemerg" id="cemerg" hidden>🚑 Hospital care. No home doses are given for this: see the notes below.</div>'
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
