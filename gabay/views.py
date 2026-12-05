from itertools import groupby

from django.contrib import messages
from django.db import transaction
from django.db.models import Prefetch, ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .forms import (DietaryGuidelineForm, EmergencyContactForm, FacilityForm,
                    IllnessForm, IllnessSymptomFormSet, MedicineForm,
                    MedicineIllnessFormSet, RejectForm, SymptomCheckForm, SymptomForm)
from .models import (Bookmark, DietaryGuideline, EmergencyContact, Facility, Illness,
                     IllnessMedicine, Medicine, SearchLog, Symptom)
from .utils import bookmark_ids, visible_bookmarks


# ---------- Reviewer: symptoms ----------
@role_required("REVIEWER")
def symptom_list(request):
    return render(request, "gabay/symptom_list.html", {"symptoms": Symptom.objects.all()})


def _symptom_form(request, symptom=None):
    form = SymptomForm(request.POST or None, instance=symptom)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Symptom saved.")
        return redirect("symptom_list")
    title = "Edit symptom" if symptom else "Add symptom"
    return render(request, "gabay/form.html", {"form": form, "title": title, "back": "symptom_list"})


@role_required("REVIEWER")
def symptom_create(request):
    return _symptom_form(request)


@role_required("REVIEWER")
def symptom_edit(request, pk):
    return _symptom_form(request, get_object_or_404(Symptom, pk=pk))


@role_required("REVIEWER")
@require_POST
def symptom_delete(request, pk):
    symptom = get_object_or_404(Symptom, pk=pk)
    try:
        symptom.delete()
        messages.success(request, "Symptom deleted.")
    except ProtectedError:
        messages.error(request, "This symptom is used by an illness. Remove it there first.")
    return redirect("symptom_list")


# ---------- Reviewer: illnesses ----------
@role_required("REVIEWER")
def illness_list(request):
    illnesses = Illness.objects.select_related("submitted_by", "reviewed_by").prefetch_related("illness_links__symptom")
    return render(request, "gabay/illness_list.html", {"illnesses": illnesses})


def _illness_form(request, illness=None):
    form = IllnessForm(request.POST or None, instance=illness)
    formset = IllnessSymptomFormSet(request.POST or None, instance=illness or Illness())
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        rows = [x for x in formset.forms if x.cleaned_data and not x.cleaned_data.get("DELETE")]
        ids = [x.cleaned_data["symptom"].pk for x in rows]
        if not rows:
            messages.error(request, "Link at least one symptom.")
        elif len(ids) != len(set(ids)):
            messages.error(request, "Each symptom can be linked only once.")
        else:
            with transaction.atomic():
                obj = form.save(commit=False)
                obj.submitted_by = request.user
                obj.status = Illness.Status.PENDING
                obj.reviewed_by = None
                obj.reviewed_at = None
                obj.review_notes = ""
                obj.save()
                formset.instance = obj
                formset.save()
            messages.success(request, "Illness saved and set to PENDING.")
            return redirect("illness_list")
    title = "Edit illness" if illness else "Add illness"
    return render(request, "gabay/form.html", {"form": form, "formset": formset, "title": title, "back": "illness_list"})


@role_required("REVIEWER")
def illness_create(request):
    return _illness_form(request)


@role_required("REVIEWER")
def illness_edit(request, pk):
    return _illness_form(request, get_object_or_404(Illness, pk=pk))


@role_required("REVIEWER")
@require_POST
def illness_delete(request, pk):
    get_object_or_404(Illness, pk=pk).delete()
    messages.success(request, "Illness deleted.")
    return redirect("illness_list")


@role_required("REVIEWER")
@require_POST
def illness_reject(request, pk):
    illness = get_object_or_404(Illness, pk=pk, status=Illness.Status.PENDING)
    notes = request.POST.get("review_notes", "").strip()
    if illness.submitted_by_id == request.user.pk:
        messages.error(request, "Another reviewer must review your entry.")
    elif len(notes) < 5:
        messages.error(request, "Rejection notes are required (at least 5 characters).")
    else:
        with transaction.atomic():
            illness.status = Illness.Status.REJECTED
            illness.reviewed_by = request.user
            illness.reviewed_at = timezone.now()
            illness.review_notes = notes
            illness.save()
        messages.success(request, "Illness rejected.")
    return redirect("illness_list")

