from django.shortcuts import render


def crisis(request):
    """Crisis page. Public: no login or consent needed. B2 replaces the content."""
    return render(request, "safety/crisis.html")
