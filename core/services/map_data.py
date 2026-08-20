"""
Turns database rows into map markers.

The Leaflet page fetches /map/api/data/ and plots the project's own
hotels, restaurants, tourist places and emergency services alongside the
live OpenStreetMap results.

Coordinate resolution, in order:
  1. the row's own latitude/longitude, if the importer or the geocoder
     filled them in
  2. the PlaceCoordinate lookup, matched on name then on address
  3. the city centre (a PlaceCoordinate named "CITY:<name>"), flagged as
     approximate so the popup can say so

Rows that resolve to nothing are skipped -- a marker in the wrong place
is worse than no marker.
"""

from core.models import (
    EmergencyService,
    Hotel,
    PlaceCoordinate,
    Restaurant,
    TouristPlace,
)

# ~40 m per step. Markers that land on the same fallback point get spread
# over a small grid so they don't stack invisibly.
SPREAD_STEP = 0.00040
SPREAD_WIDTH = 7


def _norm(text):
    text = str(text or "").strip().lower()

    for char in ",.'\"()-/&":
        text = text.replace(char, " ")

    return " ".join(text.split())


_lookup_cache = None


def coordinate_lookup(refresh=False):
    """{normalised name: (lat, lng)}"""

    global _lookup_cache

    if _lookup_cache is not None and not refresh:
        return _lookup_cache

    _lookup_cache = {
        _norm(p.name): (p.latitude, p.longitude)
        for p in PlaceCoordinate.objects.all()
    }

    return _lookup_cache


def clear_cache():
    global _lookup_cache
    _lookup_cache = None


def find_coordinates(*candidates):
    """Exact name match first, then a containment match so
    'Hotel Panchavati Yatri, Panchavati' resolves via 'Panchavati'."""

    lookup = coordinate_lookup()

    for candidate in candidates:
        key = _norm(candidate)
        if key and key in lookup:
            return lookup[key]

    for candidate in candidates:
        key = _norm(candidate)
        if not key:
            continue

        for name, point in lookup.items():
            if len(name) > 5 and (name in key or key in name):
                return point

    return None


def city_centre(city):
    return coordinate_lookup().get(_norm(f"CITY:{city}"))


def _resolve(row, *name_candidates):
    """(lat, lng, is_exact) or None."""

    if row.latitude is not None and row.longitude is not None:
        return row.latitude, row.longitude, not row.coords_are_approximate

    point = find_coordinates(*name_candidates)
    if point:
        return point[0], point[1], True

    point = city_centre(row.city)
    if point:
        return point[0], point[1], False

    return None


def build_markers(category=None, city=None):
    """List of marker dicts ready for Leaflet."""

    markers = []

    def add(row, cat, resolved, detail, rating="", contact=""):
        lat, lng, exact = resolved
        markers.append({
            "id": row.pk,
            "category": cat,
            "name": row.name,
            "city": row.city,
            "lat": lat,
            "lng": lng,
            "rating": str(rating or ""),
            "detail": detail,
            "address": getattr(row, "address", "") or getattr(row, "location", ""),
            "contact": contact or "",
            "_exact": exact,
        })

    wanted = (category or "").strip().lower()

    # ---- tourist places ----
    if wanted in ("", "place"):
        query = TouristPlace.objects.all()
        if city:
            query = query.filter(city__iexact=city)

        for place in query:
            resolved = _resolve(place, place.name, place.address)
            if not resolved:
                continue

            detail = " · ".join(
                part
                for part in [
                    place.place_type,
                    f"Entry {place.entry_fee}" if place.entry_fee else "",
                    place.timing or place.best_time,
                    place.duration,
                ]
                if part
            )
            add(place, "place", resolved, detail, place.rating)

    # ---- hotels ----
    if wanted in ("", "hotel"):
        query = Hotel.objects.all()
        if city:
            query = query.filter(city__iexact=city)

        for hotel in query:
            resolved = _resolve(hotel, hotel.name, hotel.location)
            if not resolved:
                continue

            detail = (
                f"{hotel.hotel_type} · Rs.{hotel.price}/night · "
                f"Parking: {hotel.parking} · WiFi: {hotel.wifi}"
            )
            add(hotel, "hotel", resolved, detail, hotel.rating, hotel.contact)

    # ---- restaurants ----
    if wanted in ("", "restaurant"):
        query = Restaurant.objects.all()
        if city:
            query = query.filter(city__iexact=city)

        for restaurant in query:
            resolved = _resolve(
                restaurant, restaurant.name, restaurant.location, restaurant.address
            )
            if not resolved:
                continue

            detail = f"{restaurant.cuisine} · approx Rs.{restaurant.price} for two"
            add(
                restaurant, "restaurant", resolved, detail,
                restaurant.rating, restaurant.contact,
            )

    # ---- emergency ----
    if wanted in ("", "emergency"):
        query = EmergencyService.objects.all()
        if city:
            query = query.filter(city__iexact=city)

        for service in query:
            resolved = _resolve(service, service.name, service.address)
            if not resolved:
                continue

            add(
                service, "emergency", resolved, service.service_type,
                "", service.contact,
            )

    # ---- spread co-located markers ----
    seen = {}

    for marker in markers:
        key = (round(marker["lat"], 5), round(marker["lng"], 5))
        count = seen.get(key, 0)

        if count:
            marker["lat"] += SPREAD_STEP * ((count % SPREAD_WIDTH) - 3)
            marker["lng"] += SPREAD_STEP * ((count // SPREAD_WIDTH) - 3)

        marker["approx"] = (not marker.pop("_exact", True)) or count > 0
        seen[key] = count + 1

    return markers


def stats():
    markers = build_markers()

    counts = {}
    for marker in markers:
        counts[marker["category"]] = counts.get(marker["category"], 0) + 1

    return {
        "total": len(markers),
        "by_category": counts,
        "coordinates_known": PlaceCoordinate.objects.count(),
    }
