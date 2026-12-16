import html
from math import radians, sin, cos, asin, sqrt

import streamlit as st
import requests
from streamlit_js_eval import get_geolocation

# --- CONFIGURATION ---
st.set_page_config(page_title="Jom Makan - Malaysia Food Finder", page_icon="🍽️", layout="wide")

# 🔑 API key is read from Streamlit secrets, NOT hardcoded.
# Local dev:  create .streamlit/secrets.toml with:  GOOGLE_API_KEY = "your-key"
# Streamlit Cloud:  set it under App settings -> Secrets.
try:
    GOOGLE_API_KEY = st.secrets.get("GOOGLE_API_KEY", "")
except Exception:
    # No secrets.toml present at all (e.g. fresh local run).
    GOOGLE_API_KEY = ""

# Map each search type to the most appropriate Google Places "type".
# (Mamak / Kopitiam / Hawker have no dedicated type, so we lean on the keyword.)
PLACE_TYPE = {
    "Restaurant": "restaurant",
    "Cafe": "cafe",
    "Mamak": "restaurant",
    "Kopitiam": "cafe",
    "Hawker Center": "restaurant",
}

# Minimum rating to display (travelers want the good spots).
MIN_RATING = 3.0

# --- CUSTOM CSS FOR MOBILE FRIENDLY CARDS ---
st.markdown("""
    <style>
    .restaurant-card {
        background-color: #ffffff;
        padding: 20px;
        border-radius: 12px;
        margin-bottom: 15px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        border-left: 6px solid #ff4b4b;
    }
    .restaurant-card h3 {
        margin: 0 0 10px 0;
        color: #333;
    }
    .rating-badge {
        background-color: #e6f4ea;
        color: #137333;
        padding: 5px 10px;
        border-radius: 15px;
        font-weight: bold;
        font-size: 0.9em;
        white-space: nowrap;
    }
    .dist-badge {
        color: #ff4b4b;
        font-weight: bold;
    }
    .btn-waze {
        background-color: #FECE31;
        color: black;
        border: none;
        padding: 10px 20px;
        border-radius: 8px;
        font-weight: bold;
        cursor: pointer;
        text-decoration: none;
        display: inline-block;
    }
    .btn-google {
        background-color: #4285F4;
        color: white;
        border: none;
        padding: 10px 20px;
        border-radius: 8px;
        font-weight: bold;
        cursor: pointer;
        text-decoration: none;
        display: inline-block;
        margin-right: 10px;
    }
    </style>
    """, unsafe_allow_html=True)

# --- HEADER ---
st.title("🍽️ Jom Makan Nearby")
st.markdown("For travelers & sales teams: Find **Open** & **High Rated** food spots instantly.")

# --- SIDEBAR: SEARCH SETTINGS ---
with st.sidebar:
    st.header("Search Settings")

    search_type = st.selectbox(
        "Looking for?",
        ["Restaurant", "Cafe", "Mamak", "Kopitiam", "Hawker Center"]
    )

    # Specific Cuisine Filters
    cuisine_type = "All"
    if search_type in ["Restaurant", "Cafe"]:
        cuisine_type = st.radio(
            "Cuisine / Type:",
            ["All", "Malay", "Chinese", "Indian", "Halal", "Western", "Thai"],
            index=0
        )

    radius_km = st.slider("Distance (KM)", 1, 10, 5)

# --- GPS LOGIC ---
loc = get_geolocation()

# Default to KLCC if GPS fails (for testing)
user_lat, user_lon = 3.1579, 101.7116
gps_available = False

if loc:
    user_lat = loc['coords']['latitude']
    user_lon = loc['coords']['longitude']
    gps_available = True
    st.success(f"✅ Location Found: {user_lat:.4f}, {user_lon:.4f}")
else:
    # Only shown until the browser returns a fix.
    st.warning("⚠️ GPS not detected yet. Using Default Location (KLCC). "
               "Please 'Allow' location access if prompted.")

