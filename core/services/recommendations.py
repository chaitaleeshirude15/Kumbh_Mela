"""
Hotel, restaurant and tourist-place recommendations.

Migrated from ai/hotel_recommendation.py, ai/restaurant_recommendation.py
and ai/places_recommendation.py.

The old code loaded a CSV into a module-level DataFrame at import time and
filtered it with pandas. This version queries the Django ORM, so anything
edited in Django Admin takes effect immediately. The behaviour is the
same, including the two fallbacks that made the old version forgiving:

  - "ujjain, madhya pradesh" still matches a search for "ujjain"
  - if nothing fits the budget, the best-rated options in the city are
    returned rather than an empty list
"""

from django.db.models import Q

from core.models import EmergencyService, Hotel, Restaurant, TouristPlace

DEFAULT_LIMIT = 5


def _city_filter(city):
    """Build a Q object that reproduces the old city_matches() rules.

    Matches an exact city, a 'City, State' variant, and the part before
    the first comma.
    """

    city = str(city or "").strip()
    main = city.split(",")[0].strip()

    if not main:
        return Q(pk__in=[])

    return Q(city__iexact=city) | Q(city__iexact=main) | Q(city__istartswith=main + ",")


def _safe_number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------
# HOTELS
# ---------------------------------------------------------------------

def recommend_hotels(city, budget, limit=DEFAULT_LIMIT):
    """Top hotels in `city` at or under `budget`, best-rated first.

    Returns a list of Hotel instances (possibly empty when the city has
    no hotels at all).
    """

    budget = _safe_number(budget, 0)

    in_city = Hotel.objects.filter(_city_filter(city))

    if not in_city.exists():
        return []

    affordable = in_city.filter(price__lte=budget)

    # Old behaviour: no hotel within budget -> show the city's best anyway,
    # so the user gets something actionable instead of a blank page.
    chosen = affordable if affordable.exists() else in_city

    return list(chosen.order_by("-rating", "price")[:limit])


def hotel_cities():
    return sorted(
        Hotel.objects.values_list("city", flat=True).distinct(),
        key=str.lower,
    )


# ---------------------------------------------------------------------
# RESTAURANTS
# ---------------------------------------------------------------------

def recommend_restaurants(city, budget, limit=DEFAULT_LIMIT):
    """Top restaurants in `city` at or under `budget` (cost for two)."""

    budget = _safe_number(budget, 0)

    in_city = Restaurant.objects.filter(_city_filter(city))

    if not in_city.exists():
        return []

    affordable = in_city.filter(price__lte=budget)
    chosen = affordable if affordable.exists() else in_city

    return list(chosen.order_by("-rating", "price")[:limit])


def restaurant_cities():
    return sorted(
        Restaurant.objects.values_list("city", flat=True).distinct(),
        key=str.lower,
    )


# ---------------------------------------------------------------------
# TOURIST PLACES
# ---------------------------------------------------------------------

def recommend_places(city, limit=None, itinerary_only=False):
    """Tourist places in `city`, best-rated first.

    itinerary_only=True restricts to rows that carry best_time/duration
    (the places.csv rows), which is what the day-by-day planner needs.
    """

    query = TouristPlace.objects.filter(_city_filter(city))

    if itinerary_only:
        with_timing = query.exclude(best_time="")
        if with_timing.exists():
            query = with_timing

    query = query.order_by("-rating", "name")

    # Drop duplicates by name -- places.csv and places_to_visit.csv
    # overlap (e.g. "Ramkund" appears in both).
    seen = set()
    unique = []

    for place in query:
        key = place.name.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(place)

        if limit and len(unique) >= limit:
            break

    return unique


def place_cities():
    return sorted(
        TouristPlace.objects.values_list("city", flat=True).distinct(),
        key=str.lower,
    )


# ---------------------------------------------------------------------
# EMERGENCY SERVICES
# ---------------------------------------------------------------------

# National numbers. These are published emergency numbers for India, not
# dataset rows -- shown alongside the dataset results, never instead of
# them.
NATIONAL_NUMBERS = [
    ("Police", "100"),
    ("Ambulance", "108"),
    ("Fire", "101"),
    ("Women helpline", "1091"),
    ("Disaster management", "1077"),
]


def get_emergency_services(city, service_type=None):
    """Every emergency service the dataset has for this city."""

    query = EmergencyService.objects.filter(_city_filter(city))

    if service_type:
        query = query.filter(service_type__iexact=str(service_type).strip())

    return list(query.order_by("service_type", "name"))


def emergency_cities():
    return sorted(
        EmergencyService.objects.values_list("city", flat=True).distinct(),
        key=str.lower,
    )


def emergency_types(city=None):
    query = EmergencyService.objects.all()

    if city:
        query = query.filter(_city_filter(city))

    return sorted(
        t for t in query.values_list("service_type", flat=True).distinct() if t
    )
