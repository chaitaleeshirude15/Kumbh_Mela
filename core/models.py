"""
Database models for the Kumbh Mela travel assistant.

Two groups of models live here:

1. REFERENCE DATA -- Hotel, Restaurant, TouristPlace, EmergencyService,
   TravelRoute, PlaceCoordinate. These mirror the CSV files in data/ and
   are loaded by `python manage.py import_datasets`. Once imported they
   become the live source for every recommendation, so staff can correct
   a phone number or add a hotel through Django Admin without editing a
   CSV by hand. The CSVs stay in the repo as the seed data.

2. USER ACTIVITY -- UserProfile, TripPlan, SearchLog, SavedPlace,
   ChatConversation, ChatMessage, ContactMessage, Feedback. Everything a
   user submits or generates is written here, not left in JavaScript or
   a template variable.
"""

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


# =====================================================================
# 1. REFERENCE DATA (seeded from data/*.csv)
# =====================================================================

class City(models.Model):
    """The four Kumbh Mela host cities, plus any source city that shows
    up in travel_cost.csv."""

    name = models.CharField(max_length=100, unique=True)
    is_kumbh_host = models.BooleanField(
        default=False,
        help_text="True for Nashik, Haridwar, Prayagraj and Ujjain.",
    )
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "Cities"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Hotel(models.Model):
    """Seeded from data/hotels.csv."""

    city = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=200)
    hotel_type = models.CharField(max_length=50, blank=True)
    price = models.IntegerField(help_text="Rupees per night")
    rating = models.FloatField(default=0)
    location = models.CharField(max_length=300, blank=True)
    parking = models.CharField(max_length=20, blank=True)
    wifi = models.CharField(max_length=20, blank=True)
    contact = models.CharField(max_length=100, blank=True)

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    coords_are_approximate = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "-rating"]
        indexes = [models.Index(fields=["city", "price"])]

    def __str__(self):
        return f"{self.name} ({self.city})"


class Restaurant(models.Model):
    """Seeded from data/restaurants.csv."""

    city = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True)
    price = models.IntegerField(help_text="Approximate cost for two")
    rating = models.FloatField(default=0)
    restaurant_type = models.CharField(max_length=50, blank=True)
    cuisine = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=300, blank=True)
    contact = models.CharField(max_length=100, blank=True)

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    coords_are_approximate = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "-rating"]
        indexes = [models.Index(fields=["city", "price"])]

    def __str__(self):
        return f"{self.name} ({self.city})"


class TouristPlace(models.Model):
    """Merged from data/places.csv and data/places_to_visit.csv.

    places.csv has best_time/duration (used by the itinerary builder);
    places_to_visit.csv has type/entry_fee/timing/address. Both are kept
    on one model, with `source_file` recording where the row came from.
    """

    city = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=200)
    place_type = models.CharField(max_length=80, blank=True)
    rating = models.FloatField(default=0)
    best_time = models.CharField(max_length=80, blank=True)
    duration = models.CharField(max_length=80, blank=True)
    entry_fee = models.CharField(max_length=80, blank=True)
    timing = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=300, blank=True)
    source_file = models.CharField(max_length=40, blank=True)

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    coords_are_approximate = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "-rating"]

    def __str__(self):
        return f"{self.name} ({self.city})"


class EmergencyService(models.Model):
    """Seeded from data/emergency.csv. Never invent rows here -- only
    what the dataset actually contains."""

    city = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=200)
    service_type = models.CharField(max_length=80, blank=True, db_index=True)
    address = models.CharField(max_length=300, blank=True)
    contact = models.CharField(max_length=100, blank=True)

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    coords_are_approximate = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "service_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.service_type}, {self.city})"


class TravelRoute(models.Model):
    """Seeded from data/travel_cost.csv -- one row per
    source/destination/transport combination."""

    source = models.CharField(max_length=100, db_index=True)
    destination = models.CharField(max_length=100, db_index=True)
    transport = models.CharField(max_length=40)
    distance_km = models.IntegerField(default=0)
    duration_text = models.CharField(max_length=80, blank=True)
    duration_minutes = models.IntegerField(default=0)
    cost = models.IntegerField(default=0, help_text="Rupees per person")

    class Meta:
        ordering = ["source", "destination", "cost"]
        indexes = [models.Index(fields=["source", "destination"])]

    def __str__(self):
        return f"{self.source} to {self.destination} by {self.transport}"