# ---------- Citizen: Gabay ----------
def _match(ids, include_otc=True):
    prefetches = [
        "illness_links",
        Prefetch("dietary_guidelines", queryset=DietaryGuideline.public.all(), to_attr="approved_diet"),
    ]
    if include_otc:
        prefetches.append(Prefetch(
            "illness_medicines",
            queryset=IllnessMedicine.objects.filter(medicine__in=Medicine.public.all()).select_related("medicine"),
            to_attr="otc_links"))
    found = (Illness.public
             .filter(illness_links__symptom_id__in=ids)
             .distinct()
             .prefetch_related(*prefetches))
    results = []
    for i in found:
        links = list(i.illness_links.all())
        i.score = sum(l.match_weight for l in links if l.symptom_id in ids)
        i.total = sum(l.match_weight for l in links)
        i.match_pct = round(i.score * 100 / i.total)
        i.diet_do = [g for g in i.approved_diet if g.advice_type == "DO"]
        i.diet_dont = [g for g in i.approved_diet if g.advice_type == "DONT"]
        if not include_otc:
            i.otc_links = []
        results.append(i)
    results.sort(key=lambda i: (-i.score, -i.match_pct, i.name))
    return results[:5]


@role_required("CITIZEN")
def gabay_check(request):
    form = SymptomCheckForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        symptoms = list(form.cleaned_data["symptoms"])
        SearchLog.objects.create(
            user=request.user, search_type="SYMPTOM",
            query_text=", ".join(s.name for s in symptoms)[:255],
            red_flag_triggered=any(s.is_red_flag for s in symptoms))
        request.session["gabay_ids"] = [s.pk for s in symptoms]
        return redirect("gabay_results")
    symptoms = Symptom.objects.order_by("body_part", "name")
    groups = {bp: list(g) for bp, g in groupby(symptoms, key=lambda s: s.body_part)}
    return render(request, "gabay/check.html", {"form": form, "groups": groups})


@role_required("CITIZEN")
def gabay_results(request):
    ids = request.session.get("gabay_ids")
    if not ids:
        return redirect("gabay_check")
    red_flags = list(Symptom.objects.filter(pk__in=ids, is_red_flag=True))
    results = _match(ids, include_otc=not red_flags)
    advisory = bool(results) and not red_flags and results[0].severity_level == "MODERATE"
    er_facilities, primary_contact = [], None
    if red_flags:  # URGENT help (BR-13, ISS-03); OTC stays hidden
        er_facilities = list(Facility.objects.filter(is_active=True, has_er=True))
        city = (getattr(request.user, "city", "") or "").strip().lower()
        if city:
            er_facilities.sort(key=lambda f: f.city.lower() != city)
        primary_contact = request.user.emergency_contacts.filter(is_primary=True).first()
    return render(request, "gabay/results.html", {
        "results": results, "red_flags": red_flags, "advisory": advisory,
        "er_facilities": er_facilities, "primary_contact": primary_contact,
        "can_bookmark": True, "bk": bookmark_ids(request.user),
    })


@role_required("CITIZEN")
def history_list(request):
    return render(request, "gabay/history.html", {"logs": request.user.search_logs.order_by("-created_at")})


@role_required("CITIZEN")
@require_POST
def history_delete(request, pk):
    get_object_or_404(SearchLog, pk=pk, user=request.user).delete()
    messages.success(request, "Search deleted.")
    return redirect("history")


@role_required("CITIZEN")
@require_POST
def history_clear(request):
    request.user.search_logs.all().delete()
    messages.success(request, "History cleared.")
    return redirect("history")


# ---------- Reviewer: verification queue ----------
REVIEW_MODELS = {"illness": Illness, "diet": DietaryGuideline, "medicine": Medicine}


def _review_model(kind):
    model = REVIEW_MODELS.get(kind)
    if model is None:
        raise Http404
    return model


@role_required("REVIEWER")
def review_queue(request):
    pending = Illness.Status.PENDING
    entries = [("illness", i) for i in
               Illness.objects.filter(status=pending).select_related("submitted_by")]
    entries += [("diet", g) for g in
                DietaryGuideline.objects.filter(status=pending).select_related("illness", "submitted_by")]
    entries += [("medicine", m) for m in
                Medicine.objects.filter(status=pending).select_related("submitted_by")]
    return render(request, "gabay/queue.html", {"entries": entries})


