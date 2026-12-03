from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import render

from . import exports
from .aggregates import MIN_GROUP, build_dashboard


def staff_only(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def _include_demo(request):
    return request.GET.get("demo") != "0"


@staff_only
def dashboard(request):
    ctx = build_dashboard(include_demo=_include_demo(request))
    response = render(request, "research/dashboard.html", ctx)
    response["Cache-Control"] = "no-store"
    return response


@staff_only
def export_index(request):
    items = [(name, exports.available(name)) for name in exports.DATASETS]
    return render(request, "research/export.html", {"items": items, "min_group": MIN_GROUP,
                                                    "include_demo": _include_demo(request)})


@staff_only
def export_csv(request, dataset):
    if dataset not in exports.DATASETS or not exports.available(dataset):
        raise Http404
    response = HttpResponse(exports.build_csv(dataset, _include_demo(request)), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="research-{dataset}.csv"'
    response["Cache-Control"] = "no-store"
    return response
