"""
Fills in the missing map coordinates.

    python manage.py geocode_places

The CSV datasets have no latitude/longitude columns, so map markers rely
on the PlaceCoordinate lookup seeded from data/place_coords.csv. That
seed covers the major landmarks and city centres; everything else falls
back to its city centre and shows as "Approximate location".

This command looks up whatever is still missing through OpenStreetMap
Nominatim (free, no API key) and writes the results onto the rows
themselves. Nominatim's usage policy allows about one request per second,
so a full run takes a few minutes. Ctrl+C is safe -- each result is saved
as it arrives.
"""

import json
import time
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand

from core.models import EmergencyService, Hotel, Restaurant, TouristPlace
from core.services.map_data import clear_cache

NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "KumbhMelaTravelAssistant/1.0 (student project)"

# India, biased toward the four Kumbh host cities.
VIEWBOX = "73.30,30.10,82.10,19.70"

REQUEST_DELAY = 1.1  # seconds, per Nominatim fair-use policy


class Command(BaseCommand):
    help = "Geocode hotels, restaurants, places and emergency services."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Stop after this many lookups (0 = no limit).",
        )
        parser.add_argument(
            "--model",
            choices=["hotel", "restaurant", "place", "emergency", "all"],
            default="all",
        )

    def geocode(self, query):
        params = urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "limit": 1,
            "countrycodes": "in",
            "viewbox": VIEWBOX,
        })

        request = urllib.request.Request(
            f"{NOMINATIM}?{params}", headers={"User-Agent": USER_AGENT}
        )

        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.load(response)

        if not data:
            return None

        return float(data[0]["lat"]), float(data[0]["lon"])

    def process(self, queryset, label, query_builder, limit, done):
        pending = queryset.filter(latitude__isnull=True)
        total = pending.count()

        self.stdout.write(f"\n{label}: {total} rows need coordinates")

        for index, row in enumerate(pending, 1):
            if limit and done[0] >= limit:
                return

            query = query_builder(row)

            try:
                point = self.geocode(query)
            except Exception as exc:
                self.stdout.write(f"  [{index}/{total}] {row.name} -- error: {exc}")
                point = None

            if point:
                row.latitude, row.longitude = point
                row.coords_are_approximate = False
                row.save(update_fields=[
                    "latitude", "longitude", "coords_are_approximate"
                ])
                self.stdout.write(
                    f"  [{index}/{total}] {row.name} -> {point[0]:.4f}, {point[1]:.4f}"
                )
            else:
                self.stdout.write(f"  [{index}/{total}] {row.name} -- not found")

            done[0] += 1
            time.sleep(REQUEST_DELAY)

    def handle(self, *args, **options):
        limit = options["limit"]
        which = options["model"]
        done = [0]

        self.stdout.write(
            "Looking up coordinates via OpenStreetMap Nominatim "
            "(about 1 per second). Ctrl+C is safe."
        )

        try:
            if which in ("all", "place"):
                self.process(
                    TouristPlace.objects.all(), "Tourist places",
                    lambda r: f"{r.name}, {r.address or ''}, {r.city}, India",
                    limit, done,
                )

            if which in ("all", "emergency"):
                self.process(
                    EmergencyService.objects.all(), "Emergency services",
                    lambda r: f"{r.name}, {r.address or ''}, {r.city}, India",
                    limit, done,
                )

            if which in ("all", "hotel"):
                self.process(
                    Hotel.objects.all(), "Hotels",
                    lambda r: f"{r.name}, {r.location or ''}, {r.city}, India",
                    limit, done,
                )

            if which in ("all", "restaurant"):
                self.process(
                    Restaurant.objects.all(), "Restaurants",
                    lambda r: f"{r.name}, {r.address or r.location or ''}, {r.city}, India",
                    limit, done,
                )

        except KeyboardInterrupt:
            self.stdout.write("\nStopped by user. Everything found so far is saved.")

        clear_cache()

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"Done. {done[0]} lookups performed."))
        self.stdout.write("Restart the server to pick up the new coordinates.")
