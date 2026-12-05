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
