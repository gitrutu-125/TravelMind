
from typing import Any


# ---------------------------------------------------------
# CATEGORY NORMALIZATION
# ---------------------------------------------------------

def _normalise_category(category: Any) -> str:
    """Convert different place-source categories into consistent names."""

    value = str(category or "").strip().lower()

    aliases = {
        "historic_attraction": "historical_place",
        "historical_place": "historical_place",
        "historic": "historical_place",

        "natural_attraction": "nature",
        "nature": "nature",

        "beach": "beach",
        "viewpoint": "viewpoint",
        "attraction": "attraction",
        "park": "park",

        "food": "food",
        "restaurant": "food",
        "cafe": "food",
        "fast_food": "food",

        "accommodation": "accommodation",
        "hotel": "accommodation",
        "guest_house": "accommodation",
        "guesthouse": "accommodation",
        "hostel": "accommodation",
    }

    return aliases.get(value, value or "other")


# ---------------------------------------------------------
# INTEREST MATCHING
# ---------------------------------------------------------

def _normalise_interests(interests: list[str]) -> set[str]:
    """Normalize user interests for consistent matching."""

    aliases = {
        "beach": "beaches",
        "nature": "nature",
        "historical": "culture",
        "history": "culture",
        "historical_places": "culture",
        "adventure": "adventure",
        "restaurant": "food",
        "restaurants": "food",
        "cafes": "food",
        "food_places": "food",
    }

    normalized = set()

    for item in interests or []:
        value = str(item or "").strip().lower()

        if value:
            normalized.add(aliases.get(value, value))

    return normalized


def _interest_score(
    place: dict[str, Any],
    interests: list[str]
) -> int:
    """Calculate how closely a place matches the user's interests."""

    category = _normalise_category(place.get("category"))
    normalized_interests = _normalise_interests(interests)

    category_matches = {
        "nature": {"nature", "beaches"},
        "beach": {"beaches", "nature"},
        "viewpoint": {"nature", "adventure"},
        "attraction": {"culture", "adventure"},
        "historical_place": {"culture"},
        "park": {"nature"},
        "food": {"food"},
        "accommodation": set(),
    }

    matching_interests = category_matches.get(category, set())

    return 10 if matching_interests.intersection(normalized_interests) else 0


# ---------------------------------------------------------
# SAFE VALUE HELPERS
# ---------------------------------------------------------

def _number(value: Any) -> float | None:
    """Convert a value to a finite number without inventing data."""

    if value is None or isinstance(value, bool):
        return None

    try:
        result = float(value)

        if result != result or result in (float("inf"), float("-inf")):
            return None

        return result
    except (TypeError, ValueError):
        return None


def _normalise_price_level(place: dict[str, Any]) -> tuple[str | None, str | None]:
    """
    Normalize Google Places price-level values.

    Google price levels are categories, not exact INR prices.
    """

    raw_level = (
        place.get("price_level")
        or place.get("priceLevel")
        or place.get("price_level_label")
        or ""
    )

    value = str(raw_level).strip().upper()

    aliases = {
        "PRICE_LEVEL_FREE": ("free", "Free"),
        "FREE": ("free", "Free"),

        "PRICE_LEVEL_INEXPENSIVE": ("inexpensive", "Inexpensive"),
        "INEXPENSIVE": ("inexpensive", "Inexpensive"),

        "PRICE_LEVEL_MODERATE": ("moderate", "Moderate"),
        "MODERATE": ("moderate", "Moderate"),

        "PRICE_LEVEL_EXPENSIVE": ("expensive", "Expensive"),
        "EXPENSIVE": ("expensive", "Expensive"),

        "PRICE_LEVEL_VERY_EXPENSIVE": ("very_expensive", "Very expensive"),
        "VERY_EXPENSIVE": ("very_expensive", "Very expensive"),
    }

    if value in aliases:
        return aliases[value]

    # Keep a supplied human-readable label if it is not a recognized enum.
    supplied_label = place.get("price_level_label")

    if supplied_label:
        return None, str(supplied_label)

    return None, None


def _get_place_source(place: dict[str, Any]) -> str:
    """Return the available source information for a place."""

    google_verified = place.get("google_data_verified") is True
    google_source = place.get("google_data_source")

    if google_verified:
        return str(google_source or "Google Places API")

    return str(place.get("data_source") or "Unknown source")


