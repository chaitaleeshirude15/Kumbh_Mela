/* =========================================================
   AI Smart Kumbh Navigation
   Map • GPS • Route • Nearby • Weather • Emergency
   ========================================================= */

// Default centre comes from Django settings (MAP_DEFAULT_LAT/LNG),
// falling back to the Nashik / Trimbakeshwar region.
const DEFAULT_LOCATION = [
  (window.KUMBH_MAP && window.KUMBH_MAP.defaultLat) || 19.9975,
  (window.KUMBH_MAP && window.KUMBH_MAP.defaultLng) || 73.7898
];
let searchRadius = 10000;                    // metres for nearby search (2, 5 or 10 km)

/* ---------- state ---------- */
let currentLatitude = null;
let currentLongitude = null;
let gpsIsReal = false;          // true only after a real fix from the device
let hasCenteredOnce = false;

let currentMarker = null;
let accuracyCircle = null;
let destinationMarker = null;
let destination = null;         // { lat, lng, name }
let routeControl = null;
let fallbackLine = null;

let watchId = null;
let weatherLoaded = false;
let speechEnabled = true;
let activeNearbyType = null;
let suggestController = null;
let radiusCircle = null;       // visible search boundary on the map

/* =========================================================
   MAP
   ========================================================= */
const map = L.map("map", { zoomControl: false }).setView(DEFAULT_LOCATION, 13);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "© OpenStreetMap"
}).addTo(map);

L.control.zoom({ position: "bottomright" }).addTo(map);

const nearbyLayer = L.layerGroup().addTo(map);

/* ---------- icons ---------- */
const userIcon = L.divIcon({
  html: `<div class="current-location">
           <div class="location-pulse"></div>
           <div class="blue-dot"></div>
         </div>`,
  className: "",
  iconSize: [40, 40],
  iconAnchor: [20, 20]
});

const destinationIcon = L.divIcon({
  html: `<div class="destination-pin"><i class="fa-solid fa-location-dot"></i></div>`,
  className: "",
  iconSize: [40, 45],
  iconAnchor: [20, 45]
});

/* =========================================================
   SMALL HELPERS
   ========================================================= */
function $(id) { return document.getElementById(id); }

let toastTimer = null;
function toast(message) {
  const box = $("toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove("show"), 3000);
}

function setBanner(text, showRetry) {
  const banner = $("gpsBanner");
  banner.classList.remove("hide");
  $("gpsBannerText").textContent = text;
  $("gpsRetry").hidden = !showRetry;
}

function hideBanner() {
  $("gpsBanner").classList.add("hide");
}

function haversine(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = d => d * Math.PI / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 +
            Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

function formatDistance(metres) {
  return metres < 1000
    ? Math.round(metres) + " m"
    : (metres / 1000).toFixed(2) + " km";
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[c]);
}

/* =========================================================
   GPS
   ========================================================= */
function getCurrentLocation(userTriggered) {
  if (!navigator.geolocation) {
    setBanner("This browser does not support GPS. Showing Nashik by default.", false);
    useFallbackLocation();
    return;
  }

  if (!window.isSecureContext) {
    setBanner("GPS needs https or localhost. Showing Nashik by default.", false);
    useFallbackLocation();
    return;
  }

  setBanner("Finding your location…", false);

  if (watchId !== null) navigator.geolocation.clearWatch(watchId);

  watchId = navigator.geolocation.watchPosition(
    onPositionUpdate,
    error => onPositionError(error, userTriggered),
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000 }
  );
}

