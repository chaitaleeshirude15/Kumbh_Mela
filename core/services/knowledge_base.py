"""
Grounds the chatbot in the project's own data.

Without this the chatbot is a bare LLM call: it will happily invent hotel
prices and hospital phone numbers. This module works out what a question
is about, pulls the matching rows out of the database, and hands them to
the chatbot service to inject into the prompt.

It also supplies a dataset-only answer used when the AI provider is
unreachable, so the widget degrades instead of dying.

Note this is retrieval, NOT a canned-response system. It never answers on
its own when Groq is available -- it only supplies facts for the real
model to write from.
"""

from core.models import (
    EmergencyService,
    Hotel,
    Restaurant,
    TouristPlace,
    TravelRoute,
)
from core.services.recommendations import NATIONAL_NUMBERS, _city_filter

MAX_ROWS = 8


# ---------------------------------------------------------------------
# Intent and city detection
# ---------------------------------------------------------------------

INTENT_KEYWORDS = {
    "hotel": [
        "hotel", "stay", "room", "lodge", "accommodation", "dharamshala",
        "resort", "hotal", "rehna", "thehar", "raat", "booking", "rahne",
    ],
    "restaurant": [
        "restaurant", "food", "eat", "khana", "bhojan", "meal", "dinner",
        "lunch", "breakfast", "thali", "cafe", "dhaba", "cuisine", "veg",
        "jeva", "nashta",
    ],
    "place": [
        "place", "visit", "temple", "mandir", "ghat", "kund", "sightseeing",
        "tourist", "attraction", "darshan", "ghum", "dekhne", "jagah",
        "trimbakeshwar", "ramkund", "kalaram", "panchavati", "sangam",
        "mahakaleshwar", "har ki pauri",
    ],
    "emergency": [
        "emergency", "hospital", "police", "ambulance", "doctor", "medical",
        "fire", "safety", "madad", "chikitsa", "clinic", "chowki", "helpline",
    ],
    "travel": [
        "travel", "cost", "fare", "distance", "bus", "train", "flight",
        "car", "taxi", "route", "reach", "kaise", "kitna", "ticket",
        "transport", "pahuch", "pohoch",
    ],
}


def known_cities():
    cities = set()

    for model, field in [
        (Hotel, "city"),
        (Restaurant, "city"),
        (TouristPlace, "city"),
        (EmergencyService, "city"),
        (TravelRoute, "source"),
        (TravelRoute, "destination"),
    ]:
        cities.update(
            c.strip() for c in model.objects.values_list(field, flat=True) if c
        )

    return sorted(cities, key=len, reverse=True)


def detect_city(message):
    """First dataset city named in the message. Longest name first so
    'Nashik Road' wins over 'Nashik'."""

    text = str(message or "").lower()

    for city in known_cities():
        if city.lower() in text:
            return city

    return None


def detect_intents(message):
    text = str(message or "").lower()

    return [
        intent
        for intent, words in INTENT_KEYWORDS.items()
        if any(word in text for word in words)
    ]


def detect_budget(message):
    import re

    numbers = re.findall(r"\d{3,6}", str(message or "").replace(",", ""))

    return max((int(n) for n in numbers), default=None)


# ---------------------------------------------------------------------
# Fact blocks
# ---------------------------------------------------------------------

def _hotels_block(city, budget):
    query = Hotel.objects.filter(_city_filter(city)) if city else Hotel.objects.all()

    if budget:
        within = query.filter(price__lte=budget)
        if within.exists():
            query = within

    rows = query.order_by("-rating")[:MAX_ROWS]

    if not rows:
        return ""

    lines = [
        f"- {h.name} ({h.hotel_type}) | Rs.{h.price}/night | rating {h.rating} "
        f"| {h.location} | parking: {h.parking} | wifi: {h.wifi} | {h.contact}"
        for h in rows
    ]

    return "HOTELS:\n" + "\n".join(lines)


