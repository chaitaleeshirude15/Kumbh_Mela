"""
Views for the Kumbh Mela travel assistant.

Every Flask route from the old ai_model/app.py has an equivalent here:

    Flask                    Django
    ---------------------    ------------------------------------
    /                        home
    /hotel                   hotel_search
    /restaurant              restaurant_search
    /places                  places_search
    /emergency               emergency_search
    /travel                  travel_cost
    /trip                    trip_planner
    /api/chatbot             chatbot_api
    /maps                    map_page
    /api/map-data            map_data_api
    /cities                  cities_api
    /api/health              health_api

Views stay thin: they validate input with a form, call a service in
core/services/, write what happened to the database, and render.
"""

import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.forms import (
    ContactForm,
    CitySearchForm,
    FeedbackForm,
    FeedbackForm as _FeedbackForm,  # noqa: F401  (kept for clarity)
    HotelSearchForm,
    LoginForm,
    RegisterForm,
    RestaurantSearchForm,
    SavePlaceForm,
    TravelCostForm,
    TripPlannerForm,
)
from core.models import (
    ChatConversation,
    ChatMessage,
    EmergencyService,
    Feedback,
    Hotel,
    Restaurant,
    SavedPlace,
    TouristPlace,
    TripPlan,
)
from core.services import chatbot as chatbot_service
from core.services import map_data as map_service
from core.services import travel as travel_service
from core.services.recommendations import (
    NATIONAL_NUMBERS,
    emergency_cities,
    get_emergency_services,
    hotel_cities,
    place_cities,
    recommend_hotels,
    recommend_places,
    recommend_restaurants,
    restaurant_cities,
)
from core.services.trip_planner import plan_trip
from core.utils import get_session_key, log_search, owned_trips


# =====================================================================
# STATIC PAGES
# =====================================================================

def home(request):
    """Landing page. Numbers come from the database so they stay honest
    as the datasets grow."""

    context = {
        "hotel_count": Hotel.objects.count(),
        "restaurant_count": Restaurant.objects.count(),
        "place_count": TouristPlace.objects.count(),
        "emergency_count": EmergencyService.objects.count(),
        "trip_count": TripPlan.objects.count(),
        "top_places": TouristPlace.objects.order_by("-rating")[:6],
        "average_rating": Feedback.objects.aggregate(v=Avg("rating"))["v"],
    }

    return render(request, "home.html", context)


def about(request):
    return render(request, "about.html")


# =====================================================================
# AUTHENTICATION
# =====================================================================

def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request, f"Welcome, {user.username}! Your account is ready."
            )
            return redirect("home")

        messages.error(request, "Please fix the errors below.")
    else:
        form = RegisterForm()

    return render(request, "auth/register.html", {"form": form})


def user_login(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = LoginForm(request, data=request.POST)

        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, f"Welcome back, {form.get_user().username}!")

            return redirect(request.GET.get("next") or "home")

        messages.error(request, "Invalid username or password.")
    else:
        form = LoginForm()

    return render(request, "auth/login.html", {"form": form})


def user_logout(request):
    logout(request)
    messages.info(request, "You have been logged out.")

    return redirect("home")


@login_required
def profile(request):
    trips = TripPlan.objects.filter(user=request.user)

    context = {
        "trips": trips[:10],
        "trip_count": trips.count(),
        "saved_count": request.user.saved_places.count(),
        "saved_places": request.user.saved_places.all()[:10],
        "conversation_count": request.user.conversations.count(),
    }

    return render(request, "auth/profile.html", context)


# =====================================================================
# HOTELS
# =====================================================================

def hotel_search(request):
    cities = hotel_cities()

    if request.method == "POST":
        form = HotelSearchForm(request.POST, cities=cities)

        if form.is_valid():
            city = form.cleaned_data["city"]
            budget = form.cleaned_data["budget"]

            hotels = recommend_hotels(city, budget)

            log_search(
                request, "hotel", city=city, budget=budget,
                results_count=len(hotels),
            )

            # over_budget: the city had nothing under the stated budget,
            # so these are the best available instead.
            over_budget = bool(hotels) and all(h.price > budget for h in hotels)

            return render(request, "hotel_result.html", {
                "hotels": hotels,
                "city": city,
                "budget": budget,
                "over_budget": over_budget,
            })

        messages.error(request, "Please choose a city and enter a valid budget.")
    else:
        form = HotelSearchForm(cities=cities)

    return render(request, "hotel.html", {"form": form, "cities": cities})


# =====================================================================
# RESTAURANTS
# =====================================================================

