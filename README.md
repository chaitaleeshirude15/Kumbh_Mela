# AI Kumbh Mela Travel Assistant — Django Application

A single Django application covering hotels, restaurants, tourist places,
emergency services, travel costs, an AI trip planner, an interactive map and
a Groq-backed chatbot for the four Kumbh Mela host cities: **Nashik,
Haridwar, Prayagraj and Ujjain**.

Flask is gone. There is no second server, no port 5000, no port 3000.
Everything runs from `python manage.py runserver`.

---

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Create your .env
copy .env.example .env          # Windows
# cp .env.example .env          # Mac / Linux

# 3. Set up the database
python manage.py migrate
python manage.py import_datasets

# 4. Create an admin account
python manage.py createsuperuser

# 5. Run
python manage.py runserver
```

Open **http://127.0.0.1:8000/**

Admin dashboard: **http://127.0.0.1:8000/admin/**
Health check: **http://127.0.0.1:8000/api/health/**

> `db.sqlite3` ships with the datasets already imported, so step 3 is
> only strictly needed if you change the CSVs. Running it again is safe.

---

## Configuring `.env`

`.env.example` is a full template with comments. The only value worth
changing immediately:

```ini
GROQ_API_KEY=gsk_your_key_here
```

Get a free key at https://console.groq.com/keys.

**Rotate the key that ships in `.env`.** It came from the original project
where it sat hard-coded in plain text inside `ai/chatbot.py`, so treat it as
compromised. `.env` is git-ignored; keep it that way.

Also worth setting before anything goes public:

```ini
SECRET_KEY=<generate a new one>
DEBUG=False
```

Generate a secret key with:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

When `DEBUG=False`, HTTPS hardening (HSTS, secure cookies, SSL redirect)
switches on automatically. `python manage.py check --deploy` passes clean.

### Maps API

**No API key is needed.** The map uses OpenStreetMap + Leaflet, with
free keyless services for the pieces around it:

| Feature | Service |
|---|---|
| Map tiles | OpenStreetMap |
| Search / geocoding | Nominatim |
| Routing and directions | OSRM via Leaflet Routing Machine |
| Nearby places | Overpass API |
| Live weather | Open-Meteo |

`MAP_PROVIDER=osm` in `.env` controls this. The provider is read from
settings and injected into the template, so swapping to Google later is a
config change plus one template block — `GOOGLE_MAPS_API_KEY` is already
wired through settings for that day.

---

## Folder structure

```
Kumbh_Mela_Django/
├── manage.py
├── requirements.txt
├── .env.example              template (committed)
├── .env                      your real values (git-ignored)
├── .gitignore
├── db.sqlite3                datasets pre-imported
│
├── kumbh_project/
│   ├── settings.py           env-driven, no hard-coded secrets
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
│
├── core/
│   ├── models.py             15 models
│   ├── views.py              every page and JSON endpoint
│   ├── urls.py               named routes
│   ├── forms.py              validation for every submitted form
│   ├── admin.py              admin dashboard
│   ├── utils.py              session keys, search logging
│   ├── signals.py            auto-create UserProfile
│   ├── context_processors.py values every template needs
│   ├── migrations/
│   ├── management/commands/
│   │   ├── import_datasets.py    CSV to database
│   │   └── geocode_places.py     fill in map coordinates
│   └── services/                 business logic, kept out of views
│       ├── recommendations.py    hotels, restaurants, places, emergency
│       ├── travel.py             route costs, cheapest, fastest
│       ├── trip_planner.py       itinerary + costs + persistence
│       ├── chatbot.py            Groq call, server-side only
│       ├── knowledge_base.py     retrieves DB facts for the chatbot
│       └── map_data.py           DB rows to map markers
│
├── templates/
│   ├── base.html
│   ├── partials/             navbar, footer, chatbot widget
│   ├── auth/                 login, register, profile
│   └── ... 20 page templates
│
├── static/
│   ├── css/                  your original stylesheets + site.css
│   ├── js/chatbot.js
│   ├── maps/                 Leaflet app + project data layer
│   └── images/               your original images
│
└── data/                     the original CSV datasets (unchanged)
```

---

## URLs

| URL | What it does |
|---|---|
| `/` | Homepage |
| `/about/` | About |
| `/register/` `/login/` `/logout/` `/profile/` | Authentication |
| `/hotel/` | Hotel search |
| `/restaurant/` | Restaurant search |
| `/places/` | Tourist places |
| `/emergency/` | Emergency services |
| `/travel/` | Travel cost comparison |
| `/trip/` | AI trip planner |
| `/trip/<id>/` | A generated plan |
| `/trips/` | Trip history |
| `/map/` | Interactive map |
| `/map/saved/` | Saved places |
| `/chatbot/` | Full-page chat |
| `/contact/` `/feedback/` | Forms |
| `/admin/` | Django Admin |

JSON endpoints: `POST /chatbot/api/`, `GET /chatbot/api/history/`,
`POST /chatbot/api/clear/`, `GET /map/api/data/`, `POST /map/api/save/`,
`GET /api/cities/`, `GET /api/health/`.

Every template link uses `{% url %}`. There are no hard-coded hosts or
ports anywhere in `core/`, `templates/` or `static/`.

---

## How to test each feature

### Trip planner and database storage

1. Go to `/trip/`, fill in Mumbai → Nashik, dates a few days apart,
   budget 25000, 2 people, Train.
2. You land on a result page with distance, travel time, cost breakdown, a
   real hotel, a real restaurant and a day-by-day itinerary.
3. Open `/admin/core/tripplan/` — the plan is there with every field
   populated, including the linked hotel, restaurant and tourist places.
4. `/trips/` shows your history. Save, revisit and delete all work.

Trips generated while logged out are tied to the browser session, so they
still appear in `/trips/`, and another visitor cannot open them.

### Chatbot

Click the floating robot button (bottom-right of every page), or open
`/chatbot/`. Ask something the data covers:

- *"budget hotel in Nashik under 2000"*
- *"Ujjain me hospital ka number chahiye"*
- *"Mumbai se Nashik kaise pahuche"*

The answer should contain real names, prices and phone numbers from the
database. Check `/admin/core/chatconversation/` — both sides of the
exchange are stored.

Enter key sends, the typing indicator shows while waiting, and the reset
button clears the conversation.

### Maps

Open `/map/` and allow the location prompt.

- Your position appears as a live marker; distance, ETA and speed update.
- Search a place to set a destination and draw a turn-by-turn route.
- The **Kumbh Data** panel (bottom-left) toggles the project's own
  markers: 88 places, 99 hotels, 91 restaurants, 60 emergency services.
- Each pin popup has Navigate, Call (where a number exists) and Save.
- The Nearby button pulls live hospitals, temples, parking and fuel from
  OpenStreetMap.

Result pages deep-link into it — "Show on map" from a hotel result opens
`/map/?city=Nashik&category=hotel` with that layer on and the city framed.

### Contact and feedback

Submit `/contact/` and `/feedback/`. Both validate (try a two-character
message — it's rejected), show a success message, and store the row.
Check `/admin/core/contactmessage/` and `/admin/core/feedback/`.
Feedback appears on the page immediately with a running average.

### Admin

`/admin/` after `createsuperuser`. Every model is registered with a
readable list display, filters and search. The trip detail page renders
the itinerary as a table; chat conversations show their messages inline.

---

## Making map pins accurate

The CSVs have no latitude/longitude columns. Coordinates come from
`data/place_coords.csv`, which ships with 65 hand-entered points covering
the major landmarks and the city centres.

Rows not covered by that file fall back to their **city centre** and are
flagged *"Approximate location"* in the popup. That's why all 338 markers
appear but a specific hotel may sit near the middle of town.

Fix it with:

```bash
python manage.py geocode_places
```

This looks up every remaining row through OpenStreetMap Nominatim (free,
no key, about one per second) and writes real coordinates onto the rows.
Roughly 5 minutes. Safe to re-run — it skips anything already located, and
Ctrl+C keeps what it found. Restart the server afterwards.

Options: `--model hotel` to do one type, `--limit 20` to try a few first.

> The 65 seed coordinates are hand-entered and approximate. Verify them
> before anyone relies on this for real navigation.

---

## What changed in the migration

### Added

**Django project:** `manage.py`, `kumbh_project/` (settings, urls, wsgi,
asgi), `core/` app with models, views, urls, forms, admin, utils, signals,
context processors and migrations.

**Services** (`core/services/`) — the Flask `ai/*.py` modules rewritten
against the ORM: `recommendations.py`, `travel.py`, `trip_planner.py`,
`chatbot.py`, `knowledge_base.py`, `map_data.py`.

**Management commands:** `import_datasets.py`, `geocode_places.py`.

**Templates:** `base.html`, `partials/navbar.html`, `partials/footer.html`,
`partials/chatbot_widget.html`, `auth/{login,register,profile}.html`, plus
page templates for home, about, hotel, restaurant, places, emergency,
travel, trip planner, trip result, my trips, saved places, map, chatbot,
contact, feedback, 404 and 500.

**Static:** `css/site.css` (new components in your existing colour scheme),
`maps/kumbh-data.js` (project data layer), rewritten `js/chatbot.js`.

**Config:** `requirements.txt`, `.env.example`, `.gitignore`.

**15 models:** City, Hotel, Restaurant, TouristPlace, EmergencyService,
TravelRoute, PlaceCoordinate, UserProfile, TripPlan, SearchLog, SavedPlace,
ChatConversation, ChatMessage, ContactMessage, Feedback.

### Modified

- **Your CSS and images** — copied into `static/` unchanged. Colours,
  fonts, hero, cards and the login/register look are all preserved.
- **`maps/script.js`** → `static/maps/map-core.js`, with the default
  centre now read from Django settings instead of a hard-coded constant.
- **Homepage** — the "Popular Destinations" section was commented out in
  the original HTML. It's now live, driven by the database.
- **Trip planner cost model** — the old code passed the *whole* trip
  budget to the hotel recommender, which picked the priciest hotel under
  that figure. A Rs.25,000 trip booked a Rs.9,800/night room and reported
  "budget exceeded". Travel and food are now costed first, and what's left
  is divided across the nights to set a realistic per-night allowance.

### Removed

- `ai_model/` — the entire Flask app (`app.py` and `ai/*.py`), migrated
  into `core/services/`.
- `backend/` — the old Django app, superseded by `core/` (its Trip,
  Facility, EmergencyContact and Recommendation models are covered by the
  new schema).
- `frontend/*.html` — converted to Django templates.
- `maps/index.html` — converted to `templates/map.html`.
- `run_all.py` — no longer needed; one server now.
- `static/js/{planner,register,result}.js` — Flask-era files that pointed
  at `localhost:5000`. Their behaviour now lives in the templates.
- Flask, flask-cors and the standalone `geocode_places.py` script.

### Preserved

Every CSV dataset is intact in `data/`. No real data was replaced with
examples. The chatbot makes a genuine Groq API call. The map is a real
Leaflet map on real OpenStreetMap data.

---

## Test results

All checks below were run against this build.

**Pages** — homepage, about, login, register, hotel, restaurant, places,
emergency, travel, trip planner, trip history, map, chatbot, contact,
feedback, profile, saved places: all 200. Admin: 302 to login as expected.

**Authentication** — registration creates the user and auto-creates the
profile via signal; passwords stored as `pbkdf2_` hashes, never plain
text; weak passwords rejected by Django's validators; login, logout and
session all work; wrong password rejected; `/profile/` and `/map/saved/`
redirect anonymous visitors to login.

**Searches** — hotel (Nashik/2000 → 3 results), the under-budget fallback
(Nashik/100 → 5 best-rated, flagged as over budget), restaurant
(Ujjain/700 → 5), places (Haridwar → 23), emergency (Prayagraj → 15),
travel (Mumbai→Nashik → 4 routes, cheapest Train, fastest Car). Same
source and destination is rejected. All searches log to `SearchLog`.

**Trip planner** — plan stored with all fields; days computed from dates;
itinerary has one entry per day; hotel, restaurant and 20 tourist places
linked; save/unsave toggles; invalid date range rejected; anonymous plans
keyed by session and not viewable by other visitors.

Budget allocation verified across three scenarios: Rs.8,000 → Rs.2,200/night
hotel; Rs.25,000 → Rs.4,800/night; Rs.90,000 → Rs.9,000/night. All within
budget.

**Chatbot** — retrieval verified: hotel, emergency, travel and places
queries each pull the right facts from the database; an off-topic question
injects nothing. The endpoint stores both turns, the history endpoint
returns them, empty messages are rejected with 400, and clearing
deactivates the conversation while keeping the transcript for the admin.

**Map** — 338 markers across four cities (Nashik 108, Haridwar 78,
Prayagraj 75, Ujjain 77); category and city filters work; Leaflet,
routing machine, search box, location button, nearby button, distance and
ETA readouts all present; both Django endpoints wired; default centre
injected from settings.

**Forms** — contact and feedback store rows, link to the logged-in user,
reject short input, and show success messages. Feedback appears on the
page immediately.

**Admin** — all 15 models registered; every changelist loads; trip detail
page renders the itinerary table.

**Infrastructure** — `manage.py check` clean; `check --deploy` clean with
`DEBUG=False`; custom 404 confirmed; every `/static/` reference resolves;
every internal link returns 200 or 302; all page templates extend
`base.html`; the chatbot widget and navbar appear on every page; no
`localhost:5000`, `localhost:3000`, or Flask import anywhere; no API key
in any template, static file or rendered HTML.

**Flask is not required.** `requirements.txt` contains Django,
python-dotenv, groq and pandas. There is no Flask code left in the
project.

### Two things I could not test from my environment

1. **The live Groq API call.** My sandbox blocks outbound requests to
   `api.groq.com`, so the request returned 403 and the code fell back to
   the database — which is itself the fallback working correctly, and it
   confirms the error path. The call itself will need one check on your
   machine: open the chatbot and confirm the reply reads conversationally
   rather than starting with *"The AI service is unreachable right now"*.
   `/api/health/` shows `"mode": "ai"` when the key is loaded.

2. **`geocode_places` against real Nominatim.** Same reason — outbound
   requests were blocked, so the command was verified only for its error
   handling (it logged each failure and exited cleanly). The request
   format is standard Nominatim and should work on your machine.

### One known data note

`hotels.csv` has 100 rows but 99 hotels import. *Hotel Panchavati Yatri,
Nashik* appears twice with different prices; the importer keys on
(name, city) so the second row overwrites the first. Give the duplicate a
distinct name in the CSV if both are real, then re-run
`python manage.py import_datasets`.

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'django'`** — run
`pip install -r requirements.txt`.

**Chatbot replies "The AI service is unreachable right now"** — that's the
database fallback. Your Groq key is missing, expired or out of quota.
Check `/api/health/`.

**Map shows no Kumbh Data panel** — the `/map/api/data/` request failed.
Check the browser console and that the server is running.

**Map pins in the wrong place** — expected for anything marked
"Approximate location". Run `python manage.py geocode_places`.

**"GPS unavailable"** — browsers only give location on `localhost` or
HTTPS, and you have to accept the permission prompt. The map falls back to
the Nashik area if you decline.

**Port 8000 in use** — `python manage.py runserver 8080`.

**Static files 404 after setting `DEBUG=False`** — run
`python manage.py collectstatic` and serve `staticfiles/` through your web
server. In development, leave `DEBUG=True`.