st.divider()


# --- HELPER: distance between two lat/lon points (km) ---
def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0  # Earth radius in km
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(a))


# --- FUNCTION: GOOGLE PLACES SEARCH ---
def search_google_maps(lat, lon, radius, keyword, category):
    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"

    # Build the search term (e.g., "Malay Restaurant")
    final_keyword = keyword
    if category != "All":
        final_keyword = f"{category} {keyword}"

    params = {
        "location": f"{lat},{lon}",
        "radius": radius * 1000,
        "keyword": final_keyword.lower(),
        "type": PLACE_TYPE.get(keyword, "restaurant"),
        "opennow": "true",  # Crucial for travelers!
        "key": GOOGLE_API_KEY,
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        # Surface real API errors (billing, quota, key restrictions, etc.)
        if data.get('status') not in ("OK", "ZERO_RESULTS"):
            st.error(f"⚠️ API Error: {data.get('status')}")
            if data.get('error_message'):
                st.error(f"Details: {data.get('error_message')}")
            return []

        return data.get('results', [])
    except requests.exceptions.Timeout:
        st.error("Connection timed out while contacting Google Maps. Please try again.")
        return []
    except Exception as e:
        st.error(f"Connection Error: {e}")
        return []


# --- MAIN UI ---
if st.button("🔍 Find Food Nearby", type="primary"):

    if not GOOGLE_API_KEY:
        st.error("🚨 No Google API key configured. Add GOOGLE_API_KEY to your Streamlit secrets.")
    else:
        with st.spinner("Searching for the best spots..."):
            results = search_google_maps(user_lat, user_lon, radius_km, search_type, cuisine_type)

            # Keep only decently-rated places.
            valid_results = [r for r in results if r.get('rating', 0) >= MIN_RATING]

            # Attach distance from the user and sort nearest-first.
            for r in valid_results:
                p = r.get('geometry', {}).get('location', {})
                r['_dist_km'] = haversine_km(user_lat, user_lon, p.get('lat', user_lat), p.get('lng', user_lon))
            valid_results.sort(key=lambda r: r['_dist_km'])

            if not valid_results:
                st.warning(f"No open places found for **{cuisine_type} {search_type}** within {radius_km}km.")
                st.write("Tip: Try increasing the distance or selecting 'All' cuisines.")
            else:
                st.write(f"Found **{len(valid_results)}** places (nearest first):")

                for place in valid_results:
                    name = html.escape(str(place.get('name', 'Unknown')))
                    rating = place.get('rating', 'N/A')
                    total_ratings = place.get('user_ratings_total', 0)
                    address = html.escape(str(place.get('vicinity', 'No address')))
                    dist_km = place['_dist_km']

                    place_lat = place['geometry']['location']['lat']
                    place_lng = place['geometry']['location']['lng']

                    # Links
                    waze_url = f"https://waze.com/ul?ll={place_lat},{place_lng}&navigate=yes"
                    google_url = (
                        f"https://www.google.com/maps/search/?api=1"
                        f"&query={place_lat},{place_lng}&query_place_id={place.get('place_id')}"
                    )

                    # Render Card using HTML
                    st.markdown(f"""
                    <div class="restaurant-card">
                        <div style="display:flex; justify-content:space-between; align-items:flex-start;">
                            <h3>{name}</h3>
                            <span class="rating-badge">⭐ {rating} ({total_ratings})</span>
                        </div>
                        <p style="color:#666; margin-bottom:15px;">
                            📍 {address} &nbsp;·&nbsp; <span class="dist-badge">{dist_km:.1f} km away</span>
                        </p>
                        <a href="{google_url}" target="_blank" class="btn-google">🗺️ Maps</a>
                        <a href="{waze_url}" target="_blank" class="btn-waze">🚗 Waze</a>
                    </div>
                    """, unsafe_allow_html=True)
