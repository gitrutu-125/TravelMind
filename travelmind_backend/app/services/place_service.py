import asyncio
import copy
import logging
import time
from typing import Any

import httpx

from app.config import settings
from app.services.google_places_service import enrich_places_with_google


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# PROVIDER CONFIGURATION
# ---------------------------------------------------------

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

GEOAPIFY_ENDPOINT = "https://api.geoapify.com/v2/places"

DEFAULT_RADIUS_METERS = 10000
MAX_SEARCH_RADIUS_METERS = 20000

MIN_PLACES_BEFORE_EXPANDING = 12

GEOAPIFY_DEFAULT_LIMIT = 100

# Separate category searches prevent a large accommodation category from
# consuming the entire Geoapify result limit.
GEOAPIFY_CATEGORY_SEARCHES = [
    (
        "food",
        "catering.restaurant,catering.cafe,catering.fast_food,catering.food_court",
        25
    ),
    (
        "accommodation",
        "accommodation",
        15
    ),
    (
        "attraction",
        "tourism.attraction,tourism.sights,entertainment.museum",
        20
    ),
    (
        "viewpoint",
        "tourism.attraction.viewpoint",
        10
    ),
    (
        "nature",
        "beach,natural",
        15
    ),
    (
        "park",
        "leisure.park",
        10
    ),
    (
        "other",
        "entertainment,heritage",
        5
    ),
]

CLIENT_TIMEOUT = httpx.Timeout(
    connect=12.0,
    read=40.0,
    write=15.0,
    pool=10.0,
)

GEOAPIFY_TIMEOUT = httpx.Timeout(
    connect=10.0,
    read=25.0,
    write=10.0,
    pool=10.0,
)

CACHE_TTL_SECONDS = 1800


# ---------------------------------------------------------
# CACHE AND REQUEST LOCK
# ---------------------------------------------------------

_PLACE_CACHE: dict[
    tuple[float, float, int],
    tuple[float, dict[str, Any]]
] = {}

_REQUEST_LOCK = asyncio.Lock()


# ---------------------------------------------------------
# COMMON HELPERS
# ---------------------------------------------------------

def _make_cache_key(
    latitude: float,
    longitude: float,
    radius_meters: int,
) -> tuple[float, float, int]:

    return (
        round(latitude, 4),
        round(longitude, 4),
        radius_meters,
    )


def _get_cached_result(
    cache_key: tuple[float, float, int]
) -> dict[str, Any] | None:

    cached = _PLACE_CACHE.get(cache_key)

    if cached is None:
        return None

    saved_time, result = cached

    if time.monotonic() - saved_time > CACHE_TTL_SECONDS:
        _PLACE_CACHE.pop(cache_key, None)
        return None

    result_copy = copy.deepcopy(result)
    result_copy["cached"] = True

    return result_copy


def _save_cache(
    cache_key: tuple[float, float, int],
    result: dict[str, Any],
) -> None:

    current_time = time.monotonic()

    expired_keys = [
        key
        for key, (saved_time, _) in _PLACE_CACHE.items()
        if current_time - saved_time > CACHE_TTL_SECONDS
    ]

    for key in expired_keys:
        _PLACE_CACHE.pop(key, None)

    if len(_PLACE_CACHE) >= 200:
        _PLACE_CACHE.clear()

    _PLACE_CACHE[cache_key] = (
        current_time,
        copy.deepcopy(result),
    )


def _category_counts(
    places: list[dict[str, Any]]
) -> dict[str, int]:

    counts: dict[str, int] = {}

    for place in places:
        category = place.get("category", "other")
        counts[category] = counts.get(category, 0) + 1

    return counts