@role_required("REVIEWER")
@require_POST
def queue_approve(request, kind, pk):
    with transaction.atomic():
        obj = get_object_or_404(_review_model(kind).objects.select_for_update(),
                                pk=pk, status=Illness.Status.PENDING)
        if obj.submitted_by_id == request.user.id:
            messages.error(request, "Another reviewer must approve your entry.")
        else:
            obj.status = Illness.Status.APPROVED
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
            obj.review_notes = ""
            obj.save()
            messages.success(request, "Entry approved.")
    return redirect("review_queue")


@role_required("REVIEWER")
@require_POST
def queue_reject(request, kind, pk):
    form = RejectForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Review notes are required to reject an entry.")
        return redirect("review_queue")
    with transaction.atomic():
        obj = get_object_or_404(_review_model(kind).objects.select_for_update(),
                                pk=pk, status=Illness.Status.PENDING)
        if obj.submitted_by_id == request.user.id:
            messages.error(request, "Another reviewer must review your entry.")
        else:
            obj.status = Illness.Status.REJECTED
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
            obj.review_notes = form.cleaned_data["review_notes"]
            obj.save()
            messages.success(request, "Entry rejected with notes.")
    return redirect("review_queue")


# ---------- Reviewer: dietary guidelines ----------
@role_required("REVIEWER")
def diet_list(request, illness_pk):
    illness = get_object_or_404(Illness, pk=illness_pk)
    items = illness.dietary_guidelines.select_related("submitted_by")
    return render(request, "gabay/diet_list.html", {"illness": illness, "items": items})


def _diet_form(request, illness, guideline=None):
    form = DietaryGuidelineForm(request.POST or None, instance=guideline)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.illness = illness
            obj.submitted_by = request.user
            obj.status = Illness.Status.PENDING
            obj.reviewed_by = None
            obj.reviewed_at = None
            obj.review_notes = ""
            obj.save()
        messages.success(request, "Dietary entry saved and set to PENDING.")
        return redirect("diet_list", illness_pk=illness.pk)
    title = "Edit dietary entry" if guideline else "Add dietary entry"
    return render(request, "gabay/form.html",
                  {"form": form, "title": title, "back": "diet_list", "back_arg": illness.pk})


@role_required("REVIEWER")
def diet_create(request, illness_pk):
    return _diet_form(request, get_object_or_404(Illness, pk=illness_pk))


@role_required("REVIEWER")
def diet_edit(request, pk):
    guideline = get_object_or_404(DietaryGuideline, pk=pk)
    return _diet_form(request, guideline.illness, guideline)


@role_required("REVIEWER")
@require_POST
def diet_delete(request, pk):
    guideline = get_object_or_404(DietaryGuideline, pk=pk)
    illness_pk = guideline.illness_id
    guideline.delete()
    messages.success(request, "Dietary entry deleted.")
    return redirect("diet_list", illness_pk=illness_pk)


# ---------- Reviewer: medicines ----------
@role_required("REVIEWER")
def medicine_list(request):
    medicines = Medicine.objects.select_related("submitted_by")
    return render(request, "gabay/medicine_list.html", {"medicines": medicines})


def _medicine_form(request, medicine=None):
    form = MedicineForm(request.POST or None, instance=medicine)
    formset = MedicineIllnessFormSet(request.POST or None, instance=medicine or Medicine())
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        rows = [x for x in formset.forms if x.cleaned_data and not x.cleaned_data.get("DELETE")]
        ids = [x.cleaned_data["illness"].pk for x in rows]
        if len(ids) != len(set(ids)):
            messages.error(request, "Each illness can be linked only once.")
        else:
            with transaction.atomic():
                obj = form.save(commit=False)
                obj.submitted_by = request.user
                obj.status = Illness.Status.PENDING
                obj.reviewed_by = None
                obj.reviewed_at = None
                obj.review_notes = ""
                obj.save()
                formset.instance = obj
                formset.save()
            messages.success(request, "Medicine saved and set to PENDING.")
            return redirect("medicine_list")
    title = "Edit medicine" if medicine else "Add medicine"
    return render(request, "gabay/form.html", {
        "form": form, "formset": formset, "title": title,
        "back": "medicine_list", "formset_title": "Linked illnesses (optional)"})