function onPositionUpdate(position) {
  currentLatitude = position.coords.latitude;
  currentLongitude = position.coords.longitude;
  gpsIsReal = true;

  const speed = position.coords.speed ? Math.round(position.coords.speed * 3.6) : 0;
  $("speed").textContent = speed + " km/h";

  const point = [currentLatitude, currentLongitude];

  if (currentMarker) {
    currentMarker.setLatLng(point);
  } else {
    currentMarker = L.marker(point, { icon: userIcon, zIndexOffset: 1000 })
      .addTo(map)
      .bindPopup("You are here");
  }

  const accuracy = position.coords.accuracy || 30;
  if (accuracyCircle) {
    accuracyCircle.setLatLng(point).setRadius(accuracy);
  } else {
    accuracyCircle = L.circle(point, {
      radius: accuracy,
      color: "#1A73E8",
      weight: 1,
      fillColor: "#1A73E8",
      fillOpacity: .08
    }).addTo(map);
  }

  if (!hasCenteredOnce) {
    map.flyTo(point, 16);
    hasCenteredOnce = true;
    hideBanner();
    toast("Location found");
  }

  // live remaining distance when a destination is set
  if (destination) {
    const straight = haversine(currentLatitude, currentLongitude, destination.lat, destination.lng);
    if (straight < 60) {
      speak("You have arrived at " + destination.name);
      toast("You have arrived");
      destination = null;
    }
  }

  if (!weatherLoaded) {
    loadWeather();
    loadAddress();
    weatherLoaded = true;
  }
}

function onPositionError(error, userTriggered) {
  console.warn("Geolocation error:", error);

  let message = "Could not get your location.";
  if (error.code === 1) message = "GPS permission is blocked. Allow location access for this site.";
  if (error.code === 2) message = "No GPS signal right now. Move to an open area and try again.";
  if (error.code === 3) message = "GPS timed out. Try again.";

  setBanner(message, true);
  if (userTriggered) toast(message);

  if (currentLatitude === null) useFallbackLocation();
}

function useFallbackLocation() {
  currentLatitude = DEFAULT_LOCATION[0];
  currentLongitude = DEFAULT_LOCATION[1];
  gpsIsReal = false;

  if (!hasCenteredOnce) {
    map.setView(DEFAULT_LOCATION, 13);
    hasCenteredOnce = true;
  }
  if (!weatherLoaded) {
    loadWeather();
    loadAddress();
    weatherLoaded = true;
  }
}

$("locationBtn").addEventListener("click", () => {
  if (gpsIsReal && currentLatitude !== null) {
    map.flyTo([currentLatitude, currentLongitude], 17);
  } else {
    hasCenteredOnce = false;
    getCurrentLocation(true);
  }
});

$("gpsRetry").addEventListener("click", () => {
  hasCenteredOnce = false;
  getCurrentLocation(true);
});

/* =========================================================
   SEARCH + SUGGESTIONS (Nominatim)
   ========================================================= */
const searchInput = $("searchInput");
const suggestionBox = $("suggestions");
let suggestTimer = null;

searchInput.addEventListener("input", () => {
  const value = searchInput.value.trim();
  $("clearBtn").classList.toggle("show", value.length > 0);

  clearTimeout(suggestTimer);
  if (value.length < 3) { hideSuggestions(); return; }
  suggestTimer = setTimeout(() => fetchSuggestions(value), 550);
});

searchInput.addEventListener("keypress", e => {
  if (e.key === "Enter") {
    hideSuggestions();
    searchDestination();
  }
});

$("searchBtn").addEventListener("click", () => {
  hideSuggestions();
  searchDestination();
});

$("clearBtn").addEventListener("click", () => {
  searchInput.value = "";
  $("clearBtn").classList.remove("show");
  hideSuggestions();
  searchInput.focus();
});

document.addEventListener("click", e => {
  if (!e.target.closest(".search-container")) hideSuggestions();
});

function hideSuggestions() {
  suggestionBox.classList.remove("show");
  suggestionBox.innerHTML = "";
}

function buildSearchUrl(query, limit) {
  let url = "https://nominatim.openstreetmap.org/search?format=json&addressdetails=1" +
            "&countrycodes=in&limit=" + limit +
            "&q=" + encodeURIComponent(query);

  if (currentLatitude !== null) {
    const d = 0.6; // roughly 60 km box around the user, results outside are still allowed
    url += `&viewbox=${currentLongitude - d},${currentLatitude + d},${currentLongitude + d},${currentLatitude - d}`;
  }
  return url;
}