def restaurant_search(request):
    cities = restaurant_cities()

    if request.method == "POST":
        form = RestaurantSearchForm(request.POST, cities=cities)

        if form.is_valid():
            city = form.cleaned_data["city"]
            budget = form.cleaned_data["budget"]

            restaurants = recommend_restaurants(city, budget)

            log_search(
                request, "restaurant", city=city, budget=budget,
                results_count=len(restaurants),
            )

            over_budget = bool(restaurants) and all(
                r.price > budget for r in restaurants
            )

            return render(request, "restaurant_result.html", {
                "restaurants": restaurants,
                "city": city,
                "budget": budget,
                "over_budget": over_budget,
            })

        messages.error(request, "Please choose a city and enter a valid budget.")
    else:
        form = RestaurantSearchForm(cities=cities)

    return render(request, "restaurant.html", {"form": form, "cities": cities})


# =====================================================================
# TOURIST PLACES
# =====================================================================

def places_search(request):
    cities = place_cities()

    if request.method == "POST":
        form = CitySearchForm(request.POST, cities=cities)

        if form.is_valid():
            city = form.cleaned_data["city"]
            places = recommend_places(city)

            log_search(request, "place", city=city, results_count=len(places))

            return render(request, "places_result.html", {
                "places": places, "city": city,
            })

        messages.error(request, "Please choose a city.")
    else:
        form = CitySearchForm(cities=cities)

    return render(request, "places.html", {"form": form, "cities": cities})


# =====================================================================
# EMERGENCY SERVICES
# =====================================================================

def emergency_search(request):
    cities = emergency_cities()

    if request.method == "POST":
        form = CitySearchForm(request.POST, cities=cities)

        if form.is_valid():
            city = form.cleaned_data["city"]
            services = get_emergency_services(city)

            log_search(
                request, "emergency", city=city, results_count=len(services),
            )

            grouped = {}
            for service in services:
                grouped.setdefault(service.service_type or "Other", []).append(service)

            return render(request, "emergency_result.html", {
                "services": services,
                "grouped": grouped.items(),
                "city": city,
                "national_numbers": NATIONAL_NUMBERS,
            })

        messages.error(request, "Please choose a city.")
    else:
        form = CitySearchForm(cities=cities)

    return render(request, "emergency.html", {
        "form": form,
        "cities": cities,
        "national_numbers": NATIONAL_NUMBERS,
    })


# =====================================================================
# TRAVEL COST
# =====================================================================

def travel_cost(request):
    cities = travel_service.travel_cities()
    destinations = travel_service.destination_cities()
    transports = travel_service.transport_options()

    if request.method == "POST":
        form = TravelCostForm(
            request.POST, cities=cities, destinations=destinations,
            transports=transports,
        )

        if form.is_valid():
            source = form.cleaned_data["source"]
            destination = form.cleaned_data["destination"]
            transport = form.cleaned_data["transport"]

            selected = travel_service.estimate_cost(source, destination, transport)
            routes = travel_service.all_routes(source, destination)

            log_search(
                request, "travel", source=source, destination=destination,
                transport=transport, results_count=len(routes),
            )

            return render(request, "travel_result.html", {
                "travel": selected,
                "cheapest": travel_service.cheapest_route(source, destination),
                "fastest": travel_service.fastest_route(source, destination),
                "routes": routes,
                "source": source,
                "destination": destination,
                "transport": transport,
            })

        for error in form.non_field_errors():
            messages.error(request, error)
    else:
        form = TravelCostForm(
            cities=cities, destinations=destinations, transports=transports,
        )

    return render(request, "travel.html", {
        "form": form, "cities": cities, "destinations": destinations,
        "transports": transports,
    })


# =====================================================================
# TRIP PLANNER
# =====================================================================

def trip_planner(request):
    cities = travel_service.travel_cities()
    destinations = travel_service.destination_cities()
    transports = travel_service.transport_options()

    if request.method == "POST":
        form = TripPlannerForm(
            request.POST, cities=cities, destinations=destinations,
            transports=transports,
        )

        if form.is_valid():
            data = form.cleaned_data

            plan = plan_trip(
                source=data["source"],
                destination=data["destination"],
                budget=data["budget"],
                people=data["people"],
                transport=data["transport"],
                start_date=data["start_date"],
                end_date=data["end_date"],
                user=request.user,
                session_key=get_session_key(request),
            )

            return redirect("trip_detail", pk=plan.pk)

        for error in form.non_field_errors():
            messages.error(request, error)
        if form.errors and not form.non_field_errors():
            messages.error(request, "Please check the highlighted fields.")
    else:
        form = TripPlannerForm(
            cities=cities, destinations=destinations, transports=transports,
        )

    return render(request, "trip_planner.html", {
        "form": form, "cities": cities, "destinations": destinations,
        "transports": transports,
    })