@role_required("REVIEWER")
def medicine_create(request):
    return _medicine_form(request)


@role_required("REVIEWER")
def medicine_edit(request, pk):
    return _medicine_form(request, get_object_or_404(Medicine, pk=pk))


@role_required("REVIEWER")
@require_POST
def medicine_delete(request, pk):
    get_object_or_404(Medicine, pk=pk).delete()
    messages.success(request, "Medicine deleted.")
    return redirect("medicine_list")


# ---------- Citizen: Lunas ----------
@role_required("CITIZEN")
def lunas_list(request):
    q = request.GET.get("q", "").strip()
    medicines = Medicine.public.all()
    if q:
        medicines = medicines.filter(
            Q(generic_name__icontains=q) | Q(brand_name__icontains=q) |
            Q(medicine_links__illness__name__icontains=q,
              medicine_links__illness__status=Illness.Status.APPROVED)).distinct()
        last = request.user.search_logs.first()
        if not (last and last.search_type == "MEDICINE" and last.query_text == q[:255]):
            SearchLog.objects.create(user=request.user, search_type="MEDICINE", query_text=q[:255])
    return render(request, "gabay/lunas_list.html",
                  {"medicines": medicines.order_by("generic_name"), "q": q})


@role_required("CITIZEN")
def lunas_detail(request, pk):
    medicine = get_object_or_404(Medicine.public, pk=pk)  # 404 unless APPROVED and OTC
    links = medicine.medicine_links.filter(
        illness__status=Illness.Status.APPROVED).select_related("illness")
    return render(request, "gabay/lunas_detail.html", {
        "medicine": medicine, "links": links,
        "can_bookmark": True, "bk": bookmark_ids(request.user)})


# ---------- Reviewer: facilities ----------
@role_required("REVIEWER")
def facility_list(request):
    return render(request, "gabay/facility_list.html", {"facilities": Facility.objects.all()})


def _facility_form(request, facility=None):
    form = FacilityForm(request.POST or None, instance=facility)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Facility saved.")
        return redirect("facility_list")
    title = "Edit facility" if facility else "Add facility"
    return render(request, "gabay/form.html", {"form": form, "title": title, "back": "facility_list"})


@role_required("REVIEWER")
def facility_create(request):
    return _facility_form(request)


@role_required("REVIEWER")
def facility_edit(request, pk):
    return _facility_form(request, get_object_or_404(Facility, pk=pk))


@role_required("REVIEWER")
@require_POST
def facility_delete(request, pk):
    get_object_or_404(Facility, pk=pk).delete()
    messages.success(request, "Facility deleted.")
    return redirect("facility_list")


# ---------- Public: facility directory ----------
def facility_directory(request):
    active = Facility.objects.filter(is_active=True)
    city = request.GET.get("city", "").strip()
    barangay = request.GET.get("barangay", "").strip()
    ftype = request.GET.get("type", "").strip()
    er_only = bool(request.GET.get("er"))
    facilities = active
    if city:
        facilities = facilities.filter(city=city)
    if barangay:
        facilities = facilities.filter(barangay=barangay)
    if ftype in Facility.FacilityType.values:
        facilities = facilities.filter(facility_type=ftype)
    if er_only:
        facilities = facilities.filter(has_er=True)
    can_bookmark = request.user.is_authenticated and getattr(request.user, "role", "") == "CITIZEN"
    return render(request, "gabay/facility_directory.html", {
        "facilities": facilities.order_by("-has_er", "name"),
        "cities": active.order_by("city").values_list("city", flat=True).distinct(),
        "barangays": active.order_by("barangay").values_list("barangay", flat=True).distinct(),
        "types": Facility.FacilityType.choices,
        "city": city, "barangay": barangay, "ftype": ftype, "er_only": er_only,
        "can_bookmark": can_bookmark, "bk": bookmark_ids(request.user),
    })


# ---------- Citizen: emergency (ICE) contacts ----------
@role_required("CITIZEN")
def contact_list(request):
    contacts = list(request.user.emergency_contacts.all())
    return render(request, "gabay/contact_list.html",
                  {"contacts": contacts, "can_add": len(contacts) < 3})


