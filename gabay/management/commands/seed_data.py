"""Seed data for GabayLunas (SDD v2.1 section 1.4 minimums).

Run:  python manage.py seed_data
Safe to re-run: rows are updated in place, never duplicated.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from gabay.models import (DietaryGuideline, Facility, Illness, IllnessMedicine,
                          IllnessSymptom, Medicine, Symptom)

REVIEWER_1 = "reviewer1@example.com"  # submits content
REVIEWER_2 = "reviewer2@example.com"  # approves or rejects (must differ: BR-11)
DUMMY_NAMES = ["aad", "asd", "test"]  # throwaway symptoms/illnesses from practice

# (name, body part, red-flag warning or None)
SYMPTOMS = [
    ("Fever", "Body", None), ("Chills", "Body", None), ("Body aches", "Body", None),
    ("Fatigue", "Body", None), ("Joint pain", "Body", None), ("Rash", "Skin", None),
    ("Headache", "Head", None), ("Pain behind the eyes", "Head", None),
    ("Runny nose", "Nose", None), ("Sneezing", "Nose", None),
    ("Nasal congestion", "Nose", None), ("Itchy eyes", "Eyes", None),
    ("Cough", "Throat", None), ("Sore Throat", "Throat", None),
    ("Diarrhea", "Abdomen", None), ("Stomach pain", "Abdomen", None),
    ("Nausea", "Abdomen", None), ("Vomiting", "Abdomen", None),
    ("Heartburn", "Chest", None),
    ("Chest pain", "Chest", "Chest pain can signal a heart emergency. Seek immediate hospital care."),
    ("Difficulty breathing", "Chest", "Difficulty breathing needs emergency care. Go to the nearest ER now."),
    ("Fainting", "Head", "Fainting can signal a serious condition. Seek immediate hospital care."),
    ("Confusion", "Head", "Sudden confusion needs emergency care. Seek immediate hospital care."),
    ("Severe bleeding", "Body", "Severe bleeding is an emergency. Seek immediate hospital care."),
]

DOSE = "Follow the dosage on the product label, or as advised by a doctor or pharmacist."


def med(key, generic, brand, form, ingredient, contra, fda, status="APPROVED", notes=""):
    return dict(key=key, generic_name=generic, brand_name=brand, dosage_form=form,
                active_ingredient=ingredient, contraindications=contra,
                fda_registration_no=fda, status=status, notes=notes)


# Replace each "VERIFY-nn" with the number from the FDA Philippines portal (step 7)
MEDICINES = [
    med("biogesic", "Paracetamol", "Biogesic", "500 mg tablet", "Paracetamol",
        "Allergy to paracetamol; liver disease. Do not combine with other paracetamol products.", "VERIFY-01"),
    med("tempra", "Paracetamol", "Tempra", "120 mg/5 mL syrup", "Paracetamol",
        "Allergy to paracetamol; liver disease. Do not combine with other paracetamol products.", "VERIFY-02"),
    med("advil", "Ibuprofen", "Advil", "200 mg tablet", "Ibuprofen",
        "Stomach ulcer or bleeding, kidney disease, asthma triggered by pain relievers, late pregnancy. Avoid in dengue unless a doctor advises.", "VERIFY-03"),
    med("claritin", "Loratadine", "Claritin", "10 mg tablet", "Loratadine",
        "Allergy to loratadine. Ask a doctor first if pregnant or if you have liver disease.", "VERIFY-04"),
    med("neozep", "Phenylephrine + Chlorphenamine + Paracetamol", "Neozep Forte", "Tablet",
        "Phenylephrine, chlorphenamine, paracetamol",
        "High blood pressure, heart disease, glaucoma. Causes drowsiness. Do not combine with other paracetamol products.", "VERIFY-05"),
    med("solmux", "Carbocisteine", "Solmux", "500 mg capsule", "Carbocisteine",
        "Allergy to carbocisteine; active stomach ulcer.", "VERIFY-06"),
    med("lagundi", "Lagundi (Vitex negundo)", "Ascof Lagundi", "600 mg tablet", "Vitex negundo leaf extract",
        "Allergy to the herb. Ask a doctor first if pregnant or breastfeeding.", "VERIFY-07"),
    med("diatabs", "Loperamide", "Diatabs", "2 mg capsule", "Loperamide hydrochloride",
        "Bloody stools, high fever, or diarrhea after antibiotics. Not for young children.", "VERIFY-08"),
    med("hydrite", "Oral rehydration salts", "Hydrite", "Tablet", "Oral rehydration salts (electrolytes and glucose)",
        "Vomiting that does not stop; kidney disease (ask a doctor first).", "VERIFY-09"),
    med("kremil", "Aluminum hydroxide + Magnesium hydroxide + Simethicone", "Kremil-S", "Tablet",
        "Aluminum hydroxide, magnesium hydroxide, simethicone",
        "Kidney disease (ask a doctor first); allergy to any ingredient.", "VERIFY-10"),
    med("strepsils", "Amylmetacresol + Dichlorobenzyl alcohol", "Strepsils", "Lozenge",
        "Amylmetacresol, 2,4-dichlorobenzyl alcohol",
        "Allergy to any ingredient. Not for young children.", "VERIFY-11"),
    med("otrivin", "Xylometazoline", "Otrivin", "Nasal spray", "Xylometazoline hydrochloride",
        "Use only for a few days. Ask a doctor first if you have high blood pressure, heart disease or glaucoma.", "VERIFY-12"),
    med("chlorphenamine", "Chlorphenamine", "", "4 mg tablet", "Chlorphenamine maleate",
        "Causes drowsiness: do not drive. Glaucoma, urinary retention. Not for infants.", "VERIFY-13"),
    med("dextro", "Dextromethorphan", "", "Syrup", "Dextromethorphan hydrobromide",
        "Cough with fever or asthma. Do not use with some antidepressants (ask a pharmacist).", "VERIFY-14"),
    med("guaifenesin", "Guaifenesin", "", "Syrup", "Guaifenesin",
        "Cough lasting more than a week, or with fever or rash. Allergy to guaifenesin.", "VERIFY-15"),
]

# Verification-workflow demo rows: one PENDING and one REJECTED medicine
EXTRA_MEDICINES = [
    med("cetirizine", "Cetirizine", "", "10 mg tablet", "Cetirizine hydrochloride",
        "Allergy to cetirizine. Causes drowsiness.", "VERIFY-16", status="PENDING"),
    med("mefenamic", "Mefenamic acid", "", "500 mg capsule", "Mefenamic acid",
        "Stomach ulcer or bleeding; kidney disease.", "VERIFY-17", status="REJECTED",
        notes="OTC status could not be confirmed with the Philippine FDA. Resubmit with a verified registration number."),
]


def ill(name, severity, description, symptoms, diet, meds, pending_diet=()):
    return dict(name=name, severity=severity, description=description, symptoms=symptoms,
                diet=diet, meds=meds, pending_diet=pending_diet, status="APPROVED", notes="")


# symptoms: (name, weight 1-3) | diet: (DO/DONT, food, reason) | meds: (medicine key, note)
ILLNESSES = [
    ill("Common Cold", "MILD", "Mild viral infection of the nose and throat with sneezing, runny nose and cough.",
        [("Runny nose", 3), ("Sneezing", 3), ("Nasal congestion", 3), ("Sore Throat", 2), ("Cough", 2), ("Headache", 1), ("Fever", 1)],
        [("DO", "Warm fluids", "Replace lost fluids and soothe the throat."),
         ("DO", "Fruits and vegetables", "Support general nutrition while you recover."),
         ("DONT", "Alcohol", "Dehydrates the body and slows recovery.")],
        [("neozep", "For colds with a stuffy nose and mild fever"), ("chlorphenamine", "For runny nose and sneezing"), ("biogesic", "For fever and aches")]),
    ill("Influenza", "MODERATE", "Viral respiratory infection causing sudden fever, body aches, headache, and dry cough.",
        [("Fever", 3), ("Body aches", 3), ("Headache", 2), ("Cough", 2), ("Chills", 2), ("Fatigue", 2), ("Sore Throat", 1)],
        [("DO", "Water and clear fluids", "Prevent dehydration from fever."),
         ("DO", "Warm broth", "Easy to eat and replaces fluids and salt."),
         ("DONT", "Alcohol", "Dehydrates the body and slows recovery.")],
        [("biogesic", "For fever and body aches"), ("tempra", "Syrup for children with fever"), ("advil", "For body aches in adults")]),
    ill("Dengue", "MODERATE", "Mosquito-borne viral infection with high fever, severe headache, and muscle and joint pain.",
        [("Fever", 3), ("Headache", 2), ("Pain behind the eyes", 3), ("Joint pain", 3), ("Body aches", 2), ("Rash", 1), ("Nausea", 1)],
        [("DO", "Water and oral rehydration", "Replace fluids lost to fever."),
         ("DO", "Coconut water", "Helps replace fluids and electrolytes."),
         ("DONT", "Alcohol", "Dehydrates the body and stresses the liver."),
         ("DONT", "Dark red or black foods and drinks", "Can be mistaken for blood in vomit or stool.")],
        [("biogesic", "For fever. Avoid aspirin and ibuprofen unless a doctor advises."), ("hydrite", "To replace lost fluids")]),
    ill("Sore Throat", "MILD", "Scratchy, painful throat, often from a cold or tonsil irritation.",
        [("Sore Throat", 3), ("Fever", 1), ("Cough", 1), ("Headache", 1)],
        [("DO", "Warm fluids", "Soothe the throat."), ("DO", "Soft foods", "Easier to swallow."),
         ("DONT", "Very hot or spicy food", "Irritates the throat.")],
        [("strepsils", "Lozenge for throat pain"), ("biogesic", "For fever and pain")]),
    ill("Allergic Rhinitis", "MILD", "Sneezing, runny or stuffy nose and itchy eyes triggered by dust, pollen or pets.",
        [("Sneezing", 3), ("Runny nose", 3), ("Itchy eyes", 3), ("Nasal congestion", 2)],
        [("DO", "Water", "Keeps the nose and throat moist."),
         ("DONT", "Foods you know you are allergic to", "May worsen allergy symptoms.")],
        [("claritin", "For sneezing and runny nose"), ("chlorphenamine", "Causes drowsiness")]),
    ill("Acute Diarrhea", "MILD", "Sudden loose, watery stools, often with stomach cramps.",
        [("Diarrhea", 3), ("Stomach pain", 2), ("Nausea", 2), ("Vomiting", 2), ("Fever", 1)],
        [("DO", "Oral rehydration solution", "Replaces water and salts lost in stools."),
         ("DO", "Plain rice or banana", "Bland foods are easier on the stomach."),
         ("DONT", "Fatty and fried food", "Harder to digest and may worsen diarrhea."),
         ("DONT", "Alcohol and coffee", "Irritate the gut and dehydrate.")],
        [("hydrite", "First step: replace fluids"), ("diatabs", "Not for bloody stools or fever")],
        pending_diet=[("DO", "Clear chicken broth", "Provides fluids and salt; take small sips.")]),
    ill("Hyperacidity", "MILD", "Burning feeling in the chest or upper stomach caused by too much stomach acid.",
        [("Heartburn", 3), ("Stomach pain", 2), ("Nausea", 1)],
        [("DO", "Small, frequent meals", "Avoid overfilling the stomach."), ("DO", "Oatmeal", "Gentle on the stomach."),
         ("DONT", "Spicy and fried food", "Can trigger acid reflux."), ("DONT", "Coffee and soft drinks", "Increase stomach acid.")],
        [("kremil", "For heartburn and gas")]),
    ill("Tension Headache", "MILD", "Dull, band-like head pain linked to stress, tiredness or skipped meals.",
        [("Headache", 3), ("Fatigue", 1), ("Body aches", 1)],
        [("DO", "Water", "Dehydration can trigger headaches."), ("DONT", "Skipping meals", "Low blood sugar can trigger headaches."),
         ("DONT", "Too much coffee", "Caffeine swings can worsen headaches.")],
        [("biogesic", "For mild headache"), ("advil", "For headache in adults")]),
    ill("Acute Cough", "MILD", "Short-term cough from a cold or throat irritation, with or without phlegm.",
        [("Cough", 3), ("Sore Throat", 1), ("Fatigue", 1)],
        [("DO", "Warm water with honey", "Soothes the throat. Not for children under 1 year."),
         ("DONT", "Very oily and fried food", "Can worsen throat irritation.")],
        [("solmux", "For cough with thick phlegm"), ("lagundi", "Herbal option for cough"),
         ("dextro", "For dry cough"), ("guaifenesin", "To loosen phlegm")]),
    ill("Nasal Congestion", "MILD", "Stuffy nose from a cold, allergy or dry air.",
        [("Nasal congestion", 3), ("Runny nose", 2), ("Headache", 1)],
        [("DO", "Warm fluids and soup", "Help thin mucus."), ("DONT", "Alcohol", "Can worsen nasal swelling.")],
        [("otrivin", "Short-term use only"), ("neozep", "For colds with a stuffy nose")]),
]

# Verification-workflow demo row: one PENDING illness
PENDING_ILLNESS = dict(
    name="Mild Dehydration", severity="MODERATE", status="PENDING", notes="",
    description="Not enough body water, with tiredness and headache.",
    symptoms=[("Fatigue", 2), ("Headache", 2)],
    diet=[], meds=[], pending_diet=())


def fac(name, ftype, address, barangay, city, phone, er=False, h24=False):
    return dict(name=name, facility_type=ftype, address=address, barangay=barangay,
                city=city, contact_number=phone, has_er=er, is_24_7=h24)


# Phones are placeholders: "(032) VERIFY-nn" passes the DB check but must be replaced (step 7)
FACILITIES = [
    fac("Vicente Sotto Memorial Medical Center", "HOSPITAL", "B. Rodriguez St.", "Sambag II", "Cebu City", "(032) VERIFY-01", True, True),
    fac("Cebu Doctors' University Hospital", "HOSPITAL", "Osmena Blvd.", "Capitol Site", "Cebu City", "(032) VERIFY-02", True, True),
    fac("Chong Hua Hospital", "HOSPITAL", "Don Mariano Cui St., Fuente Osmena", "Kalubihan", "Cebu City", "(032) VERIFY-03", True, True),
    fac("Perpetual Succour Hospital", "HOSPITAL", "Gorordo Ave.", "Luz", "Cebu City", "(032) VERIFY-04", True, True),
    fac("Cebu (Velez) General Hospital", "HOSPITAL", "F. Ramos St.", "Sambag I", "Cebu City", "(032) VERIFY-05", True, True),
    fac("Cebu City Medical Center", "HOSPITAL", "N. Bacalso Ave.", "Labangon", "Cebu City", "(032) VERIFY-06", True, True),
    fac("University of Cebu Medical Center", "HOSPITAL", "Ouano Ave.", "Banilad", "Mandaue City", "(032) VERIFY-07", True, True),
    fac("Mactan Doctors' Hospital", "HOSPITAL", "M. L. Quezon National Highway", "Basak", "Lapu-Lapu City", "(032) VERIFY-08", True, True),
    fac("Lahug Health Center", "HEALTH_CENTER", "Near the barangay hall (verify)", "Lahug", "Cebu City", "(032) VERIFY-09"),
    fac("Mabolo Health Center", "HEALTH_CENTER", "Near the barangay hall (verify)", "Mabolo", "Cebu City", "(032) VERIFY-10"),
    fac("Guadalupe Health Center", "HEALTH_CENTER", "Near the barangay hall (verify)", "Guadalupe", "Cebu City", "(032) VERIFY-11"),
    fac("Talamban Health Center", "HEALTH_CENTER", "Near the barangay hall (verify)", "Talamban", "Cebu City", "(032) VERIFY-12"),
    fac("Lahug Community Clinic (sample)", "CLINIC", "Sample address (verify)", "Lahug", "Cebu City", "(032) VERIFY-13"),
    fac("Banilad Family Clinic (sample)", "CLINIC", "Sample address (verify)", "Banilad", "Mandaue City", "(032) VERIFY-14"),
    fac("Basak Community Clinic (sample)", "CLINIC", "Sample address (verify)", "Basak", "Lapu-Lapu City", "(032) VERIFY-15"),
]


def fill(obj, **values):
    for key, value in values.items():
        setattr(obj, key, value)


class Command(BaseCommand):
    help = "Seed GabayLunas demo content (idempotent). Removes temporary demo rows first."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        try:
            r1 = User.objects.get(email=REVIEWER_1)
            r2 = User.objects.get(email=REVIEWER_2)
        except User.DoesNotExist:
            raise CommandError("Create reviewer1@example.com and reviewer2@example.com first.")
        removed = self.cleanup()
        symptoms = self.seed_symptoms()
        meds = self.seed_medicines(r1, r2)
        self.seed_illnesses(r1, r2, symptoms, meds)
        self.seed_facilities()
        self.report(removed)

    def review(self, status, r1, r2, notes=""):
        data = {"status": status, "submitted_by": r1, "reviewed_by": None,
                "reviewed_at": None, "review_notes": ""}
        if status != "PENDING":
            data.update(reviewed_by=r2, reviewed_at=timezone.now(), review_notes=notes)
        return data

    def cleanup(self):
        removed = Medicine.objects.filter(fda_registration_no__startswith="DEMO").delete()[0]
        removed += Facility.objects.filter(name__startswith="Demo").delete()[0]
        for name in DUMMY_NAMES:
            removed += Symptom.objects.filter(name__iexact=name).delete()[0]
            removed += Illness.objects.filter(name__iexact=name).delete()[0]
        return removed

    def seed_symptoms(self):
        out = {}
        for name, part, warning in SYMPTOMS:
            obj = Symptom.objects.filter(name__iexact=name).first() or Symptom()
            fill(obj, name=name, body_part=part, is_red_flag=bool(warning),
                 red_flag_message=warning or "")
            obj.save()
            out[name] = obj
        return out

    def seed_medicines(self, r1, r2):
        out = {}
        for m in MEDICINES + EXTRA_MEDICINES:
            obj = (Medicine.objects.filter(generic_name=m["generic_name"], brand_name=m["brand_name"],
                                           dosage_form=m["dosage_form"]).first() or Medicine())
            fill(obj, generic_name=m["generic_name"], brand_name=m["brand_name"],
                 dosage_form=m["dosage_form"], active_ingredient=m["active_ingredient"],
                 dosage_instructions=DOSE, contraindications=m["contraindications"],
                 fda_registration_no=m["fda_registration_no"], is_otc=True,
                 **self.review(m["status"], r1, r2, m["notes"]))
            obj.save()
            out[m["key"]] = obj
        return out

    def seed_illnesses(self, r1, r2, symptoms, meds):
        for d in ILLNESSES + [PENDING_ILLNESS]:
            obj = Illness.objects.filter(name__iexact=d["name"]).first() or Illness()
            fill(obj, name=d["name"], description=d["description"], severity_level=d["severity"],
                 **self.review(d["status"], r1, r2, d["notes"]))
            obj.save()
            obj.illness_links.all().delete()
            IllnessSymptom.objects.bulk_create(
                [IllnessSymptom(illness=obj, symptom=symptoms[s], match_weight=w) for s, w in d["symptoms"]])
            obj.dietary_guidelines.all().delete()
            for status, rows in (("APPROVED", d["diet"]), ("PENDING", d["pending_diet"])):
                for kind, item, reason in rows:
                    DietaryGuideline.objects.create(illness=obj, advice_type=kind, food_item=item,
                                                    reason=reason, **self.review(status, r1, r2))
            obj.illness_medicines.all().delete()
            IllnessMedicine.objects.bulk_create(
                [IllnessMedicine(illness=obj, medicine=meds[k], notes=n) for k, n in d["meds"]])

    def seed_facilities(self):
        for f in FACILITIES:
            obj = Facility.objects.filter(name=f["name"], city=f["city"]).first() or Facility()
            fill(obj, is_active=True, **f)
            obj.save()

    def report(self, removed):
        out, style = self.stdout.write, self.style
        out(style.SUCCESS("Seed complete. Removed %d temporary row(s) (including linked rows)." % removed))
        for model, label in ((Illness, "Illnesses"), (Medicine, "Medicines"), (DietaryGuideline, "Dietary entries")):
            counts = {s: model.objects.filter(status=s).count() for s in ("APPROVED", "PENDING", "REJECTED")}
            out("  %s: %d approved, %d pending, %d rejected" % (label, *counts.values()))
        out("  Symptoms: %d (%d red flag)" % (Symptom.objects.count(), Symptom.objects.filter(is_red_flag=True).count()))
        out("  Facilities: %d active, %d with ER" % (Facility.objects.filter(is_active=True).count(),
                                                  Facility.objects.filter(has_er=True).count()))
        todo = Medicine.objects.filter(fda_registration_no__startswith="VERIFY")
        if todo:
            out(style.WARNING("FDA numbers to verify before Dec 11, 2026: %d" % todo.count()))
            for m in todo:
                out("  %s (%s) %s -> %s" % (m.generic_name, m.brand_name or "generic", m.dosage_form, m.fda_registration_no))
        flagged = Facility.objects.filter(Q(contact_number__contains="VERIFY") | Q(name__icontains="(sample)")
                                          | Q(address__icontains="(verify)"))
        if flagged:
            out(style.WARNING("Facilities to verify before Dec 11, 2026: %d" % flagged.count()))
            for f in flagged:
                out("  %s | %s | %s" % (f.name, f.address, f.contact_number))