# ---------------------------------------------------------
# PLACE PREPARATION
# ---------------------------------------------------------

def _prepare_place(
    place: dict[str, Any],
    interests: list[str]
) -> dict[str, Any]:
    """
    Preserve original place information and add recommendation fields.

    Existing Google ratings, reviews and price levels are preserved.
    Missing values are never fabricated.
    """

    item = dict(place)

    category = _normalise_category(item.get("category"))
    item["category"] = category

    item["interest_match_score"] = _interest_score(
        item,
        interests
    )

    # Preserve actual rating and review count.
    rating = _number(item.get("rating"))
    review_count = _number(item.get("review_count"))

    item["rating"] = rating
    item["review_count"] = (
        int(review_count)
        if review_count is not None and review_count >= 0
        else None
    )

    # Preserve price information supplied by the source.
    price = item.get("price")

    if price is None:
        price = item.get("estimated_price")

    item["price"] = price

    # Normalize Google price levels.
    price_level, price_label = _normalise_price_level(item)

    item["price_level_normalized"] = price_level

    if price_label:
        item["price_level_label"] = price_label

    # Do not claim an exact price when only a price category exists.
    if price is not None:
        item["price_information"] = (
            item.get("price_information")
            or "Price information supplied by the place source."
        )
    elif price_label:
        item["price_information"] = (
            "Price category only. Exact INR price is not available."
        )
    else:
        item["price_information"] = (
            item.get("price_information")
            or "Price information is not available."
        )

    # Classify price categories, not actual trip affordability.
    if price_level in {"free", "inexpensive"}:
        item["budget_match"] = "budget_friendly"

    elif price_level == "moderate":
        item["budget_match"] = "moderate"

    elif price_level in {"expensive", "very_expensive"}:
        item["budget_match"] = "premium"

    else:
        item["budget_match"] = "not_verified"

    # High rating requires an actual rating.
    item["high_rated"] = (
        rating is not None
        and rating >= 4.3
    )

    # Relative price grouping.
    item["budget_friendly"] = (
        price_level in {"free", "inexpensive"}
    )

    item["premium"] = (
        price_level in {"expensive", "very_expensive"}
    )

    # Sunset suitability is only a candidate, not a guarantee.
    item["sunset_candidate"] = (
        category in {"viewpoint", "beach"}
    )

    item["data_source"] = _get_place_source(item)

    # Explain why the place was selected.
    reasons = []

    if item["interest_match_score"] > 0:
        reasons.append("Matches your selected interests")

    if rating is not None:
        reasons.append(
            f"Actual rating: {rating:.1f}/5"
        )

    if price_label:
        reasons.append(
            f"Price category: {price_label}"
        )

    if not reasons:
        reasons.append(
            "Selected using its location and place category"
        )

    item["recommendation_reason"] = ". ".join(reasons) + "."

    return item


# ---------------------------------------------------------
# RANKING
# ---------------------------------------------------------

def _ranking_key(place: dict[str, Any]) -> tuple:
    """Rank using interest match, actual rating and review count."""

    rating = place.get("rating")
    reviews = place.get("review_count")

    return (
        place.get("interest_match_score", 0),
        rating if rating is not None else -1,
        reviews if reviews is not None else -1,
    )


# ---------------------------------------------------------
# RECOMMENDATION BUILDER
# ---------------------------------------------------------