async function fetchSuggestions(query) {
  try {
    if (suggestController) suggestController.abort();
    suggestController = new AbortController();

    const response = await fetch(buildSearchUrl(query, 6), { signal: suggestController.signal });
    const results = await response.json();

    if (!results.length) { hideSuggestions(); return; }

    suggestionBox.innerHTML = "";
    results.forEach(place => {
      const parts = place.display_name.split(",");
      const name = parts.shift().trim();
      const sub = parts.join(",").trim();

      const button = document.createElement("button");
      button.innerHTML = `<i class="fa-solid fa-location-dot"></i>
        <span><span class="s-name">${escapeHtml(name)}</span>
        <span class="s-sub">${escapeHtml(sub)}</span></span>`;

      button.onclick = () => {
        searchInput.value = name;
        hideSuggestions();
        setDestination(parseFloat(place.lat), parseFloat(place.lon), place.display_name);
      };
      suggestionBox.appendChild(button);
    });

    suggestionBox.classList.add("show");
  } catch (error) {
    if (error.name !== "AbortError") console.warn(error);
  }
}

async function searchDestination() {
  const query = searchInput.value.trim();
  if (!query) { toast("Type a place to search"); return; }

  toast("Searching…");
  try {
    const response = await fetch(buildSearchUrl(query, 1));
    const results = await response.json();

    if (!results.length) {
      toast("No place found. Try a fuller name, like “Trimbakeshwar Temple”.");
      return;
    }
    setDestination(parseFloat(results[0].lat), parseFloat(results[0].lon), results[0].display_name);
  } catch (error) {
    console.warn(error);
    toast("Search service is not responding. Check your internet.");
  }
}

/* =========================================================
   DESTINATION + ROUTE
   ========================================================= */
function setDestination(lat, lng, name) {
  destination = { lat, lng, name: name || "Destination" };

  if (destinationMarker) map.removeLayer(destinationMarker);

  destinationMarker = L.marker([lat, lng], { icon: destinationIcon })
    .addTo(map)
    .bindPopup(`<b>Destination</b><br>${escapeHtml(destination.name)}`)
    .openPopup();

  map.flyTo([lat, lng], 15);

  if (currentLatitude === null) {
    toast("Turn on GPS to get the route");
    return;
  }
  createRoute(lat, lng);
}

function clearRoute() {
  if (routeControl) {
    map.removeControl(routeControl);
    routeControl = null;
  }
  if (fallbackLine) {
    map.removeLayer(fallbackLine);
    fallbackLine = null;
  }
}

function createRoute(destLat, destLng) {
  if (currentLatitude === null || currentLongitude === null) {
    toast("Turn on GPS first");
    return;
  }

  clearRoute();
  $("directionSteps").innerHTML = `<p class="empty-state">Calculating the best route…</p>`;

  routeControl = L.Routing.control({
    waypoints: [
      L.latLng(currentLatitude, currentLongitude),
      L.latLng(destLat, destLng)
    ],
    router: L.Routing.osrmv1({
      serviceUrl: "https://router.project-osrm.org/route/v1",
      profile: "driving"
    }),
    lineOptions: {
      styles: [
        { color: "#ffffff", weight: 11, opacity: .9 },
        { color: "#1A73E8", weight: 7, opacity: 1 }
      ]
    },
    createMarker: () => null,
    addWaypoints: false,
    draggableWaypoints: false,
    routeWhileDragging: false,
    fitSelectedRoutes: true,
    show: false
  });

  routeControl.on("routesfound", e => {
    const route = e.routes[0];
    const km = route.summary.totalDistance / 1000;
    const minutes = Math.round(route.summary.totalTime / 60);

    $("distance").textContent = km.toFixed(2) + " km";
    $("eta").textContent = minutes + " min";

    renderSteps(route.instructions);

    const first = route.instructions && route.instructions[0];
    speak(`Route found. ${km.toFixed(1)} kilometres, about ${minutes} minutes. ${first ? first.text : ""}`);
    toast(`Route ready · ${km.toFixed(2)} km · ${minutes} min`);
  });

  routeControl.on("routingerror", () => {
    console.warn("Routing service failed, drawing direct line instead.");
    drawFallbackLine(destLat, destLng);
  });

  routeControl.addTo(map);
}