def _restaurants_block(city):
    query = (
        Restaurant.objects.filter(_city_filter(city))
        if city
        else Restaurant.objects.all()
    )

    rows = query.order_by("-rating")[:MAX_ROWS]

    if not rows:
        return ""

    lines = [
        f"- {r.name} | {r.cuisine} | approx Rs.{r.price} for two "
        f"| rating {r.rating} | {r.location} | {r.contact}"
        for r in rows
    ]

    return "RESTAURANTS:\n" + "\n".join(lines)


def _places_block(city):
    query = (
        TouristPlace.objects.filter(_city_filter(city))
        if city
        else TouristPlace.objects.all()
    )

    rows = query.order_by("-rating")[: MAX_ROWS + 2]

    if not rows:
        return ""

    lines = []
    for p in rows:
        detail = " | ".join(
            part
            for part in [
                p.place_type,
                f"rating {p.rating}" if p.rating else "",
                f"entry {p.entry_fee}" if p.entry_fee else "",
                f"timing {p.timing}" if p.timing else "",
                f"best time {p.best_time}" if p.best_time else "",
                f"duration {p.duration}" if p.duration else "",
            ]
            if part
        )
        lines.append(f"- {p.name} | {detail}")

    return "PLACES TO VISIT:\n" + "\n".join(lines)


def _emergency_block(city):
    query = (
        EmergencyService.objects.filter(_city_filter(city))
        if city
        else EmergencyService.objects.none()
    )

    rows = query.order_by("service_type")[: MAX_ROWS + 2]

    national = "National numbers: " + ", ".join(
        f"{label} {number}" for label, number in NATIONAL_NUMBERS
    )

    if not rows:
        return "EMERGENCY SERVICES:\n" + national

    lines = [
        f"- {e.name} ({e.service_type}) | {e.address} | {e.contact}" for e in rows
    ]

    return "EMERGENCY SERVICES:\n" + "\n".join(lines) + "\n" + national


def _travel_block(message, city):
    text = str(message or "").lower()

    mentioned = [c for c in known_cities() if c.lower() in text]

    rows = TravelRoute.objects.none()

    if len(mentioned) >= 2:
        first, second = mentioned[0], mentioned[1]
        rows = TravelRoute.objects.filter(
            source__iexact=first, destination__iexact=second
        )
        if not rows.exists():
            rows = TravelRoute.objects.filter(
                source__iexact=second, destination__iexact=first
            )
    elif city:
        rows = TravelRoute.objects.filter(destination__iexact=city)

    rows = rows.order_by("cost")[:MAX_ROWS]

    if not rows:
        return ""

    lines = [
        f"- {r.source} to {r.destination} by {r.transport} | {r.distance_km} km "
        f"| {r.duration_text} | Rs.{r.cost} per person"
        for r in rows
    ]

    return "TRAVEL COST OPTIONS:\n" + "\n".join(lines)


# ---------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------

def build_context(message):
    """Facts relevant to this message, or '' when the question doesn't
    touch the datasets at all."""

    intents = detect_intents(message)

    if not intents:
        return ""

    city = detect_city(message)
    budget = detect_budget(message)

    builders = {
        "hotel": lambda: _hotels_block(city, budget),
        "restaurant": lambda: _restaurants_block(city),
        "place": lambda: _places_block(city),
        "emergency": lambda: _emergency_block(city),
        "travel": lambda: _travel_block(message, city),
    }

    blocks = [builders[intent]() for intent in intents if intent in builders]
    blocks = [b for b in blocks if b]

    if not blocks:
        return ""

    header = (
        "VERIFIED PROJECT DATA"
        + (f" (city: {city})" if city else "")
        + " -- use these exact names, prices and phone numbers. "
          "Do not invent any others:\n\n"
    )

    return header + "\n\n".join(blocks)


def offline_answer(message):
    """Dataset-only reply for when the AI provider is unreachable.
    Returns None if the datasets can't answer the question."""

    context = build_context(message)

    if not context:
        return None

    body = context.split("\n\n", 1)[-1]

    return (
        "The AI service is unreachable right now, so here is the "
        "information straight from the Kumbh Mela database:\n\n"
        + body
    )
