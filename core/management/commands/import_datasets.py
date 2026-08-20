"""
Loads data/*.csv into the database.

    python manage.py import_datasets

Idempotent -- safe to re-run. Use --flush to wipe the reference tables
first if you've edited the CSVs and want a clean reload. User activity
tables (trips, feedback, chats) are never touched.
"""

import csv
import os

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    City,
    EmergencyService,
    Hotel,
    PlaceCoordinate,
    Restaurant,
    TouristPlace,
    TravelRoute,
)
from core.services.travel import parse_duration_to_minutes

KUMBH_HOSTS = {"nashik", "haridwar", "prayagraj", "ujjain"}


def read_csv(filename):
    path = os.path.join(settings.DATA_DIR, filename)

    if not os.path.exists(path):
        return []

    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = []

        for row in reader:
            rows.append({
                (key or "").strip().lower(): (value or "").strip()
                for key, value in row.items()
            })

        return rows


def to_int(value, default=0):
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


def to_float(value, default=0.0):
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


class Command(BaseCommand):
    help = "Import the CSV datasets in data/ into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--flush",
            action="store_true",
            help="Delete existing reference rows before importing.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["flush"]:
            self.stdout.write("Flushing reference tables...")
            for model in (
                Hotel, Restaurant, TouristPlace, EmergencyService,
                TravelRoute, PlaceCoordinate, City,
            ):
                model.objects.all().delete()

        self.import_coordinates()
        self.import_hotels()
        self.import_restaurants()
        self.import_places()
        self.import_emergency()
        self.import_routes()
        self.build_cities()

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Import complete:"))
        for label, model in [
            ("Hotels           ", Hotel),
            ("Restaurants      ", Restaurant),
            ("Tourist places   ", TouristPlace),
            ("Emergency        ", EmergencyService),
            ("Travel routes    ", TravelRoute),
            ("Coordinates      ", PlaceCoordinate),
            ("Cities           ", City),
        ]:
            self.stdout.write(f"  {label} {model.objects.count()}")

    # -----------------------------------------------------------------

    def import_coordinates(self):
        rows = read_csv("place_coords.csv")
        created = 0

        for row in rows:
            name = row.get("name")
            if not name:
                continue

            _, made = PlaceCoordinate.objects.update_or_create(
                name=name,
                defaults={
                    "latitude": to_float(row.get("lat")),
                    "longitude": to_float(row.get("lng")),
                    "source": row.get("source") or "seed",
                },
            )
            created += int(made)

        self.stdout.write(f"place_coords.csv    -> {len(rows)} rows ({created} new)")

    def import_hotels(self):
        rows = read_csv("hotels.csv")

        for row in rows:
            name = row.get("name")
            city = row.get("city")
            if not (name and city):
                continue

            Hotel.objects.update_or_create(
                name=name,
                city=city,
                defaults={
                    "hotel_type": row.get("type", ""),
                    "price": to_int(row.get("price")),
                    "rating": to_float(row.get("rating")),
                    "location": row.get("location", ""),
                    "parking": row.get("parking", ""),
                    "wifi": row.get("wifi", ""),
                    "contact": row.get("contact", ""),
                },
            )

        self.stdout.write(f"hotels.csv          -> {len(rows)} rows")

    def import_restaurants(self):
        rows = read_csv("restaurants.csv")

        for row in rows:
            name = row.get("restaurant_name") or row.get("name")
            city = row.get("city")
            if not (name and city):
                continue

            Restaurant.objects.update_or_create(
                name=name,
                city=city,
                defaults={
                    "location": row.get("location", ""),
                    "price": to_int(row.get("price")),
                    "rating": to_float(row.get("rating")),
                    "restaurant_type": row.get("type", ""),
                    "cuisine": row.get("cuisine", ""),
                    "address": row.get("address", ""),
                    "contact": row.get("contact", ""),
                },
            )

        self.stdout.write(f"restaurants.csv     -> {len(rows)} rows")

    def import_places(self):
        # places.csv carries best_time/duration used by the itinerary
        rows = read_csv("places.csv")

        for row in rows:
            name = row.get("place")
            city = row.get("city")
            if not (name and city):
                continue

            place, _ = TouristPlace.objects.get_or_create(name=name, city=city)
            place.rating = to_float(row.get("rating")) or place.rating
            place.best_time = row.get("best_time", "") or place.best_time
            place.duration = row.get("duration", "") or place.duration
            place.source_file = "places.csv"
            place.save()

        count_a = len(rows)

        # places_to_visit.csv carries type/entry_fee/timing/address
        rows = read_csv("places_to_visit.csv")

        for row in rows:
            name = row.get("place_name")
            city = row.get("city")
            if not (name and city):
                continue

            place, _ = TouristPlace.objects.get_or_create(name=name, city=city)
            place.place_type = row.get("type", "") or place.place_type
            place.rating = to_float(row.get("rating")) or place.rating
            place.entry_fee = row.get("entry_fee", "") or place.entry_fee
            place.timing = row.get("timing", "") or place.timing
            place.address = row.get("address", "") or place.address
            if not place.source_file:
                place.source_file = "places_to_visit.csv"
            place.save()

        self.stdout.write(
            f"places.csv          -> {count_a} rows\n"
            f"places_to_visit.csv -> {len(rows)} rows"
        )

    def import_emergency(self):
        rows = read_csv("emergency.csv")

        for row in rows:
            name = row.get("name")
            city = row.get("city")
            if not (name and city):
                continue

            EmergencyService.objects.update_or_create(
                name=name,
                city=city,
                defaults={
                    "service_type": row.get("type", ""),
                    "address": row.get("address", ""),
                    "contact": row.get("contact", ""),
                },
            )

        self.stdout.write(f"emergency.csv       -> {len(rows)} rows")

    def import_routes(self):
        rows = read_csv("travel_cost.csv")
        batch = []

        TravelRoute.objects.all().delete()

        for row in rows:
            source = row.get("source")
            destination = row.get("destination")
            transport = row.get("transport")

            if not (source and destination and transport):
                continue

            duration = row.get("time", "")

            batch.append(TravelRoute(
                source=source,
                destination=destination,
                transport=transport,
                distance_km=to_int(row.get("distance")),
                duration_text=duration,
                duration_minutes=parse_duration_to_minutes(duration),
                cost=to_int(row.get("cost")),
            ))

        TravelRoute.objects.bulk_create(batch, batch_size=500)

        self.stdout.write(f"travel_cost.csv     -> {len(batch)} routes")

    def build_cities(self):
        names = set()

        for model, field in [
            (Hotel, "city"),
            (Restaurant, "city"),
            (TouristPlace, "city"),
            (EmergencyService, "city"),
            (TravelRoute, "source"),
            (TravelRoute, "destination"),
        ]:
            names.update(
                value.strip()
                for value in model.objects.values_list(field, flat=True)
                if value
            )

        for name in names:
            city, _ = City.objects.get_or_create(name=name)
            city.is_kumbh_host = name.lower() in KUMBH_HOSTS

            point = PlaceCoordinate.objects.filter(
                name__iexact=f"CITY:{name}"
            ).first()

            if point:
                city.latitude = point.latitude
                city.longitude = point.longitude

            city.save()
