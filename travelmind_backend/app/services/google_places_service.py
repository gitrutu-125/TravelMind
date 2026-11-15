
import logging
import math
import re
from difflib import SequenceMatcher
from typing import Any

import httpx

from app.config import settings


logger = logging.getLogger(__name__)

GOOGLE_TEXT_SEARCH_URL = (
    "https://places.googleapis.com/v1/places:searchText"
)

GOOGLE_TIMEOUT = httpx.Timeout(
    connect=10.0,
    read=20.0,
    write=10.0,
    pool=10.0,
)

# Limit enrichment to control API usage.
MAX_GOOGLE_ENRICHMENTS = 10

PRICE_LEVEL_LABELS = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "Inexpensive",
    "PRICE_LEVEL_MODERATE": "Moderate",
    "PRICE_LEVEL_EXPENSIVE": "Expensive",
    "PRICE_LEVEL_VERY_EXPENSIVE": "Very expensive",
}


def _normalise_name(value: str) -> str:
    """Normalize names before comparing provider results."""

    value = str(value or "").lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return " ".join(value.split())


def _name_similarity(first: str, second: str) -> float:
    """Compare two place names conservatively."""

    first_normal = _normalise_name(first)
    second_normal = _normalise_name(second)

    if not first_normal or not second_normal:
        return 0.0

    sequence_score = SequenceMatcher(
        None,
        first_normal,
        second_normal,
    ).ratio()

    first_words = set(first_normal.split())
    second_words = set(second_normal.split())

    if not first_words or not second_words:
        return sequence_score

    overlap_score = len(first_words & second_words) / max(
        len(first_words),
        len(second_words),
    )

    return max(sequence_score, overlap_score)


def _distance_meters(
    latitude1: float,
    longitude1: float,
    latitude2: float,
    longitude2: float,
) -> float:
    """Calculate approximate distance between two coordinates."""

    earth_radius = 6371000

    lat1 = math.radians(latitude1)
    lat2 = math.radians(latitude2)

    delta_lat = math.radians(latitude2 - latitude1)
    delta_lon = math.radians(longitude2 - longitude1)

    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    return earth_radius * 2 * math.atan2(
        math.sqrt(value),
        math.sqrt(max(0.0, 1 - value)),
    )


