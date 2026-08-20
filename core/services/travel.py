"""
Travel cost and route lookup.

Migrated from ai/travel_cost.py. The old module parsed "3 Hours 20
Minutes" into minutes on every import so it could sort by duration; that
parsing now happens once during `manage.py import_datasets` and is stored
in TravelRoute.duration_minutes, so sorting is a plain ORM order_by.
"""

import re

from django.db.models import Q

from core.models import TravelRoute


def parse_duration_to_minutes(text):
    """'3 Hours 20 Minutes' -> 200. Used by the dataset importer."""

    text = str(text or "")

    hours = re.search(r"(\d+)\s*Hour", text, re.IGNORECASE)
    minutes = re.search(r"(\d+)\s*Minute", text, re.IGNORECASE)

    total = 0
    if hours:
        total += int(hours.group(1)) * 60
    if minutes:
        total += int(minutes.group(1))

    return total


def _routes_between(source, destination):
    return TravelRoute.objects.filter(
        source__iexact=str(source or "").strip(),
        destination__iexact=str(destination or "").strip(),
    )


def estimate_cost(source, destination, transport):
    """The specific route the user picked, or None if that combination
    isn't in the dataset."""

    route = _routes_between(source, destination).filter(
        transport__iexact=str(transport or "").strip()
    ).first()

    return route


def cheapest_route(source, destination):
    return _routes_between(source, destination).order_by("cost").first()


def fastest_route(source, destination):
    """Cheapest among the quickest -- duration_minutes of 0 means the
    dataset had no parseable time, so those sort last rather than first."""

    routes = _routes_between(source, destination).exclude(duration_minutes=0)

    if not routes.exists():
        routes = _routes_between(source, destination)

    return routes.order_by("duration_minutes", "cost").first()


def all_routes(source, destination):
    return list(_routes_between(source, destination).order_by("cost"))


def travel_cities():
    """Every city that appears as a source or a destination."""

    sources = TravelRoute.objects.values_list("source", flat=True)
    destinations = TravelRoute.objects.values_list("destination", flat=True)

    return sorted({c.strip() for c in list(sources) + list(destinations) if c},
                  key=str.lower)


def destination_cities():
    """Only cities you can travel TO -- the four Kumbh host cities."""

    return sorted(
        {
            c.strip()
            for c in TravelRoute.objects.values_list("destination", flat=True)
            if c
        },
        key=str.lower,
    )


def transport_options(source=None, destination=None):
    query = TravelRoute.objects.all()

    if source and destination:
        query = query.filter(
            Q(source__iexact=source.strip()) & Q(destination__iexact=destination.strip())
        )

    return sorted({t for t in query.values_list("transport", flat=True) if t})
