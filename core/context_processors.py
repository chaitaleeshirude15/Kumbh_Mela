"""Values every template needs, so the navbar and chatbot widget don't
have to be passed context by each individual view."""

from django.conf import settings


def site_context(request):
    return {
        "SITE_NAME": "AI Travel Assistant",
        "MAP_PROVIDER": settings.MAP_PROVIDER,
        "GOOGLE_MAPS_API_KEY": settings.GOOGLE_MAPS_API_KEY,
        "MAP_DEFAULT_LAT": settings.MAP_DEFAULT_LAT,
        "MAP_DEFAULT_LNG": settings.MAP_DEFAULT_LNG,
    }