function drawFallbackLine(destLat, destLng) {
  const from = [currentLatitude, currentLongitude];
  const to = [destLat, destLng];

  fallbackLine = L.polyline([from, to], {
    color: "#1A73E8",
    weight: 5,
    dashArray: "10, 10",
    opacity: .85
  }).addTo(map);

  map.fitBounds(L.latLngBounds([from, to]).pad(0.25));

  const metres = haversine(from[0], from[1], to[0], to[1]);
  $("distance").textContent = formatDistance(metres);
  $("eta").textContent = Math.max(1, Math.round(metres / 1000 / 25 * 60)) + " min";

  $("directionSteps").innerHTML =
    `<p class="empty-state">The road routing service did not respond, so this is a straight-line
     guide only. Tap “Recalculate route” to try again.</p>`;

  toast("Showing direct line — routing service is busy");
}

function renderSteps(instructions) {
  const box = $("directionSteps");
  box.innerHTML = "";

  if (!instructions || !instructions.length) {
    box.innerHTML = `<p class="empty-state">No turn-by-turn steps available for this route.</p>`;
    return;
  }

  instructions.forEach((step, index) => {
    const item = document.createElement("div");
    item.className = "direction-step";
    item.innerHTML = `
      <div class="step-no">${index + 1}</div>
      <div>
        <b>${escapeHtml(step.text)}</b><br>
        <small>${formatDistance(step.distance)}</small>
      </div>`;
    item.onclick = () => speak(step.text);
    box.appendChild(item);
  });
}

$("rerouteBtn").addEventListener("click", () => {
  if (!destination) { toast("Search a destination first"); return; }
  createRoute(destination.lat, destination.lng);
});

/* =========================================================
   RESET
   ========================================================= */
$("resetBtn").addEventListener("click", resetNavigation);

function resetNavigation() {
  if (destinationMarker) {
    map.removeLayer(destinationMarker);
    destinationMarker = null;
  }
  destination = null;
  clearRoute();
  nearbyLayer.clearLayers();
  closeNearby();

  searchInput.value = "";
  $("clearBtn").classList.remove("show");
  hideSuggestions();

  $("distance").textContent = "--";
  $("eta").textContent = "--";
  $("speed").textContent = "0 km/h";
  $("directionSteps").innerHTML =
    `<p class="empty-state">Search a destination to start navigation.</p>`;

  if (currentLatitude !== null) map.flyTo([currentLatitude, currentLongitude], 16);

  speechSynthesis.cancel();
  toast("Navigation reset");
}

/* =========================================================
   NEARBY PLACES (Overpass)
   ========================================================= */
const nearbyTags = {
  hospital:   '["amenity"="hospital"]',
  hotel:      '["tourism"~"hotel|guest_house"]',
  temple:     '["amenity"="place_of_worship"]',
  restaurant: '["amenity"~"restaurant|fast_food"]',
  parking:    '["amenity"="parking"]',
  police:     '["amenity"="police"]',
  fuel:       '["amenity"="fuel"]',
  pharmacy:   '["amenity"="pharmacy"]',
  toilets:    '["amenity"="toilets"]',
  water:      '["amenity"="drinking_water"]'
};