def _select_google_match(
    original_place: dict[str, Any],
    google_places: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Select a sufficiently similar Google result near the OSM place."""

    original_name = str(original_place.get("name") or "")

    try:
        original_latitude = float(original_place["latitude"])
        original_longitude = float(original_place["longitude"])
    except (KeyError, TypeError, ValueError):
        return None

    best_match = None
    best_score = 0.0

    for candidate in google_places:
        display_name = candidate.get("displayName") or {}
        google_name = display_name.get("text", "")

        similarity = _name_similarity(
            original_name,
            google_name,
        )

        location = candidate.get("location") or {}

        try:
            google_latitude = float(location["latitude"])
            google_longitude = float(location["longitude"])
        except (KeyError, TypeError, ValueError):
            continue

        distance = _distance_meters(
            original_latitude,
            original_longitude,
            google_latitude,
            google_longitude,
        )

        # Reject uncertain name matches and distant places.
        if similarity < 0.72 or distance > 3000:
            continue

        # Prefer stronger name matches and closer locations.
        score = similarity - (distance / 30000)

        if score > best_score:
            best_score = score
            best_match = candidate

    return best_match


def _price_level_label(price_level: str | None) -> str | None:
    if not price_level:
        return None

    return PRICE_LEVEL_LABELS.get(
        price_level,
        None,
    )


async def _search_google_place(
    client: httpx.AsyncClient,
    place: dict[str, Any],
    destination_latitude: float,
    destination_longitude: float,
) -> dict[str, Any] | None:
    """Search Google Places for one discovered place."""

    api_key = getattr(
        settings,
        "GOOGLE_PLACES_API_KEY",
        None,
    )

    if not api_key:
        return None

    name = str(place.get("name") or "").strip()

    if not name:
        return None

    request_body = {
        "textQuery": name,
        "maxResultCount": 5,
        "languageCode": "en",
        "locationBias": {
            "circle": {
                "center": {
                    "latitude": destination_latitude,
                    "longitude": destination_longitude,
                },
                "radius": 5000.0,
            }
        },
    }

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,"
            "places.displayName,"
            "places.formattedAddress,"
            "places.location,"
            "places.rating,"
            "places.userRatingCount,"
            "places.priceLevel,"
            "places.googleMapsUri,"
            "places.websiteUri,"
            "places.nationalPhoneNumber"
        ),
    }

    try:
        response = await client.post(
            GOOGLE_TEXT_SEARCH_URL,
            json=request_body,
            headers=headers,
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            return None

        google_places = data.get("places", [])

        if not isinstance(google_places, list):
            return None

        return _select_google_match(
            place,
            google_places,
        )

    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Google Places returned HTTP %s for '%s': %s",
            exc.response.status_code,
            name,
            exc.response.text[:300],
        )

    except (httpx.RequestError, ValueError):
        logger.exception(
            "Google Places search failed for '%s'.",
            name,
        )

    return None


async def enrich_places_with_google(
    places: list[dict[str, Any]],
    latitude: float,
    longitude: float,
) -> list[dict[str, Any]]:
    """
    Enrich selected discovered places with verified Google Places data.

    Original place information is preserved if Google has no reliable match.
    """

    api_key = getattr(
        settings,
        "GOOGLE_PLACES_API_KEY",
        None,
    )

    if not api_key or not places:
        logger.info(
            "Google Places enrichment skipped: missing API key or places."
        )
        return places

    enriched_places = [
        dict(place)
        for place in places
    ]

    # Prioritize restaurants and accommodation, then attractions.
    priority = {
        "food": 0,
        "accommodation": 1,
        "attraction": 2,
        "historical_place": 2,
        "historic_attraction": 2,
        "viewpoint": 3,
        "beach": 3,
        "natural_attraction": 3,
        "nature": 3,
        "park": 4,
    }

    indexed_places = sorted(
        enumerate(enriched_places),
        key=lambda entry: (
            priority.get(
                str(entry[1].get("category") or "other"),
                5,
            ),
            str(entry[1].get("name") or "").lower(),
        ),
    )

    selected_places = indexed_places[:MAX_GOOGLE_ENRICHMENTS]

    async with httpx.AsyncClient(
        timeout=GOOGLE_TIMEOUT,
    ) as client:

        for original_index, place in selected_places:

            match = await _search_google_place(
                client=client,
                place=place,
                destination_latitude=latitude,
                destination_longitude=longitude,
            )

            if not match:
                continue

            display_name = match.get("displayName") or {}
            location = match.get("location") or {}

            rating = match.get("rating")
            review_count = match.get("userRatingCount")
            raw_price_level = match.get("priceLevel")

            price_label = _price_level_label(
                raw_price_level
            )

            # Keep the original discovery name and coordinates.
            # Google details are added as enrichment fields.
            place["google_places_id"] = match.get("id")
            place["google_name"] = display_name.get("text")
            place["google_address"] = match.get("formattedAddress")

            place["rating"] = (
                float(rating)
                if rating is not None
                else None
            )

            place["review_count"] = (
                int(review_count)
                if review_count is not None
                else None
            )

            place["price_level"] = raw_price_level
            place["price_level_label"] = price_label

            # This is a price category, not an exact amount.
            place["price"] = price_label
            place["estimated_price"] = None

            place["price_information"] = (
                "Google Places price level; not an exact bill or hotel rate."
                if price_label
                else "Price level is not available from Google Places."
            )

            place["google_maps_url"] = (
                match.get("googleMapsUri")
                or place.get("google_maps_url")
            )

            place["website"] = (
                match.get("websiteUri")
                or place.get("website")
            )

            place["phone"] = (
                match.get("nationalPhoneNumber")
                or place.get("phone")
            )

            place["google_data_verified"] = True
            place["google_data_source"] = "Google Places API (New)"

            enriched_places[original_index] = place

            logger.info(
                "Google Places enriched '%s': rating=%s, price_level=%s",
                place.get("name"),
                place.get("rating"),
                price_label,
            )

    return enriched_places
