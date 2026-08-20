/* =========================================================
   KUMBH PROJECT DATA LAYER

   Plots the project's OWN hotels, restaurants, tourist places
   and emergency services on the map, alongside the live
   OpenStreetMap results that map-core.js already fetches.

   Data comes from Django at window.KUMBH_MAP.dataUrl, which
   reads the database -- so anything edited in Django Admin
   shows up here.

   Loaded AFTER map-core.js, so it reuses that file's `map`,
   `toast()` and `navigateNearby()`.
========================================================= */

(function () {

    const CONFIG = window.KUMBH_MAP || {};

    const DATA_URL = CONFIG.dataUrl || "/map/api/data/";
    const SAVE_URL = CONFIG.saveUrl || "/map/api/save/";

    const STYLES = {
        place:      { color: "#FF7A00", icon: "fa-place-of-worship", label: "Places" },
        hotel:      { color: "#2563EB", icon: "fa-bed",              label: "Hotels" },
        restaurant: { color: "#16A34A", icon: "fa-utensils",         label: "Food" },
        emergency:  { color: "#DC2626", icon: "fa-kit-medical",      label: "Emergency" }
    };

    const layers = {};
    let allMarkers = [];

    // Which layers start switched on. Places and emergency are what most
    // people open the map for; hotels and food would otherwise bury the
    // map in pins on first load.
    const active = {
        place: true,
        hotel: false,
        restaurant: false,
        emergency: true
    };


    // -----------------------------------------------------
    // Helpers
    // -----------------------------------------------------

    function esc(text) {
        return String(text == null ? "" : text)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }


    function makeIcon(category) {
        const style = STYLES[category] || STYLES.place;

        return L.divIcon({
            className: "kumbh-data-pin",
            html: '<div class="kdp" style="background:' + style.color + '">' +
                  '<i class="fa-solid ' + style.icon + '"></i></div>',
            iconSize: [30, 30],
            iconAnchor: [15, 30],
            popupAnchor: [0, -28]
        });
    }


    function popupHtml(marker) {
        let html = '<div class="kdp-popup">';

        html += '<h6>' + esc(marker.name) + '</h6>';

        if (marker.rating) {
            html += '<div class="kdp-rating">&#9733; ' + esc(marker.rating) + '</div>';
        }

        if (marker.detail) {
            html += '<p>' + esc(marker.detail) + '</p>';
        }

        if (marker.address) {
            html += '<p class="kdp-addr">' + esc(marker.address) + '</p>';
        }

        if (marker.approx) {
            html += '<p class="kdp-approx">Approximate location (area level)</p>';
        }

        html += '<div class="kdp-actions">';

        html += '<button type="button" data-action="navigate" ' +
                'data-lat="' + marker.lat + '" data-lng="' + marker.lng + '" ' +
                'data-name="' + esc(marker.name) + '">' +
                '<i class="fa-solid fa-diamond-turn-right"></i> Navigate</button>';

        if (marker.contact) {
            html += '<a class="kdp-call" href="tel:' +
                    esc(marker.contact).replace(/\s/g, "") + '">' +
                    '<i class="fa-solid fa-phone"></i> Call</a>';
        }

        if (CONFIG.isLoggedIn) {
            const payload = JSON.stringify({
                name: marker.name,
                kind: marker.category,
                city: marker.city,
                address: marker.address,
                contact: marker.contact,
                latitude: marker.lat,
                longitude: marker.lng
            });

            html += '<button type="button" data-action="save" ' +
                    'data-payload="' + esc(payload) + '">' +
                    '<i class="fa-regular fa-bookmark"></i> Save</button>';
        }

        html += '</div></div>';

        return html;
    }


    // -----------------------------------------------------
    // Popup button handling
    // -----------------------------------------------------

    async function savePlace(button) {
        let payload;

        try {
            payload = JSON.parse(button.getAttribute("data-payload"));
        } catch (error) {
            return;
        }

        button.disabled = true;
        button.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';

        try {
            const response = await fetch(SAVE_URL, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": CONFIG.csrfToken || ""
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (data && data.success) {
                button.innerHTML = '<i class="fa-solid fa-check"></i> Saved';
                if (typeof toast === "function") toast(data.message);
            } else {
                button.disabled = false;
                button.innerHTML = '<i class="fa-regular fa-bookmark"></i> Save';
                if (typeof toast === "function") toast("Could not save that place.");
            }

        } catch (error) {
            button.disabled = false;
            button.innerHTML = '<i class="fa-regular fa-bookmark"></i> Save';
            if (typeof toast === "function") toast("Could not reach the server.");
        }
    }


    function onPopupClick(event) {
        const button = event.target.closest("[data-action]");
        if (!button) return;

        const action = button.getAttribute("data-action");

        if (action === "navigate") {
            const lat = parseFloat(button.getAttribute("data-lat"));
            const lng = parseFloat(button.getAttribute("data-lng"));
            const name = button.getAttribute("data-name");

            if (typeof navigateNearby === "function") {
                navigateNearby(lat, lng, name);
            } else if (typeof setDestination === "function") {
                setDestination(lat, lng, name);
            }
        }

        if (action === "save") {
            savePlace(button);
        }
    }


    // -----------------------------------------------------
    // Rendering
    // -----------------------------------------------------

    function render() {
        Object.keys(STYLES).forEach(function (category) {
            if (!layers[category]) layers[category] = L.layerGroup();
            layers[category].clearLayers();
        });

        allMarkers.forEach(function (marker) {
            const layer = layers[marker.category];
            if (!layer) return;

            L.marker([marker.lat, marker.lng], { icon: makeIcon(marker.category) })
                .bindPopup(popupHtml(marker))
                .addTo(layer);
        });

        Object.keys(layers).forEach(function (category) {
            if (active[category]) {
                layers[category].addTo(map);
            } else {
                map.removeLayer(layers[category]);
            }
        });
    }


    function buildControl() {
        const box = document.createElement("div");
        box.className = "kumbh-data-control";

        let html = '<div class="kdc-title">Kumbh Data</div>';

        Object.keys(STYLES).forEach(function (category) {
            const style = STYLES[category];
            const count = allMarkers.filter(function (m) {
                return m.category === category;
            }).length;

            html += '<label class="kdc-row' + (count ? "" : " kdc-empty") + '">' +
                    '<input type="checkbox" data-cat="' + category + '"' +
                    (active[category] && count ? " checked" : "") +
                    (count ? "" : " disabled") + '>' +
                    '<span class="kdc-dot" style="background:' + style.color + '"></span>' +
                    '<span class="kdc-label">' + style.label + '</span>' +
                    '<span class="kdc-count">' + count + '</span>' +
                    '</label>';
        });

        box.innerHTML = html;

        box.addEventListener("change", function (event) {
            const category = event.target.getAttribute("data-cat");
            if (!category) return;

            active[category] = event.target.checked;
            render();
        });

        // Stop map drag/zoom firing when interacting with the panel.
        ["mousedown", "dblclick", "wheel"].forEach(function (type) {
            box.addEventListener(type, function (e) { e.stopPropagation(); });
        });

        document.body.appendChild(box);
    }


    // -----------------------------------------------------
    // Deep links
    //   /map/?city=Nashik&category=hotel   (from a result page)
    //   /map/?lat=..&lng=..&name=..        (from a saved place)
    // -----------------------------------------------------

    function applyFocus() {
        const lat = parseFloat(CONFIG.focusLat);
        const lng = parseFloat(CONFIG.focusLng);

        if (!isNaN(lat) && !isNaN(lng)) {
            map.setView([lat, lng], 16);

            L.popup()
                .setLatLng([lat, lng])
                .setContent(
                    '<div class="kdp-popup"><h6>' +
                    esc(CONFIG.focusName || "Saved place") +
                    '</h6></div>'
                )
                .openOn(map);

            return;
        }

        if (CONFIG.focusCategory && STYLES[CONFIG.focusCategory]) {
            Object.keys(active).forEach(function (key) {
                active[key] = key === CONFIG.focusCategory;
            });
        }

        if (CONFIG.focusCity) {
            const inCity = allMarkers.filter(function (m) {
                return m.city &&
                       m.city.toLowerCase() === CONFIG.focusCity.toLowerCase();
            });

            if (inCity.length) {
                const bounds = L.latLngBounds(inCity.map(function (m) {
                    return [m.lat, m.lng];
                }));

                map.fitBounds(bounds, { padding: [60, 60], maxZoom: 14 });

                if (typeof toast === "function") {
                    toast("Showing " + inCity.length + " places in " + CONFIG.focusCity);
                }
            }
        }
    }


    // -----------------------------------------------------
    // Load
    // -----------------------------------------------------

    async function load() {
        try {
            const response = await fetch(DATA_URL);
            const data = await response.json();

            if (!data || !data.success) throw new Error("bad response");

            allMarkers = data.markers || [];

            buildControl();
            applyFocus();
            render();

            if (typeof toast === "function" && allMarkers.length) {
                toast(allMarkers.length + " Kumbh places loaded");
            }

        } catch (error) {
            console.warn("Kumbh data layer unavailable:", error);

            if (typeof toast === "function") {
                toast("Project map data unavailable. Is the server running?");
            }
        }
    }


    function init() {
        document.addEventListener("click", onPopupClick);
        load();
    }


    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }

})();
