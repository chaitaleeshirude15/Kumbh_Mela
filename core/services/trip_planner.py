"""
AI trip planner.

Migrated from ai/trip_planner.py. Same cost model and same day-by-day
itinerary logic as the Flask version, with two changes:

  - it reads recommendations through the ORM services rather than pandas
  - it returns a saved TripPlan row instead of a throwaway dict, so every
    generated plan lands in the database and can be revisited later

Cost model (unchanged from the original):
    travel = route cost per person x people   (falls back to 1000/person)
    hotel  = 1500 per night x days
    food   = 500 per person per day
"""

from datetime import datetime, timedelta

from core.models import TripPlan
from core.services.recommendations import recommend_hotels, recommend_places, recommend_restaurants
from core.services.travel import estimate_cost

# Per-night hotel allowance used when costing the trip. Kept as a module
# constant so it's changeable in one place.
HOTEL_RATE_PER_NIGHT = 1500
FOOD_RATE_PER_PERSON_PER_DAY = 500
FALLBACK_TRAVEL_COST_PER_PERSON = 1000

RESTAURANT_BUDGET = 500  # "cost for two" ceiling used when picking a restaurant

AI_SUGGESTION = (
    "Book hotels early, visit tourist places during their recommended "
    "time, keep some extra budget for local transport and shopping, and "
    "keep one flexible day for local exploration."
)


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()

    if hasattr(value, "year") and not isinstance(value, str):
        return value

    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value), fmt).date()
        except (ValueError, TypeError):
            continue

    return None


def calculate_days(start_date, end_date):
    start = _parse_date(start_date)
    end = _parse_date(end_date)

    if not start or not end:
        return 1, start, end

    days = (end - start).days + 1

    return max(days, 1), start, end


def build_itinerary(places, days, start_date, destination):
    """One entry per day. Real tourist places fill the early days; any
    remaining days get sensible filler, exactly as the Flask version did."""

    itinerary = []
    place_count = len(places)

    for index in range(days):
        if start_date:
            date_label = (start_date + timedelta(days=index)).strftime("%d-%m-%Y")
        else:
            date_label = f"Day {index + 1}"

        if index < place_count:
            place = places[index]

            itinerary.append({
                "day": index + 1,
                "date": date_label,
                "place": place.name or destination,
                "best_time": place.best_time or "Morning",
                "rating": place.rating or "N/A",
                "duration": place.duration or "2 Hours",
            })
            continue

        # --- filler days ---
        if index == place_count:
            name, best_time, duration = (
                "Local Exploration & Shopping", "Evening", "4 Hours"
            )
        elif index == days - 1:
            name, best_time, duration = (
                "Relaxation / Return Journey", "Morning", "3 Hours"
            )
        else:
            name, best_time, duration = (
                "Free Day / Local Exploration", "Flexible", "Full Day"
            )

        itinerary.append({
            "day": index + 1,
            "date": date_label,
            "place": name,
            "best_time": best_time,
            "rating": "N/A",
            "duration": duration,
        })

    return itinerary


def plan_trip(source, destination, budget, people, transport,
              start_date, end_date, user=None, session_key=""):
    """Generate a plan and persist it. Returns the saved TripPlan."""

    budget = int(budget or 0)
    people = max(int(people or 1), 1)

    days, start, end = calculate_days(start_date, end_date)

    # ---- route ----
    route = estimate_cost(source, destination, transport)

    distance = route.distance_km if route else None
    travel_time = route.duration_text if route else ""
    per_person_cost = route.cost if route else 0

    # ---- travel and food costs come first ----
    # They're fixed by the route and the group size, so whatever is left
    # is what's actually available for the hotel.
    travel_cost = per_person_cost * people
    if travel_cost <= 0:
        travel_cost = FALLBACK_TRAVEL_COST_PER_PERSON * people

    food_cost = FOOD_RATE_PER_PERSON_PER_DAY * people * days

    # ---- per-night hotel allowance ----
    # Passing the whole trip budget to recommend_hotels() would pick the
    # priciest hotel under that figure and blow the budget on night one
    # (a Rs.25,000 trip would book a Rs.9,800/night room). Divide what's
    # left across the nights instead.
    remaining_for_hotel = budget - travel_cost - food_cost
    nightly_allowance = max(remaining_for_hotel // days, 0) if days else 0

    # ---- recommendations ----
    places = recommend_places(destination, itinerary_only=True)
    hotels = recommend_hotels(destination, nightly_allowance)
    restaurants = recommend_restaurants(destination, RESTAURANT_BUDGET)

    hotel = hotels[0] if hotels else None
    restaurant = restaurants[0] if restaurants else None

    hotel_cost = (hotel.price if hotel else HOTEL_RATE_PER_NIGHT) * days

    total_cost = travel_cost + hotel_cost + food_cost
    remaining = budget - total_cost

    status = TripPlan.BUDGET_OK if remaining >= 0 else TripPlan.BUDGET_OVER

    # ---- itinerary ----
    itinerary = build_itinerary(places, days, start, destination)

    # ---- persist ----
    plan = TripPlan.objects.create(
        user=user if (user and user.is_authenticated) else None,
        session_key="" if (user and user.is_authenticated) else (session_key or ""),
        source=source,
        destination=destination,
        budget=budget,
        people=people,
        transport=transport or "",
        start_date=start,
        end_date=end,
        days=days,
        distance_km=distance,
        travel_time=travel_time,
        travel_cost=travel_cost,
        hotel_cost=hotel_cost,
        food_cost=food_cost,
        total_cost=total_cost,
        remaining_budget=remaining,
        budget_status=status,
        recommended_hotel=hotel,
        recommended_restaurant=restaurant,
        itinerary=itinerary,
        ai_suggestion=AI_SUGGESTION,
    )

    if places:
        plan.selected_places.set(places[:20])

    return plan