def _balance_places(
    places: list[dict[str, Any]],
    maximum: int = GEOAPIFY_DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Prefer a mix of categories, then fill remaining slots if needed."""

    if maximum <= 0 or not places:
        return []

    quotas = {
        "food": 25,
        "accommodation": 15,
        "attraction": 20,
        "historic_attraction": 10,
        "viewpoint": 10,
        "beach": 8,
        "natural_attraction": 5,
        "park": 5,
        "other": 2,
    }

    # Scale quotas when the configured overall limit is below 100.
    scale = maximum / 100
    scaled_quotas = {
        category: max(1, int(round(quota * scale)))
        for category, quota in quotas.items()
    }

    selected: list[dict[str, Any]] = []
    selected_keys: set[tuple[Any, ...]] = set()
    category_selected: dict[str, int] = {}

    def place_key(place: dict[str, Any]) -> tuple[Any, ...]:
        provider_id = place.get("geoapify_id")
        if provider_id:
            return ("provider", str(provider_id))

        osm_id = place.get("osm_id")
        osm_type = place.get("osm_type")
        if osm_id is not None:
            return ("osm", str(osm_type), str(osm_id))

        return (
            str(place.get("name", "")).strip().lower(),
            round(float(place.get("latitude", 0)), 5),
            round(float(place.get("longitude", 0)), 5),
        )

    # First pass: respect category quotas.
    for place in places:
        if len(selected) >= maximum:
            break

        category = place.get("category", "other")
        quota = scaled_quotas.get(category, scaled_quotas.get("other", 1))
        if category_selected.get(category, 0) >= quota:
            continue

        key = place_key(place)
        if key in selected_keys:
            continue

        selected.append(place)
        selected_keys.add(key)
        category_selected[category] = category_selected.get(category, 0) + 1

    # Second pass: use remaining slots rather than returning too few places.
    for place in places:
        if len(selected) >= maximum:
            break

        key = place_key(place)
        if key in selected_keys:
            continue

        selected.append(place)
        selected_keys.add(key)

    return selected


def _unavailable_result(
    latitude: float,
    longitude: float,
    radius_meters: int,
    message: str,
) -> dict[str, Any]:

    return {
        "status": "unavailable",
        "source": "OpenStreetMap + Geoapify",
        "total_places": 0,
        "search_radius_meters": radius_meters,
        "search_center": {
            "latitude": latitude,
            "longitude": longitude,
        },
        "category_counts": {},
        "places": [],
        "cached": False,
        "message": message,
        "data_note": (
            "Live place discovery was temporarily unavailable. "
            "The itinerary can still be generated, but verified "
            "place recommendations are not available for this request."
        ),
        "attribution": "© OpenStreetMap contributors / Geoapify",
    }


# ---------------------------------------------------------
# OPENSTREETMAP HELPERS
# ---------------------------------------------------------

def _get_coordinates(
    element: dict[str, Any]
) -> tuple[float, float] | None:

    if element.get("lat") is not None and element.get("lon") is not None:
        return float(element["lat"]), float(element["lon"])

    center = element.get("center")

    if (
        center
        and center.get("lat") is not None
        and center.get("lon") is not None
    ):
        return float(center["lat"]), float(center["lon"])

    return None


def _get_category(tags: dict[str, Any]) -> str:

    tourism = tags.get("tourism", "")
    amenity = tags.get("amenity", "")
    natural = tags.get("natural", "")

    if tourism in {
        "hotel",
        "guest_house",
        "hostel",
        "motel",
        "apartment",
    }:
        return "accommodation"

    if amenity in {
        "restaurant",
        "cafe",
        "fast_food",
        "food_court",
    }:
        return "food"

    if natural == "beach":
        return "beach"

    if tourism == "viewpoint":
        return "viewpoint"

    if natural == "cliff":
        return "natural_attraction"

    if tourism in {
        "attraction",
        "museum",
        "theme_park",
        "zoo",
        "gallery",
    }:
        return "attraction"

    if tags.get("historic"):
        return "historic_attraction"

    if tags.get("leisure") == "park":
        return "park"

    return "other"


def _format_place(
    element: dict[str, Any]
) -> dict[str, Any] | None:

    tags = element.get("tags", {})

    name = tags.get("name") or tags.get("name:en")

    if not name:
        return None

    coordinates = _get_coordinates(element)

    if coordinates is None:
        return None

    latitude, longitude = coordinates
    category = _get_category(tags)

    address_parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb"),
        tags.get("addr:city"),
        tags.get("addr:state"),
    ]

    address = ", ".join(
        str(part)
        for part in address_parts
        if part
    )

    osm_type = element.get("type", "unknown")
    osm_id = element.get("id")

    return {
        "name": name,
        "category": category,
        "address": address or None,
        "latitude": latitude,
        "longitude": longitude,
        "osm_type": osm_type,
        "osm_id": osm_id,
        "map_url": (
            f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
            if osm_id else (
                f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}"
            )
        ),
        "google_maps_url": (
            f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}"
        ),
        "website": (
            tags.get("website")
            or tags.get("contact:website")
        ),
        "phone": (
            tags.get("phone")
            or tags.get("contact:phone")
        ),
        "rating": None,
        "review_count": None,
        "price": None,
        "estimated_price": None,
        "price_information": (
            "Not available from OpenStreetMap"
        ),
        "opening_hours": tags.get("opening_hours"),
        "sunset_suitability": (
            "Possible viewpoint or beach; sunset suitability "
            "has not been verified"
            if category in {
                "viewpoint",
                "beach",
                "natural_attraction",
            }
            else None
        ),
        "data_source": "OpenStreetMap",
    }


def _build_query(
    latitude: float,
    longitude: float,
    radius_meters: int,
) -> str:

    return f"""
    [out:json][timeout:30];

    (
      nwr(around:{radius_meters},{latitude},{longitude})
        ["name"]
        ["tourism"~"attraction|viewpoint|hotel|guest_house|hostel|motel|apartment|museum|theme_park|zoo|gallery"];

      nwr(around:{radius_meters},{latitude},{longitude})
        ["name"]
        ["amenity"~"restaurant|cafe|fast_food|food_court"];

      nwr(around:{radius_meters},{latitude},{longitude})
        ["name"]
        ["natural"~"beach|cliff"];

      nwr(around:{radius_meters},{latitude},{longitude})
        ["name"]
        ["historic"];

      nwr(around:{radius_meters},{latitude},{longitude})
        ["name"]
        ["leisure"="park"];
    );

    out center tags;
    """


def _parse_places(
    data: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, int]]:

    elements = data.get("elements", [])

    places = []
    seen = set()

    for element in elements:
        place = _format_place(element)

        if not place:
            continue

        unique_key = (
            place["osm_type"],
            place["osm_id"],
        )

        if unique_key in seen:
            continue

        seen.add(unique_key)
        places.append(place)

    return places, _category_counts(places)


async def _request_overpass(
    client: httpx.AsyncClient,
    endpoint: str,
    query: str,
) -> dict[str, Any]:

    response = await client.post(
        endpoint,
        data={"data": query},
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise ValueError("Invalid Overpass response format")

    if not isinstance(data.get("elements", []), list):
        raise ValueError("Invalid Overpass elements")

    return data


async def _discover_with_overpass(
    latitude: float,
    longitude: float,
    radius_meters: int,
) -> dict[str, Any] | None:
    """
    Return a successful Overpass result.
    Return None if all endpoints fail or no named places are found.
    """

    expanded_radius = min(
        radius_meters * 2,
        MAX_SEARCH_RADIUS_METERS,
    )

    search_radii = [radius_meters]

    if expanded_radius > radius_meters:
        search_radii.append(expanded_radius)

    headers = {
        "User-Agent": (
            "TravelMind/1.0 "
            "(FastAPI travel planning application)"
        ),
        "Accept": "application/json",
    }

    best_result = None

    async with httpx.AsyncClient(
        timeout=CLIENT_TIMEOUT,
        headers=headers,
    ) as client:

        for endpoint in OVERPASS_ENDPOINTS:

            logger.info(
                "Trying Overpass endpoint: %s",
                endpoint,
            )

            for radius in search_radii:

                query = _build_query(
                    latitude,
                    longitude,
                    radius,
                )

                try:
                    data = await _request_overpass(
                        client,
                        endpoint,
                        query,
                    )

                    places, category_counts = _parse_places(data)
                    places = _balance_places(places, maximum=GEOAPIFY_DEFAULT_LIMIT)
                    category_counts = _category_counts(places)

                    logger.info(
                        "Overpass found %s places at radius %s",
                        len(places),
                        radius,
                    )

                    if not places:
                        continue

                    result = {
                        "status": "success",
                        "source": "OpenStreetMap",
                        "provider_endpoint": endpoint,
                        "total_places": len(places),
                        "search_radius_meters": radius,
                        "search_center": {
                            "latitude": latitude,
                            "longitude": longitude,
                        },
                        "category_counts": category_counts,
                        "places": places,
                        "cached": False,
                        "message": "Places discovered successfully.",
                        "data_note": (
                            "Place information depends on OpenStreetMap "
                            "coverage. Ratings, review counts and exact "
                            "prices are not supplied by this service."
                        ),
                        "attribution": "© OpenStreetMap contributors",
                    }

                    if (
                        best_result is None
                        or len(places) > best_result["total_places"]
                    ):
                        best_result = result

                    if len(places) >= MIN_PLACES_BEFORE_EXPANDING:
                        return result

                except httpx.TimeoutException:
                    logger.warning(
                        "Overpass timed out: %s at radius %s",
                        endpoint,
                        radius,
                    )
                    break

                except httpx.HTTPStatusError as exc:
                    logger.warning(
                        "Overpass endpoint %s returned HTTP %s",
                        endpoint,
                        exc.response.status_code,
                    )
                    break

                except (httpx.RequestError, ValueError):
                    logger.exception(
                        "Could not process Overpass response from %s",
                        endpoint,
                    )
                    break

    return best_result


# ---------------------------------------------------------
# GEOAPIFY HELPERS
# ---------------------------------------------------------

def _geoapify_category(categories: list[str]) -> str:
    """
    Convert Geoapify categories into TravelMind categories.
    """

    category_set = {
        str(category).strip().lower()
        for category in categories
    }

    category_text = " ".join(category_set)

    # Accommodation
    if any(
        category.startswith("accommodation")
        for category in category_set
    ):
        return "accommodation"

    # Food places
    if any(
        category.startswith("catering")
        for category in category_set
    ):
        return "food"

    # Beaches
    if any(
        category.startswith("beach")
        for category in category_set
    ):
        return "beach"

    # Viewpoints
    if "tourism.attraction.viewpoint" in category_set:
        return "viewpoint"

    # Historical places and museums
    if (
        "heritage" in category_set
        or "heritage.unesco" in category_set
        or "entertainment.museum" in category_set
        or any(
            category.startswith("tourism.sights")
            for category in category_set
        )
    ):
        return "historic_attraction"

    # Parks
    if any(
        category.startswith("leisure.park")
        for category in category_set
    ):
        return "park"

    # Natural attractions
    if any(
        category.startswith("natural")
        for category in category_set
    ):
        return "natural_attraction"

    # General tourist attractions
    if any(
        category.startswith("tourism.attraction")
        or category == "tourism"
        for category in category_set
    ):
        return "attraction"

    # Other entertainment
    if any(
        category.startswith("entertainment")
        for category in category_set
    ):
        return "attraction"

    return "other"


def _format_geoapify_place(
    feature: dict[str, Any]
) -> dict[str, Any] | None:
    """
    Convert a Geoapify feature into the TravelMind place format.
    """

    properties = feature.get("properties", {})

    name = (
        properties.get("name")
        or properties.get("address_line1")
    )

    if not name:
        return None

    geometry = feature.get("geometry", {})
    coordinates = geometry.get("coordinates", [])

    if (
        not isinstance(coordinates, list)
        or len(coordinates) < 2
    ):
        return None

    try:
        longitude = float(
            properties.get("lon", coordinates[0])
        )
        latitude = float(
            properties.get("lat", coordinates[1])
        )
    except (TypeError, ValueError):
        return None

    raw_categories = properties.get("categories", [])

    if isinstance(raw_categories, str):
        categories = [raw_categories]
    elif isinstance(raw_categories, list):
        categories = [
            str(category)
            for category in raw_categories
        ]
    else:
        categories = []

    category = _geoapify_category(categories)

    address = (
        properties.get("formatted")
        or properties.get("address_line2")
    )

    datasource = properties.get("datasource", {})
    raw_data = datasource.get("raw", {})

    osm_id = (
        raw_data.get("osm_id")
        or raw_data.get("id")
    )

    osm_type = (
        raw_data.get("osm_type")
        or raw_data.get("type")
        or "unknown"
    )

    osm_map_url = None
    if osm_id and str(osm_type) in {
        "node",
        "way",
        "relation",
    }:
        osm_map_url = (
            f"https://www.openstreetmap.org/"
            f"{osm_type}/{osm_id}"
        )

    # Geoapify records do not always include an OSM object ID.
    # Coordinates still allow a useful Google Maps link.
    map_url = (
        f"https://www.google.com/maps/search/?api=1"
        f"&query={latitude},{longitude}"
    )

    website = (
        properties.get("website")
        or properties.get("contact", {}).get("website")
        or raw_data.get("website")
    )

    phone = (
        properties.get("phone")
        or properties.get("contact", {}).get("phone")
        or raw_data.get("phone")
    )

    opening_hours = (
        properties.get("opening_hours")
        or raw_data.get("opening_hours")
    )

    return {
        "name": name,
        "category": category,
        "address": address,
        "latitude": latitude,
        "longitude": longitude,
        "osm_type": osm_type,
        "osm_id": osm_id,
        "geoapify_id": properties.get("place_id"),
        "map_url": map_url,
        "osm_map_url": osm_map_url,
        "google_maps_url": map_url,
        "website": website,
        "phone": phone,

        # Do not invent ratings or prices.
        "rating": None,
        "review_count": None,
        "price": None,
        "estimated_price": None,

        "price_information": (
            "Exact prices are not supplied by Geoapify Places API"
        ),

        "opening_hours": opening_hours,

        "sunset_suitability": (
            "Possible viewpoint or beach; sunset suitability "
            "has not been verified"
            if category in {
                "viewpoint",
                "beach",
                "natural_attraction",
            }
            else None
        ),

        "data_source": "Geoapify",
        "provider_categories": categories,
    }


def _parse_geoapify_places(
    data: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, int]]:

    features = data.get("features", [])

    if not isinstance(features, list):
        raise ValueError("Invalid Geoapify features")

    places = []
    seen = set()

    for feature in features:

        if not isinstance(feature, dict):
            continue

        place = _format_geoapify_place(feature)

        if not place:
            continue

        unique_key = (
            place.get("geoapify_id")
            or (
                place.get("name"),
                round(place["latitude"], 5),
                round(place["longitude"], 5),
            )
        )

        if unique_key in seen:
            continue

        seen.add(unique_key)
        places.append(place)

    return places, _category_counts(places)


async def _discover_with_geoapify(
    client: httpx.AsyncClient,
    latitude: float,
    longitude: float,
    radius_meters: int,
) -> dict[str, Any] | None:
    """
    Search Geoapify by category so accommodation cannot dominate the
    result limit. Results are merged, deduplicated and capped.
    """

    api_key = settings.GEOAPIFY_API_KEY

    if not api_key:
        logger.warning(
            "Geoapify API key is not configured. "
            "Skipping Geoapify fallback."
        )
        return None

    configured_limit = getattr(
        settings,
        "GEOAPIFY_PLACES_LIMIT",
        GEOAPIFY_DEFAULT_LIMIT,
    )

    try:
        overall_limit = max(1, min(int(configured_limit), 100))
    except (TypeError, ValueError):
        overall_limit = GEOAPIFY_DEFAULT_LIMIT

    # Scale category limits proportionally if the configured total is lower.
    base_total = sum(item[2] for item in GEOAPIFY_CATEGORY_SEARCHES)
    category_limits = []
    remaining = overall_limit

    for index, (label, categories, base_limit) in enumerate(
        GEOAPIFY_CATEGORY_SEARCHES
    ):
        if index == len(GEOAPIFY_CATEGORY_SEARCHES) - 1:
            category_limit = max(1, remaining)
        else:
            category_limit = max(
                1,
                int(round(overall_limit * base_limit / base_total)),
            )
            remaining -= category_limit

        category_limits.append((label, categories, category_limit))

    merged_places: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    request_succeeded = False

    for label, categories, category_limit in category_limits:
        params = {
            "categories": categories,
            "filter": (
                f"circle:{longitude},{latitude},{radius_meters}"
            ),
            "bias": f"proximity:{longitude},{latitude}",
            "limit": category_limit,
            "lang": "en",
            "apiKey": api_key,
        }

        try:
            response = await client.get(
                GEOAPIFY_ENDPOINT,
                params=params,
            )
            response.raise_for_status()

            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Invalid Geoapify response format")

            places, _ = _parse_geoapify_places(data)
            request_succeeded = True

            added_count = 0
            for place in places:
                key = (
                    place.get("geoapify_id")
                    or (
                        place.get("name", "").strip().lower(),
                        round(place["latitude"], 5),
                        round(place["longitude"], 5),
                    )
                )

                if key in seen:
                    continue

                seen.add(key)
                merged_places.append(place)
                added_count += 1

            logger.info(
                "Geoapify category '%s' returned %s places; "
                "%s new unique places added.",
                label,
                len(places),
                added_count,
            )

        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Geoapify category '%s' returned HTTP %s: %s",
                label,
                exc.response.status_code,
                exc.response.text[:300],
            )

        except httpx.TimeoutException:
            logger.warning(
                "Geoapify category '%s' request timed out.",
                label,
            )

        except (httpx.RequestError, ValueError):
            logger.exception(
                "Could not process Geoapify category '%s'.",
                label,
            )

    if not request_succeeded or not merged_places:
        logger.warning("Geoapify did not return any usable named places.")
        return None

    balanced_places = _balance_places(
        merged_places,
        maximum=overall_limit,
    )
    category_counts = _category_counts(balanced_places)

    logger.info(
        "Geoapify returned %s balanced places. Category counts: %s",
        len(balanced_places),
        category_counts,
    )

    return {
        "status": "success",
        "source": "Geoapify",
        "total_places": len(balanced_places),
        "search_radius_meters": radius_meters,
        "search_center": {
            "latitude": latitude,
            "longitude": longitude,
        },
        "category_counts": category_counts,
        "places": balanced_places,
        "cached": False,
        "message": (
            "Places discovered successfully using Geoapify."
        ),
        "data_note": (
            "Place information depends on Geoapify data coverage. "
            "Ratings, review counts and exact prices are not "
            "guaranteed to be available from this provider. "
            "Map links use the returned place coordinates."
        ),
        "attribution": "Geoapify",
    }


# ---------------------------------------------------------
# MAIN PLACE DISCOVERY FUNCTION
# ---------------------------------------------------------


async def discover_places(
    latitude: float,
    longitude: float,
    radius_meters: int = DEFAULT_RADIUS_METERS,
) -> dict[str, Any]:
    """
    Discover named places around a verified destination.

    Provider order:
    1. OpenStreetMap Overpass
    2. Geoapify Places API
    3. Graceful unavailable response

    Google Places enrichment:
    - Ratings
    - Review counts
    - Available price levels
    - Google Maps links
    - Website and phone where available

    Includes:
    - Radius expansion
    - In-memory caching
    - Sequential provider requests
    - Duplicate removal
    - Consistent TravelMind place format
    """

    if not (-90 <= latitude <= 90):
        raise ValueError("Invalid latitude")

    if not (-180 <= longitude <= 180):
        raise ValueError("Invalid longitude")

    if not (1000 <= radius_meters <= 50000):
        raise ValueError("Radius must be between 1 km and 50 km")

    async with _REQUEST_LOCK:

        cache_key = _make_cache_key(
            latitude,
            longitude,
            radius_meters,
        )

        cached_result = _get_cached_result(cache_key)

        if cached_result is not None:
            logger.info(
                "Returning cached place results for %s, %s",
                latitude,
                longitude,
            )
            return cached_result

        logger.info(
            "Starting place discovery for %s, %s",
            latitude,
            longitude,
        )

        # -------------------------------------------------
        # 1. TRY OPENSTREETMAP FIRST
        # -------------------------------------------------

        best_result = await _discover_with_overpass(
            latitude,
            longitude,
            radius_meters,
        )

        if best_result is not None and best_result["total_places"] > 0:

            logger.info(
                "Enriching OpenStreetMap places with Google Places data."
            )

            try:
                best_result["places"] = await enrich_places_with_google(
                    places=best_result["places"],
                    latitude=latitude,
                    longitude=longitude,
                )

                best_result["source"] = "OpenStreetMap + Google Places"

                best_result["category_counts"] = _category_counts(
                    best_result["places"]
                )

                best_result["total_places"] = len(
                    best_result["places"]
                )

                best_result["data_note"] = (
                    "Place discovery uses OpenStreetMap. "
                    "Ratings, review counts and available price levels "
                    "are enriched from matching Google Places records. "
                    "Exact restaurant bills, hotel rates and attraction "
                    "ticket prices are not guaranteed."
                )

            except Exception:
                logger.exception(
                    "Google Places enrichment failed for OpenStreetMap results. "
                    "Returning original place information."
                )

                best_result["data_note"] = (
                    "Place information was retrieved from OpenStreetMap. "
                    "Google Places enrichment was unavailable. "
                    "Ratings and exact prices may not be available."
                )

            _save_cache(
                cache_key,
                best_result,
            )

            return best_result

        logger.warning(
            "Overpass did not provide places. "
            "Trying Geoapify fallback."
        )

        # -------------------------------------------------
        # 2. TRY GEOAPIFY
        # -------------------------------------------------

        expanded_radius = min(
            radius_meters * 2,
            MAX_SEARCH_RADIUS_METERS,
        )

        search_radii = [radius_meters]

        if expanded_radius > radius_meters:
            search_radii.append(expanded_radius)

        async with httpx.AsyncClient(
            timeout=GEOAPIFY_TIMEOUT,
            headers={
                "User-Agent": "TravelMind/1.0",
                "Accept": "application/json",
            },
        ) as client:

            for radius in search_radii:

                geoapify_result = await _discover_with_geoapify(
                    client=client,
                    latitude=latitude,
                    longitude=longitude,
                    radius_meters=radius,
                )

                if (
                    geoapify_result is not None
                    and geoapify_result["total_places"] > 0
                ):

                    logger.info(
                        "Enriching Geoapify places with Google Places data."
                    )

                    try:
                        geoapify_result["places"] = (
                            await enrich_places_with_google(
                                places=geoapify_result["places"],
                                latitude=latitude,
                                longitude=longitude,
                            )
                        )

                        geoapify_result["source"] = (
                            "Geoapify + Google Places"
                        )

                        geoapify_result["category_counts"] = (
                            _category_counts(geoapify_result["places"])
                        )

                        geoapify_result["total_places"] = len(
                            geoapify_result["places"]
                        )

                        geoapify_result["data_note"] = (
                            "Place discovery uses Geoapify. "
                            "Ratings, review counts and available price levels "
                            "are enriched from matching Google Places records. "
                            "Exact restaurant bills, hotel rates and attraction "
                            "ticket prices are not guaranteed."
                        )

                    except Exception:
                        logger.exception(
                            "Google Places enrichment failed for Geoapify results. "
                            "Returning original place information."
                        )

                        geoapify_result["data_note"] = (
                            "Place information was retrieved from Geoapify. "
                            "Google Places enrichment was unavailable. "
                            "Ratings and exact prices may not be available."
                        )

                    _save_cache(
                        cache_key,
                        geoapify_result,
                    )

                    return geoapify_result

        # -------------------------------------------------
        # 3. BOTH PROVIDERS FAILED
        # -------------------------------------------------

        logger.error(
            "Both Overpass and Geoapify failed for %s, %s",
            latitude,
            longitude,
        )

        return _unavailable_result(
            latitude,
            longitude,
            radius_meters,
            (
                "OpenStreetMap and Geoapify could not provide "
                "place results at this time. Your itinerary "
                "will still be generated."
            ),
        )
