from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.decorators import DASHBOARD_BY_ROLE, role_required
from gabay.models import DietaryGuideline, Illness, Medicine
from gabay.utils import visible_bookmarks


@login_required
def dashboard_redirect(request):
    return redirect(DASHBOARD_BY_ROLE[request.user.role])


@role_required("CITIZEN")
def citizen_dashboard(request):
    user = request.user
    return render(request, "dashboard/citizen.html", {
        "primary_contact": user.emergency_contacts.filter(is_primary=True).first(),
        "recent_searches": user.search_logs.all()[:5],
        "bookmarks": visible_bookmarks(user)[:5],
    })


@role_required("REVIEWER")
def reviewer_dashboard(request):
    pending = Illness.Status.PENDING
    return render(request, "dashboard/reviewer.html", {
        "pending_illnesses": Illness.objects.filter(status=pending).count(),
        "pending_diet": DietaryGuideline.objects.filter(status=pending).count(),
        "pending_medicines": Medicine.objects.filter(status=pending).count(),
    })