class PlaceCoordinate(models.Model):
    """Name to lat/lng lookup, seeded from data/place_coords.csv and
    extended by `manage.py geocode_places`. Used to place map markers
    for rows whose own coordinates are unknown."""

    name = models.CharField(max_length=200, unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    source = models.CharField(max_length=40, default="seed")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


# =====================================================================
# 2. USER ACTIVITY
# =====================================================================

class UserProfile(models.Model):
    """Extra fields on top of Django's built-in User. Created
    automatically by a signal in core/signals.py."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="profile"
    )
    phone = models.CharField(max_length=20, blank=True)
    home_city = models.CharField(max_length=100, blank=True)
    preferred_language = models.CharField(
        max_length=20,
        default="English",
        choices=[
            ("English", "English"),
            ("Hindi", "Hindi"),
            ("Marathi", "Marathi"),
        ],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profile of {self.user.username}"


class TripPlan(models.Model):
    """One generated trip plan. Every submission of the trip planner
    creates a row here, whether the visitor is logged in or not."""

    BUDGET_OK = "within"
    BUDGET_OVER = "exceeded"
    BUDGET_CHOICES = [
        (BUDGET_OK, "Within budget"),
        (BUDGET_OVER, "Budget exceeded"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="trip_plans",
    )
    session_key = models.CharField(
        max_length=60,
        blank=True,
        help_text="Set instead of user when the visitor is anonymous.",
    )

    # --- inputs ---
    source = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    budget = models.IntegerField()
    people = models.IntegerField(default=1)
    transport = models.CharField(max_length=40, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    days = models.IntegerField(default=1)

    # --- computed route ---
    distance_km = models.IntegerField(null=True, blank=True)
    travel_time = models.CharField(max_length=80, blank=True)

    # --- costs ---
    travel_cost = models.IntegerField(default=0)
    hotel_cost = models.IntegerField(default=0)
    food_cost = models.IntegerField(default=0)
    total_cost = models.IntegerField(default=0)
    remaining_budget = models.IntegerField(default=0)
    budget_status = models.CharField(
        max_length=20, choices=BUDGET_CHOICES, default=BUDGET_OK
    )

    # --- recommendations (FKs so admin can follow them) ---
    recommended_hotel = models.ForeignKey(
        Hotel, on_delete=models.SET_NULL, null=True, blank=True
    )
    recommended_restaurant = models.ForeignKey(
        Restaurant, on_delete=models.SET_NULL, null=True, blank=True
    )
    selected_places = models.ManyToManyField(TouristPlace, blank=True)

    # --- generated content ---
    itinerary = models.JSONField(
        default=list,
        blank=True,
        help_text="List of {day, date, place, best_time, rating, duration}.",
    )
    ai_suggestion = models.TextField(blank=True)

    is_saved = models.BooleanField(
        default=False,
        help_text="User explicitly clicked Save; unsaved plans are history only.",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.source} to {self.destination} ({self.created_at:%d-%m-%Y})"

    @property
    def owner_label(self):
        if self.user:
            return self.user.username
        return "Guest"


class SearchLog(models.Model):
    """Every hotel / restaurant / place / emergency / travel search. Gives
    the admin a picture of what visitors actually look for."""

    KIND_CHOICES = [
        ("hotel", "Hotel"),
        ("restaurant", "Restaurant"),
        ("place", "Tourist place"),
        ("emergency", "Emergency service"),
        ("travel", "Travel cost"),
    ]

    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    session_key = models.CharField(max_length=60, blank=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, db_index=True)

    city = models.CharField(max_length=100, blank=True)
    source = models.CharField(max_length=100, blank=True)
    destination = models.CharField(max_length=100, blank=True)
    transport = models.CharField(max_length=40, blank=True)
    budget = models.IntegerField(null=True, blank=True)
    results_count = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        target = self.city or f"{self.source}-{self.destination}"
        return f"{self.get_kind_display()}: {target}"


class SavedPlace(models.Model):
    """A user's bookmarked location -- saved from the map or from a
    result page."""

    KIND_CHOICES = [
        ("hotel", "Hotel"),
        ("restaurant", "Restaurant"),
        ("place", "Tourist place"),
        ("emergency", "Emergency service"),
        ("custom", "Custom map location"),
    ]

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="saved_places"
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="custom")
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=300, blank=True)
    contact = models.CharField(max_length=100, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("user", "name", "kind")]

    def __str__(self):
        return f"{self.name} saved by {self.user.username}"


class ChatConversation(models.Model):
    """One chat session. Anonymous visitors get a session-keyed
    conversation so history survives a page refresh."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="conversations",
    )
    session_key = models.CharField(max_length=60, blank=True, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-last_message_at"]

    def __str__(self):
        who = self.user.username if self.user else "Guest"
        return f"Chat with {who} ({self.started_at:%d-%m-%Y %H:%M})"

    @property
    def message_count(self):
        return self.messages.count()


class ChatMessage(models.Model):
    ROLE_CHOICES = [("user", "User"), ("assistant", "Assistant")]

    conversation = models.ForeignKey(
        ChatConversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    used_ai = models.BooleanField(
        default=True,
        help_text="False when the reply came from the dataset fallback.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:60]}"


class ContactMessage(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField()
    is_handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} -- {self.name}"


class Feedback(models.Model):
    CATEGORY_CHOICES = [
        ("general", "General"),
        ("hotels", "Hotels"),
        ("restaurants", "Restaurants"),
        ("trip_planner", "Trip planner"),
        ("maps", "Maps"),
        ("chatbot", "Chatbot"),
        ("bug", "Bug report"),
    ]

    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True
    )
    name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    rating = models.IntegerField(
        choices=[(i, f"{i} star" + ("s" if i > 1 else "")) for i in range(1, 6)]
    )
    category = models.CharField(
        max_length=30, choices=CATEGORY_CHOICES, default="general"
    )
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Feedback"

    def __str__(self):
        return f"{self.rating}/5 from {self.name or 'Anonymous'}"
