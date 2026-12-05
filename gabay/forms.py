from django import forms
from django.forms import inlineformset_factory

from .models import (DietaryGuideline, EmergencyContact, Facility, Illness,
                     IllnessMedicine, IllnessSymptom, Medicine, Symptom)


class SymptomForm(forms.ModelForm):
    class Meta:
        model = Symptom
        fields = ["name", "body_part", "is_red_flag", "red_flag_message"]

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 3:
            raise forms.ValidationError("Name must be at least 3 characters.")
        qs = Symptom.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A symptom with this name already exists.")
        return name

    def clean(self):
        data = super().clean()
        if data.get("is_red_flag") and not (data.get("red_flag_message") or "").strip():
            self.add_error("red_flag_message", "A red-flag symptom needs a warning message.")
        return data


class IllnessForm(forms.ModelForm):
    class Meta:
        model = Illness
        fields = ["name", "description", "severity_level"]

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 3:
            raise forms.ValidationError("Name must be at least 3 characters.")
        qs = Illness.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("An illness with this name already exists.")
        return name

    def clean_description(self):
        desc = " ".join(self.cleaned_data["description"].split())
        if len(desc) < 20:
            raise forms.ValidationError("Description must be at least 20 characters.")
        return desc


IllnessSymptomFormSet = inlineformset_factory(
    Illness, IllnessSymptom, fields=["symptom", "match_weight"], extra=3, can_delete=True)


class SymptomCheckForm(forms.Form):
    symptoms = forms.ModelMultipleChoiceField(
        queryset=Symptom.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Select at least one symptom."},
    )


class RejectForm(forms.Form):
    review_notes = forms.CharField(
        widget=forms.Textarea,
        error_messages={"required": "Review notes are required."})


class DietaryGuidelineForm(forms.ModelForm):
    class Meta:
        model = DietaryGuideline
        fields = ["advice_type", "food_item", "reason"]


class MedicineForm(forms.ModelForm):
    is_otc = forms.ChoiceField(
        label="Is this medicine OTC according to the Philippine FDA?",
        choices=[("yes", "Yes"), ("no", "No")], widget=forms.RadioSelect)

    class Meta:
        model = Medicine
        fields = ["generic_name", "brand_name", "dosage_form", "active_ingredient",
                  "dosage_instructions", "contraindications", "fda_registration_no", "is_otc"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["is_otc"] = "yes"

    def clean_is_otc(self):  # layer 1 of the Rx block
        if self.cleaned_data["is_otc"] != "yes":
            raise forms.ValidationError(
                "Only OTC medicines can be stored. Prescription or regulated drugs are not allowed.")
        return True


MedicineIllnessFormSet = inlineformset_factory(
    Medicine, IllnessMedicine, fields=["illness", "notes"], extra=2, can_delete=True)


class FacilityForm(forms.ModelForm):
    class Meta:
        model = Facility
        fields = ["name", "facility_type", "address", "barangay", "city",
                  "contact_number", "has_er", "is_24_7", "is_active"]


class EmergencyContactForm(forms.ModelForm):
    class Meta:
        model = EmergencyContact
        fields = ["contact_name", "relationship", "phone_number", "is_primary"]
        labels = {"is_primary": "Make this my primary contact"}
