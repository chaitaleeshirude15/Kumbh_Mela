"""URL routes for every feature. Templates use {% url %} names, never
hard-coded host:port values."""

from django.urls import path

from core import views

urlpatterns = [
    # --- pages ---
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),

    # --- authentication ---
    path("register/", views.register, name="register"),
    path("login/", views.user_login, name="login"),
    path("logout/", views.user_logout, name="logout"),
    path("profile/", views.profile, name="profile"),

    # --- services ---
    path("hotel/", views.hotel_search, name="hotel"),
    path("restaurant/", views.restaurant_search, name="restaurant"),
    path("places/", views.places_search, name="places"),
    path("emergency/", views.emergency_search, name="emergency"),
    path("travel/", views.travel_cost, name="travel"),

    # --- trip planner ---
    path("trip/", views.trip_planner, name="trip_planner"),
    path("trip/<int:pk>/", views.trip_detail, name="trip_detail"),
    path("trip/<int:pk>/save/", views.save_trip, name="save_trip"),
    path("trip/<int:pk>/delete/", views.delete_trip, name="delete_trip"),
    path("trips/", views.my_trips, name="my_trips"),

    # --- map ---
    path("map/", views.map_page, name="map"),
    path("map/api/data/", views.map_data_api, name="map_data_api"),
    path("map/api/save/", views.save_place_api, name="save_place_api"),
    path("map/saved/", views.saved_places, name="saved_places"),
    path("map/saved/<int:pk>/delete/", views.delete_saved_place,
         name="delete_saved_place"),

    # --- chatbot ---
    path("chatbot/", views.chatbot_page, name="chatbot"),
    path("chatbot/api/", views.chatbot_api, name="chatbot_api"),
    path("chatbot/api/history/", views.chatbot_history_api,
         name="chatbot_history_api"),
    path("chatbot/api/clear/", views.chatbot_clear_api, name="chatbot_clear_api"),

    # --- forms ---
    path("contact/", views.contact, name="contact"),
    path("feedback/", views.feedback, name="feedback"),

    # --- small JSON APIs ---
    path("api/cities/", views.cities_api, name="cities_api"),
    path("api/health/", views.health_api, name="health_api"),
]