const nearbyIcons = {
  hospital: "🏥", hotel: "🏨", temple: "🛕", restaurant: "🍽️", parking: "🅿️",
  police: "👮", fuel: "⛽", pharmacy: "💊", toilets: "🚻", water: "🚰"
};

const nearbyLabels = {
  hospital: "Hospital", hotel: "Hotel", temple: "Temple / worship",
  restaurant: "Restaurant", parking: "Parking", police: "Police",
  fuel: "Fuel station", pharmacy: "Pharmacy",
  toilets: "Public toilet", water: "Drinking water"
};

const OVERPASS_SERVERS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter"
];

$("nearbyBtn").addEventListener("click", () => {
  $("nearbyPanel").classList.toggle("show");
});

document.querySelectorAll("#nearbyPanel .nearby-types button").forEach(button => {
  button.addEventListener("click", () => searchNearby(button.dataset.type));
});

function drawRadiusCircle() {
  removeRadiusCircle();

  radiusCircle = L.circle([currentLatitude, currentLongitude], {
    radius: searchRadius,
    color: "#FF7A00",
    weight: 2,
    dashArray: "8, 8",
    fillColor: "#FF7A00",
    fillOpacity: .06,
    interactive: false
  }).addTo(map);
}

function removeRadiusCircle() {
  if (radiusCircle) {
    map.removeLayer(radiusCircle);
    radiusCircle = null;
  }
}

function radiusLabel() {
  return searchRadius >= 1000 ? (searchRadius / 1000) + " km" : searchRadius + " m";
}

document.querySelectorAll("#radiusChips button").forEach(button => {
  button.addEventListener("click", () => {
    searchRadius = parseInt(button.dataset.radius, 10);

    document.querySelectorAll("#radiusChips button")
      .forEach(b => b.classList.toggle("active", b === button));

    // a wider circle needs a wider view, so redraw and refit straight away
    if (currentLatitude !== null && radiusCircle) {
      drawRadiusCircle();
      map.fitBounds(radiusCircle.getBounds().pad(0.05));
    }

    if (activeNearbyType) {
      searchNearby(activeNearbyType);   // re-run the last category at the new radius
    } else {
      toast("Nearby radius set to " + radiusLabel());
    }
  });
});

async function searchNearby(type) {
  if (currentLatitude === null) {
    toast("Turn on GPS first");
    return;
  }

  activeNearbyType = type;
  document.querySelectorAll("#nearbyPanel .nearby-types button")
    .forEach(b => b.classList.toggle("active", b.dataset.type === type));

  nearbyLayer.clearLayers();
  drawRadiusCircle();
  $("nearbyResults").innerHTML =
    `<p class="status">Searching ${nearbyLabels[type].toLowerCase()} within ${radiusLabel()}…</p>`;

  const query =
    `[out:json][timeout:40];` +
    `(node${nearbyTags[type]}(around:${searchRadius},${currentLatitude},${currentLongitude});` +
    `way${nearbyTags[type]}(around:${searchRadius},${currentLatitude},${currentLongitude});` +
    `relation${nearbyTags[type]}(around:${searchRadius},${currentLatitude},${currentLongitude}););` +
    `out center 200;`;

  for (const server of OVERPASS_SERVERS) {
    try {
      const response = await fetch(server, { method: "POST", body: "data=" + encodeURIComponent(query) });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      showNearby(data.elements || [], type);
      return;
    } catch (error) {
      console.warn("Overpass failed on " + server, error);
    }
  }

  $("nearbyResults").innerHTML =
    `<p class="status">The places service is busy right now. Try again in a few seconds.</p>`;
  toast("Nearby service is busy — try again shortly");
}