def trip_detail(request, pk):
    """A generated plan. Visible to its owner (or to the anonymous
    session that created it); admins can see any."""

    plan = get_object_or_404(TripPlan, pk=pk)

    is_owner = (
        (plan.user and plan.user == request.user)
        or (not plan.user and plan.session_key == get_session_key(request))
        or request.user.is_staff
    )

    if not is_owner:
        messages.error(request, "That trip plan belongs to another user.")
        return redirect("trip_planner")

    return render(request, "trip_result.html", {"trip": plan, "is_owner": True})


def my_trips(request):
    trips = owned_trips(request).select_related(
        "recommended_hotel", "recommended_restaurant"
    )

    return render(request, "my_trips.html", {
        "trips": trips,
        "saved_count": trips.filter(is_saved=True).count(),
    })


@require_POST
def save_trip(request, pk):
    plan = get_object_or_404(TripPlan, pk=pk)

    is_owner = (
        (plan.user and plan.user == request.user)
        or (not plan.user and plan.session_key == get_session_key(request))
    )

    if not is_owner:
        messages.error(request, "That trip plan belongs to another user.")
        return redirect("my_trips")

    plan.is_saved = not plan.is_saved
    plan.save(update_fields=["is_saved"])

    messages.success(
        request, "Trip saved." if plan.is_saved else "Trip removed from saved."
    )

    return redirect(request.POST.get("next") or "my_trips")


@require_POST
def delete_trip(request, pk):
    plan = get_object_or_404(TripPlan, pk=pk)

    is_owner = (
        (plan.user and plan.user == request.user)
        or (not plan.user and plan.session_key == get_session_key(request))
    )

    if not is_owner:
        messages.error(request, "That trip plan belongs to another user.")
        return redirect("my_trips")

    plan.delete()
    messages.success(request, "Trip deleted.")

    return redirect("my_trips")


# =====================================================================
# CONTACT AND FEEDBACK
# =====================================================================

def contact(request):
    if request.method == "POST":
        form = ContactForm(request.POST)

        if form.is_valid():
            message = form.save(commit=False)

            if request.user.is_authenticated:
                message.user = request.user

            message.save()

            messages.success(
                request,
                "Thank you. Your message has been received and we will reply soon.",
            )

            return redirect("contact")

        messages.error(request, "Please fix the errors below and try again.")
    else:
        initial = {}

        if request.user.is_authenticated:
            initial = {
                "name": request.user.get_full_name() or request.user.username,
                "email": request.user.email,
            }

        form = ContactForm(initial=initial)

    return render(request, "contact.html", {"form": form})


def feedback(request):
    if request.method == "POST":
        form = FeedbackForm(request.POST)

        if form.is_valid():
            entry = form.save(commit=False)

            if request.user.is_authenticated:
                entry.user = request.user
                if not entry.name:
                    entry.name = request.user.username

            entry.save()

            messages.success(request, "Thank you for your feedback!")

            return redirect("feedback")

        messages.error(request, "Please fix the errors below and try again.")
    else:
        initial = {}

        if request.user.is_authenticated:
            initial = {"name": request.user.username, "email": request.user.email}

        form = FeedbackForm(initial=initial)

    recent = Feedback.objects.all()[:6]
    summary = Feedback.objects.aggregate(average=Avg("rating"), total=Count("id"))

    return render(request, "feedback.html", {
        "form": form,
        "recent_feedback": recent,
        "average_rating": summary["average"],
        "feedback_count": summary["total"],
    })


# =====================================================================
# MAP
# =====================================================================

def map_page(request):
    return render(request, "map.html", {
        "default_lat": settings.MAP_DEFAULT_LAT,
        "default_lng": settings.MAP_DEFAULT_LNG,
    })


def map_data_api(request):
    """Markers built from the database, consumed by the Leaflet page."""

    category = request.GET.get("category")
    city = request.GET.get("city")

    markers = map_service.build_markers(category=category, city=city)

    return JsonResponse({
        "success": True, "count": len(markers), "markers": markers,
    })


@require_POST
@login_required
def save_place_api(request):
    """Bookmark a location from the map."""

    try:
        payload = json.loads(request.body.decode() or "{}")
    except json.JSONDecodeError:
        payload = request.POST

    form = SavePlaceForm(payload)

    if not form.is_valid():
        return JsonResponse(
            {"success": False, "errors": form.errors}, status=400
        )

    data = form.cleaned_data

    place, created = SavedPlace.objects.update_or_create(
        user=request.user,
        name=data["name"],
        kind=data.get("kind") or "custom",
        defaults={
            "city": data.get("city") or "",
            "address": data.get("address") or "",
            "contact": data.get("contact") or "",
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "note": data.get("note") or "",
        },
    )

    return JsonResponse({
        "success": True,
        "created": created,
        "id": place.pk,
        "message": "Saved to your places." if created else "Updated.",
    })


@login_required
def saved_places(request):
    return render(request, "saved_places.html", {
        "places": request.user.saved_places.all(),
    })