def build_recommendations(
    places: list[dict[str, Any]],
    budget: float,
    travellers: int,
    number_of_days: int,
    interests: list[str]
) -> dict[str, Any]:
    """
    Build categorized recommendations and data availability analysis.

    Important:
    - Ratings are displayed only when actually supplied.
    - Review counts are displayed only when actually supplied.
    - Price levels are not converted into invented INR amounts.
    - Budget-friendly and premium are relative price categories.
    """

    total_budget = max(float(budget), 0.0)

    traveller_count = max(int(travellers), 1)
    days = max(int(number_of_days), 1)

    budget_per_person = total_budget / traveller_count
    budget_per_person_per_day = budget_per_person / days
    group_budget_per_day = total_budget / days

    # Prepare every place.
    ranked_places = [
        _prepare_place(place, interests)
        for place in (places or [])
        if isinstance(place, dict)
    ]

    # Matching interests first, then higher actual ratings.
    ranked_places.sort(
        key=_ranking_key,
        reverse=True
    )

    categories = {
        "attractions": [],
        "viewpoints": [],
        "sunset_candidates": [],
        "beaches_and_nature": [],
        "food_places": [],
        "accommodation": [],
        "other_places": [],

        # Additional recommendation groups.
        "budget_friendly_places": [],
        "premium_places": [],
        "high_rated_places": [],
    }

    # Categorize places.
    for place in ranked_places:

        category = place["category"]

        if category in {"attraction", "historical_place"}:
            categories["attractions"].append(place)

        elif category == "viewpoint":
            categories["viewpoints"].append(place)
            categories["sunset_candidates"].append(place)

        elif category == "beach":
            categories["beaches_and_nature"].append(place)
            categories["sunset_candidates"].append(place)

        elif category in {"nature", "park"}:
            categories["beaches_and_nature"].append(place)

        elif category == "food":
            categories["food_places"].append(place)

        elif category == "accommodation":
            categories["accommodation"].append(place)

        else:
            categories["other_places"].append(place)

        if place["budget_friendly"]:
            categories["budget_friendly_places"].append(place)

        if place["premium"]:
            categories["premium_places"].append(place)

        if place["high_rated"]:
            categories["high_rated_places"].append(place)

    # Availability checks.
    places_with_ratings = [
        place for place in ranked_places
        if place.get("rating") is not None
    ]

    places_with_prices = [
        place for place in ranked_places
        if (
            place.get("price") is not None
            or place.get("price_level_normalized") is not None
            or place.get("price_level_label") is not None
        )
    ]

    places_with_reviews = [
        place for place in ranked_places
        if place.get("review_count") is not None
    ]

    # Collect actual source information.
    sources = sorted({
        str(place.get("data_source"))
        for place in ranked_places
        if place.get("data_source")
        and place.get("data_source") != "Unknown source"
    })

    source_description = (
        " + ".join(sources)
        if sources
        else "Place discovery source not identified"
    )

    # Price analysis.
    if places_with_prices:
        price_status = "price_data_available"

        price_message = (
            f"Price information is available for "
            f"{len(places_with_prices)} of {len(ranked_places)} places. "
            "Some entries may contain price categories rather than "
            "exact INR prices."
        )
    else:
        price_status = "price_data_not_available"

        price_message = (
            "No verified price information was returned for these places. "
            "Exact restaurant bills, hotel rates and attraction ticket "
            "prices cannot be calculated."
        )

    # Rating analysis.
    if places_with_ratings:
        rating_status = "rating_data_available"

        rating_message = (
            f"Actual ratings are available for "
            f"{len(places_with_ratings)} of {len(ranked_places)} places. "
            "Places without ratings are not assigned invented scores."
        )
    else:
        rating_status = "rating_data_not_available"

        rating_message = (
            "No verified ratings were returned for these places. "
            "Recommendations are not ranked using invented ratings."
        )

    return {
        "budget_summary": {
            "currency": "INR",

            "total_group_budget_inr": round(
                total_budget, 2
            ),

            "travellers": traveller_count,

            "number_of_days": days,

            "group_budget_per_day_inr": round(
                group_budget_per_day, 2
            ),

            "budget_per_person_inr": round(
                budget_per_person, 2
            ),

            "budget_per_person_per_day_inr": round(
                budget_per_person_per_day, 2
            ),
        },

        "price_analysis": {
            "status": price_status,
            "places_with_price_information": len(places_with_prices),
            "total_places_checked": len(ranked_places),
            "message": price_message,
            "note": (
                "Google price levels are relative categories. "
                "They are not exact prices in INR."
            ),
        },

        "rating_analysis": {
            "status": rating_status,
            "places_with_ratings": len(places_with_ratings),
            "places_with_review_counts": len(places_with_reviews),
            "total_places_checked": len(ranked_places),
            "high_rated_threshold": 4.3,
            "message": rating_message,
        },

        "recommendation_method": {
            "source": source_description,

            "ranking": (
                "Interest matching followed by actual available "
                "ratings and review counts."
            ),

            "budget_ranking": (
                "Uses verified price categories when available. "
                "Does not claim exact affordability without actual prices."
            ),

            "rating_ranking": (
                "Uses actual ratings only. Missing ratings are not fabricated."
            ),
        },

        "categories": categories,

        "total_recommendations": len(ranked_places),
    }