function showNearby(elements, type) {
  const places = elements
    .map(place => {
      const lat = place.lat != null ? place.lat : (place.center && place.center.lat);
      const lng = place.lon != null ? place.lon : (place.center && place.center.lon);
      if (lat == null || lng == null) return null;

      const tags = place.tags || {};
      return {
        lat,
        lng,
        name: tags.name || tags["name:en"] || nearbyLabels[type],
        address: tags["addr:street"] || tags["addr:full"] || "",
        phone: tags.phone || tags["contact:phone"] || "",
        metres: haversine(currentLatitude, currentLongitude, lat, lng)
      };
    })
    .filter(Boolean)
    .filter(place => place.metres <= searchRadius)   // straight-line radius cap
    .sort((a, b) => a.metres - b.metres)
    .slice(0, 80);

  const resultBox = $("nearbyResults");

  if (!places.length) {
    resultBox.innerHTML =
      `<p class="status">Nothing mapped within ${radiusLabel()} for this category.
        Try a wider radius above.</p>`;
    toast(`No results within ${radiusLabel()}`);
    return;
  }

  const icon = L.divIcon({
    html: `<div class="nearby-pin">${nearbyIcons[type]}</div>`,
    className: "",
    iconSize: [30, 30],
    iconAnchor: [15, 15]
  });

  places.forEach(place => {
    const marker = L.marker([place.lat, place.lng], { icon }).addTo(nearbyLayer);

    marker.bindPopup(`
      <h5>${nearbyIcons[type]} ${escapeHtml(place.name)}</h5>
      <p style="margin:0 0 6px">${nearbyLabels[type]} · ${formatDistance(place.metres)}
      ${place.address ? "<br>" + escapeHtml(place.address) : ""}
      ${place.phone ? "<br>" + escapeHtml(place.phone) : ""}</p>
      <button class="popup-btn"
        onclick="navigateNearby(${place.lat},${place.lng},'${escapeHtml(place.name).replace(/'/g, "")}')">
        Navigate here
      </button>`);
    place.marker = marker;
  });

  // always frame the search area, so the boundary is what the user sees
  if (radiusCircle) map.fitBounds(radiusCircle.getBounds().pad(0.05));

  resultBox.innerHTML =
    `<p class="status">${places.length} within ${radiusLabel()} · nearest first</p>`;
  places.slice(0, 30).forEach(place => {
    const item = document.createElement("div");
    item.className = "result-item";
    item.innerHTML = `<b>${nearbyIcons[type]} ${escapeHtml(place.name)}</b>
                      <small>${formatDistance(place.metres)} away</small>`;
    item.onclick = () => {
      map.flyTo([place.lat, place.lng], 17);
      place.marker.openPopup();
    };
    resultBox.appendChild(item);
  });

  toast(`${places.length} ${nearbyLabels[type].toLowerCase()} found within ${radiusLabel()}`);
}

function navigateNearby(lat, lng, name) {
  map.closePopup();
  closeNearby();
  setDestination(lat, lng, name || "Selected place");
}

function closeNearby() {
  $("nearbyPanel").classList.remove("show");
  nearbyLayer.clearLayers();
  removeRadiusCircle();
  $("nearbyResults").innerHTML = "";
  activeNearbyType = null;
  document.querySelectorAll("#nearbyPanel .nearby-types button")
    .forEach(b => b.classList.remove("active"));
}

/* =========================================================
   WEATHER + ADDRESS
   ========================================================= */