@require_POST
@login_required
def delete_saved_place(request, pk):
    place = get_object_or_404(SavedPlace, pk=pk, user=request.user)
    place.delete()

    messages.success(request, "Removed from your saved places.")

    return redirect("saved_places")


# =====================================================================
# CHATBOT
# =====================================================================

def _get_conversation(request, create=True):
    """The visitor's active conversation, keyed by user or session."""

    if request.user.is_authenticated:
        conversation = ChatConversation.objects.filter(
            user=request.user, is_active=True
        ).first()

        if conversation or not create:
            return conversation

        return ChatConversation.objects.create(user=request.user)

    key = get_session_key(request)

    conversation = ChatConversation.objects.filter(
        session_key=key, user__isnull=True, is_active=True
    ).first()

    if conversation or not create:
        return conversation

    return ChatConversation.objects.create(session_key=key)


@require_POST
def chatbot_api(request):
    """
    POST /chatbot/api/  {"message": "..."}

    Calls Groq server-side (the key never reaches the browser), stores
    both sides of the exchange, and returns JSON.
    """

    try:
        payload = json.loads(request.body.decode() or "{}")
    except json.JSONDecodeError:
        payload = {}

    message = str(payload.get("message") or "").strip()

    if not message:
        return JsonResponse(
            {"success": False, "error": "Please enter a message."}, status=400
        )

    if len(message) > 2000:
        return JsonResponse(
            {"success": False, "error": "That message is too long."}, status=400
        )

    conversation = _get_conversation(request)

    # Server-side history -- the browser doesn't get to dictate it.
    history = [
        {"role": m.role, "content": m.content}
        for m in conversation.messages.order_by("created_at")[:40]
    ]

    ChatMessage.objects.create(
        conversation=conversation, role="user", content=message
    )

    try:
        answer, used_ai = chatbot_service.ask(message, history)

    except chatbot_service.ChatbotUnavailable:
        return JsonResponse({
            "success": False,
            "error": "The chatbot is temporarily unavailable. Please try again shortly.",
        }, status=503)

    except Exception:
        return JsonResponse({
            "success": False,
            "error": "Something went wrong. Please try again.",
        }, status=500)

    ChatMessage.objects.create(
        conversation=conversation, role="assistant",
        content=answer, used_ai=used_ai,
    )

    conversation.last_message_at = timezone.now()
    conversation.save(update_fields=["last_message_at"])

    return JsonResponse({
        "success": True,
        "answer": answer,
        "used_ai": used_ai,
        "conversation_id": conversation.pk,
    })


def chatbot_history_api(request):
    """Lets the widget restore its conversation after a page reload."""

    conversation = _get_conversation(request, create=False)

    if not conversation:
        return JsonResponse({"success": True, "messages": []})

    return JsonResponse({
        "success": True,
        "conversation_id": conversation.pk,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "used_ai": m.used_ai,
            }
            for m in conversation.messages.order_by("created_at")
        ],
    })


@require_POST
def chatbot_clear_api(request):
    """Closes the current conversation. The transcript stays in the
    database for the admin; the widget simply starts fresh."""

    conversation = _get_conversation(request, create=False)

    if conversation:
        conversation.is_active = False
        conversation.save(update_fields=["is_active"])

    return JsonResponse({"success": True})


def chatbot_page(request):
    """Full-page chat, for anyone who'd rather not use the popup."""

    conversation = _get_conversation(request, create=False)

    return render(request, "chatbot.html", {
        "conversation": conversation,
        "history": conversation.messages.all() if conversation else [],
    })


# =====================================================================
# SMALL JSON APIS
# =====================================================================

def cities_api(request):
    return JsonResponse({"cities": travel_service.travel_cities()})


def health_api(request):
    """One URL that tells you whether everything is wired up."""

    return JsonResponse({
        "status": "ok",
        "database": {
            "hotels": Hotel.objects.count(),
            "restaurants": Restaurant.objects.count(),
            "tourist_places": TouristPlace.objects.count(),
            "emergency_services": EmergencyService.objects.count(),
            "travel_routes": travel_service.TravelRoute.objects.count(),
            "trip_plans": TripPlan.objects.count(),
            "feedback": Feedback.objects.count(),
            "chat_messages": ChatMessage.objects.count(),
        },
        "map": map_service.stats(),
        "chatbot": {
            "provider": "groq",
            "model": settings.GROQ_MODEL,
            "api_key_loaded": chatbot_service.is_configured(),
            "mode": "ai" if chatbot_service.is_configured() else "dataset-only fallback",
        },
        "map_provider": settings.MAP_PROVIDER,
    })


# =====================================================================
# ERROR HANDLERS
# =====================================================================

def handler404(request, exception):
    return render(request, "404.html", status=404)


def handler500(request):
    return render(request, "500.html", status=500)
