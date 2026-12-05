from django.db.models import Q


def visible_bookmarks(user):
    # BR-15: hide bookmarks to items that are no longer APPROVED/OTC or are inactive
    return user.bookmarks.filter(
        Q(illness__status="APPROVED")
        | Q(medicine__status="APPROVED", medicine__is_otc=True)
        | Q(facility__is_active=True)
    ).select_related("illness", "medicine", "facility")


def bookmark_ids(user):
    ids = {"illness": set(), "medicine": set(), "facility": set()}
    if user.is_authenticated:
        for i, m, f in user.bookmarks.values_list("illness_id", "medicine_id", "facility_id"):
            if i: ids["illness"].add(i)
            if m: ids["medicine"].add(m)
            if f: ids["facility"].add(f)
    return ids
