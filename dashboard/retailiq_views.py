import logging
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET
from .analytics_service import PAGES, BUILDERS

logger = logging.getLogger(__name__)

@require_GET
def page_view(request, page="overview"):
    if page not in BUILDERS:
        raise Http404("Dashboard page not found")
    q = request.GET.get("q", "").strip()[:120]
    title = next(title for key, title, group in PAGES if key == page)
    base = {"pages": PAGES, "current_page": page, "page_title": title, "q": q}
    try:
        data = BUILDERS[page](q)
    except (DatabaseError, OSError, ValueError, KeyError, IndexError):
        logger.exception("RetailIQ dashboard page unavailable: %s", page)
        base["error"] = "This page could not load its source data. Check the Django terminal for details and confirm that the required SQL views and reports exist."
        return render(request, "retailiq/dashboard.html", base, status=503)
    return render(request, "retailiq/dashboard.html", {**base, **data})