@role_required("CITIZEN")
def contact_create(request):
    form = EmergencyContactForm(request.POST or None, instance=EmergencyContact(user=request.user))
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            existing = list(EmergencyContact.objects.select_for_update().filter(user=request.user))
            if len(existing) >= 3:
                messages.error(request, "You can save up to 3 emergency contacts.")
                return redirect("contact_list")
            contact = form.save(commit=False)
            if not existing:
                contact.is_primary = True  # first contact becomes primary
            elif contact.is_primary:
                EmergencyContact.objects.filter(user=request.user, is_primary=True).update(is_primary=False)
            contact.save()
        messages.success(request, "Emergency contact saved.")
        return redirect("contact_list")
    return render(request, "gabay/form.html",
                  {"form": form, "title": "Add emergency contact", "back": "contact_list"})


@role_required("CITIZEN")
def contact_edit(request, pk):
    contact = get_object_or_404(EmergencyContact, pk=pk, user=request.user)  # own data only
    was_primary = contact.is_primary
    form = EmergencyContactForm(request.POST or None, instance=contact)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            list(EmergencyContact.objects.select_for_update().filter(user=request.user))
            obj = form.save(commit=False)
            if was_primary:
                obj.is_primary = True  # pick another contact as primary to change it
            elif obj.is_primary:
                EmergencyContact.objects.filter(user=request.user, is_primary=True).exclude(pk=obj.pk).update(is_primary=False)
            obj.save()
        messages.success(request, "Emergency contact updated.")
        return redirect("contact_list")
    return render(request, "gabay/form.html",
                  {"form": form, "title": "Edit emergency contact", "back": "contact_list"})


@role_required("CITIZEN")
@require_POST
def contact_delete(request, pk):
    with transaction.atomic():
        contacts = list(EmergencyContact.objects.select_for_update().filter(user=request.user))
        contact = next((c for c in contacts if c.pk == pk), None)
        if contact is None:
            raise Http404
        was_primary = contact.is_primary
        contact.delete()
        if was_primary:  # promote the oldest remaining contact
            oldest = EmergencyContact.objects.filter(user=request.user).order_by("created_at").first()
            if oldest:
                oldest.is_primary = True
                oldest.save(update_fields=["is_primary"])
    messages.success(request, "Emergency contact deleted.")
    return redirect("contact_list")


# ---------- Citizen: illness detail and bookmarks ----------
@role_required("CITIZEN")
def illness_detail(request, pk):
    illness = get_object_or_404(Illness.public, pk=pk)  # PENDING/REJECTED -> 404 (BR-07)
    diet = DietaryGuideline.public.filter(illness=illness)
    otc = IllnessMedicine.objects.filter(
        illness=illness, medicine__in=Medicine.public.all()).select_related("medicine")
    return render(request, "gabay/illness_detail.html", {
        "illness": illness, "diet_do": diet.filter(advice_type="DO"),
        "diet_dont": diet.filter(advice_type="DONT"), "otc": otc,
        "can_bookmark": True, "bk": bookmark_ids(request.user)})


BOOKMARK_TARGETS = {
    "illness": (Illness.public, "illness"),
    "medicine": (Medicine.public, "medicine"),
    "facility": (Facility.objects.filter(is_active=True), "facility"),
}


@role_required("CITIZEN")
def bookmark_list(request):
    marks = list(visible_bookmarks(request.user))
    return render(request, "gabay/bookmark_list.html", {
        "illnesses": [b for b in marks if b.illness_id],
        "medicines": [b for b in marks if b.medicine_id],
        "facilities": [b for b in marks if b.facility_id]})


@role_required("CITIZEN")
@require_POST
def bookmark_toggle(request, kind, pk):
    if kind not in BOOKMARK_TARGETS:
        raise Http404
    manager, field = BOOKMARK_TARGETS[kind]
    with transaction.atomic():
        existing = request.user.bookmarks.filter(**{field + "_id": pk})
        if existing.exists():
            existing.delete()
            messages.success(request, "Bookmark removed.")
        else:
            item = get_object_or_404(manager, pk=pk)  # only visible items can be saved
            Bookmark.objects.create(user=request.user, **{field: item})
            messages.success(request, "Bookmark saved.")
    nxt = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = reverse("bookmark_list")
    return redirect(nxt)
