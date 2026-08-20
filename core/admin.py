"""
Django Admin dashboard.

Everything a staff member might need to look at or correct is registered
here, with list displays, search fields and filters chosen so the tables
are actually usable rather than a wall of object IDs.
"""

from django.contrib import admin
from django.utils.html import format_html

from core.models import (
    ChatConversation,
    ChatMessage,
    City,
    ContactMessage,
    EmergencyService,
    Feedback,
    Hotel,
    PlaceCoordinate,
    Restaurant,
    SavedPlace,
    SearchLog,
    TouristPlace,
    TravelRoute,
    TripPlan,
    UserProfile,
)


# =====================================================================
# Reference data
# =====================================================================

@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "is_kumbh_host", "latitude", "longitude")
    list_filter = ("is_kumbh_host",)
    search_fields = ("name",)


@admin.register(Hotel)
class HotelAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "hotel_type", "price", "rating",
                    "parking", "wifi", "has_coordinates")
    list_filter = ("city", "hotel_type", "parking", "wifi")
    search_fields = ("name", "location", "contact")
    list_per_page = 50
    ordering = ("city", "-rating")

    @admin.display(boolean=True, description="Mapped")
    def has_coordinates(self, obj):
        return obj.latitude is not None


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "cuisine", "price", "rating",
                    "restaurant_type", "has_coordinates")
    list_filter = ("city", "restaurant_type", "cuisine")
    search_fields = ("name", "location", "address", "contact")
    list_per_page = 50
    ordering = ("city", "-rating")

    @admin.display(boolean=True, description="Mapped")
    def has_coordinates(self, obj):
        return obj.latitude is not None


@admin.register(TouristPlace)
class TouristPlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "place_type", "rating", "best_time",
                    "entry_fee", "has_coordinates")
    list_filter = ("city", "place_type", "source_file")
    search_fields = ("name", "address")
    list_per_page = 50

    @admin.display(boolean=True, description="Mapped")
    def has_coordinates(self, obj):
        return obj.latitude is not None


@admin.register(EmergencyService)
class EmergencyServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "service_type", "contact", "has_coordinates")
    list_filter = ("city", "service_type")
    search_fields = ("name", "address", "contact")
    list_per_page = 50

    @admin.display(boolean=True, description="Mapped")
    def has_coordinates(self, obj):
        return obj.latitude is not None


@admin.register(TravelRoute)
class TravelRouteAdmin(admin.ModelAdmin):
    list_display = ("source", "destination", "transport", "distance_km",
                    "duration_text", "cost")
    list_filter = ("transport", "destination")
    search_fields = ("source", "destination")
    list_per_page = 50


@admin.register(PlaceCoordinate)
class PlaceCoordinateAdmin(admin.ModelAdmin):
    list_display = ("name", "latitude", "longitude", "source")
    list_filter = ("source",)
    search_fields = ("name",)
    list_per_page = 50


# =====================================================================
# User activity
# =====================================================================

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "home_city", "phone", "preferred_language",
                    "created_at")
    list_filter = ("preferred_language",)
    search_fields = ("user__username", "user__email", "phone")


@admin.register(TripPlan)
class TripPlanAdmin(admin.ModelAdmin):
    list_display = ("id", "owner_label", "source", "destination", "days",
                    "people", "budget", "total_cost", "budget_status",
                    "is_saved", "created_at")
    list_filter = ("budget_status", "is_saved", "destination", "transport",
                   "created_at")
    search_fields = ("source", "destination", "user__username")
    readonly_fields = ("created_at", "itinerary_preview")
    date_hierarchy = "created_at"
    list_per_page = 40
    filter_horizontal = ("selected_places",)

    fieldsets = (
        ("Who", {"fields": ("user", "session_key", "is_saved")}),
        ("Trip", {
            "fields": ("source", "destination", "transport",
                       "start_date", "end_date", "days", "people", "budget"),
        }),
        ("Route", {"fields": ("distance_km", "travel_time")}),
        ("Costs", {
            "fields": ("travel_cost", "hotel_cost", "food_cost",
                       "total_cost", "remaining_budget", "budget_status"),
        }),
        ("Recommendations", {
            "fields": ("recommended_hotel", "recommended_restaurant",
                       "selected_places"),
        }),
        ("Generated", {"fields": ("ai_suggestion", "itinerary",
                                  "itinerary_preview", "created_at")}),
    )

    @admin.display(description="Itinerary")
    def itinerary_preview(self, obj):
        if not obj.itinerary:
            return "-"

        rows = "".join(
            format_html(
                "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
                day.get("day"), day.get("date"),
                day.get("place"), day.get("best_time"),
            )
            for day in obj.itinerary
        )

        return format_html(
            "<table style='border-collapse:collapse'>"
            "<tr><th>Day</th><th>Date</th><th>Place</th><th>Best time</th></tr>"
            "{}</table>",
            rows,
        )


@admin.register(SearchLog)
class SearchLogAdmin(admin.ModelAdmin):
    list_display = ("kind", "city", "source", "destination", "budget",
                    "results_count", "user", "created_at")
    list_filter = ("kind", "city", "created_at")
    search_fields = ("city", "source", "destination", "user__username")
    date_hierarchy = "created_at"
    list_per_page = 50


@admin.register(SavedPlace)
class SavedPlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "city", "user", "created_at")
    list_filter = ("kind", "city")
    search_fields = ("name", "user__username", "address")


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    readonly_fields = ("role", "content", "used_ai", "created_at")
    can_delete = False


@admin.register(ChatConversation)
class ChatConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "message_count", "is_active",
                    "started_at", "last_message_at")
    list_filter = ("is_active", "started_at")
    search_fields = ("user__username", "session_key")
    inlines = [ChatMessageInline]
    date_hierarchy = "started_at"


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "role", "short_content", "used_ai",
                    "created_at")
    list_filter = ("role", "used_ai", "created_at")
    search_fields = ("content",)
    list_per_page = 50

    @admin.display(description="Message")
    def short_content(self, obj):
        return obj.content[:90] + ("..." if len(obj.content) > 90 else "")


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("subject", "name", "email", "is_handled", "created_at")
    list_filter = ("is_handled", "created_at")
    search_fields = ("name", "email", "subject", "message")
    list_editable = ("is_handled",)
    date_hierarchy = "created_at"
    actions = ["mark_handled"]

    @admin.action(description="Mark selected messages as handled")
    def mark_handled(self, request, queryset):
        updated = queryset.update(is_handled=True)
        self.message_user(request, f"{updated} message(s) marked as handled.")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("rating", "category", "name", "short_comment", "created_at")
    list_filter = ("rating", "category", "created_at")
    search_fields = ("name", "email", "comment")
    date_hierarchy = "created_at"

    @admin.display(description="Comment")
    def short_comment(self, obj):
        return obj.comment[:90] + ("..." if len(obj.comment) > 90 else "")