async function loadWeather() {
  if (currentLatitude === null) return;

  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${currentLatitude}` +
                `&longitude=${currentLongitude}` +
                `&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code`;

    const response = await fetch(url);
    const data = await response.json();
    const now = data.current;

    $("temperature").textContent = Math.round(now.temperature_2m) + "°C";
    $("humidity").textContent = now.relative_humidity_2m + "%";
    $("wind").textContent = Math.round(now.wind_speed_10m) + " km/h";
    $("weatherStatus").textContent = weatherCondition(now.weather_code);
    $("weatherNote").textContent = "Updated just now · refreshes every 5 minutes.";
  } catch (error) {
    console.warn(error);
    $("weatherNote").textContent = "Weather service is not reachable right now.";
  }
}

function weatherCondition(code) {
  if (code === 0) return "☀️ Clear";
  if (code <= 3) return "⛅ Cloudy";
  if (code <= 48) return "🌫️ Fog";
  if (code <= 67) return "🌧️ Rain";
  if (code <= 77) return "🌨️ Snow";
  if (code <= 82) return "🌦️ Showers";
  if (code >= 95) return "⛈️ Storm";
  return "--";
}

async function loadAddress() {
  if (currentLatitude === null) return;

  try {
    const url = `https://nominatim.openstreetmap.org/reverse?format=json` +
                `&lat=${currentLatitude}&lon=${currentLongitude}`;
    const response = await fetch(url);
    const data = await response.json();
    $("currentAddress").textContent = data.display_name || "Address not available";
  } catch (error) {
    console.warn(error);
    $("currentAddress").textContent = "Address service is not reachable right now.";
  }
}

/* =========================================================
   EMERGENCY + SHARE
   ========================================================= */
const emergencyNumbers = { police: "100", ambulance: "108", fire: "101", disaster: "108" };

function callEmergency(type) {
  const number = emergencyNumbers[type];
  if (number) window.location.href = "tel:" + number;
}

function shareLocation() {
  if (currentLatitude === null) { toast("Turn on GPS first"); return; }

  const link = `https://www.google.com/maps?q=${currentLatitude},${currentLongitude}`;

  if (navigator.share) {
    navigator.share({ title: "My location", text: "This is where I am right now", url: link })
      .catch(() => {});
  } else {
    navigator.clipboard.writeText(link)
      .then(() => toast("Location link copied"))
      .catch(() => toast("Copy failed. Link: " + link));
  }
}

/* =========================================================
   VOICE
   ========================================================= */
function speak(text) {
  if (!speechEnabled || !("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-IN";
  utterance.rate = 1;
  speechSynthesis.speak(utterance);
}

function toggleVoice() {
  speechEnabled = !speechEnabled;
  if (!speechEnabled) speechSynthesis.cancel();

  $("voiceBtn").innerHTML = speechEnabled
    ? `<i class="fa-solid fa-volume-high"></i> Voice guidance: on`
    : `<i class="fa-solid fa-volume-xmark"></i> Voice guidance: off`;

  toast(speechEnabled ? "Voice guidance on" : "Voice guidance off");
}

/* =========================================================
   SHEETS + THEME
   ========================================================= */
function openSheet(id) {
  closeAllSheets();
  $(id).classList.add("show");
}

function closeSheet(id) {
  $(id).classList.remove("show");
}

function closeAllSheets() {
  document.querySelectorAll(".bottom-sheet").forEach(sheet => sheet.classList.remove("show"));
}

function toggleDarkMode() {
  const isDark = document.body.classList.toggle("dark");
  localStorage.setItem("darkMode", isDark);
  $("themeBtn").innerHTML = isDark
    ? `<i class="fa-solid fa-sun"></i>`
    : `<i class="fa-solid fa-moon"></i>`;
}

/* =========================================================
   STARTUP
   ========================================================= */
window.addEventListener("load", () => {
  if (localStorage.getItem("darkMode") === "true") {
    document.body.classList.add("dark");
    $("themeBtn").innerHTML = `<i class="fa-solid fa-sun"></i>`;
  }

  setTimeout(() => {
    const loader = $("loader");
    if (loader) loader.style.display = "none";
    map.invalidateSize();
    getCurrentLocation(false);   // ask for GPS as soon as the map is ready
  }, 900);
});

window.addEventListener("resize", () => map.invalidateSize());

setInterval(() => { if (currentLatitude !== null) loadAddress(); }, 60000);
setInterval(() => { if (currentLatitude !== null) loadWeather(); }, 300000);

window.addEventListener("beforeunload", () => {
  if (watchId !== null) navigator.geolocation.clearWatch(watchId);
  speechSynthesis.cancel();
});

console.log("AI Smart Kumbh Navigation ready");
