"""Small helpers shared by the views."""

from core.models import SearchLog


def get_session_key(request):
    """A stable session key, creating the session if needed. Used to tie
    anonymous trip plans and chats to a browser."""

    if not request.session.session_key:
        request.session.save()

    return request.session.session_key or ""


def log_search(request, kind, **fields):
    """Record a search. Never lets a logging failure break the page the
    user actually asked for."""

    try:
        SearchLog.objects.create(
            user=request.user if request.user.is_authenticated else None,
            session_key="" if request.user.is_authenticated else get_session_key(request),
            kind=kind,
            **fields,
        )
    except Exception:  # pragma: no cover
        pass


def owned_trips(request):
    """Trip plans belonging to this visitor -- by user when logged in,
    by session key otherwise."""

    from core.models import TripPlan

    if request.user.is_authenticated:
        return TripPlan.objects.filter(user=request.user)

    return TripPlan.objects.filter(session_key=get_session_key(request))
