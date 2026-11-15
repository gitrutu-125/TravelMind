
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
        "natural": "nature",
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
        "beach lover": "beaches",
        "nature": "nature",
        "natural": "nature",

        "historical": "culture",
        "history": "culture",
        "historical_places": "culture",
        "heritage": "culture",

        "adventure": "adventure",
        "restaurant": "food",
        "restaurants": "food",
        "cafes": "food",
        "cafe": "food",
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
    """Calculate how closely a place matches selected interests."""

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

    return 10 if matching_interests.intersection(
        normalized_interests
    ) else 0


# ---------------------------------------------------------
# SAFE VALUE HELPERS
# ---------------------------------------------------------

def _number(value: Any) -> float | None:
    """Convert a value to a finite number."""

    if value is None or isinstance(value, bool):
        return None

    try:
        result = float(value)

        if result != result or result in (
            float("inf"),
            float("-inf")
        ):
            return None

        return result

    except (TypeError, ValueError):
        return None


def _normalise_price_level(
    place: dict[str, Any]
) -> tuple[str | None, str | None]:
    """
    Normalize Google Places price levels.

    These are relative price categories, not exact INR prices.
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

        "PRICE_LEVEL_INEXPENSIVE": (
            "inexpensive",
            "Inexpensive"
        ),
        "INEXPENSIVE": ("inexpensive", "Inexpensive"),

        "PRICE_LEVEL_MODERATE": ("moderate", "Moderate"),
        "MODERATE": ("moderate", "Moderate"),

        "PRICE_LEVEL_EXPENSIVE": ("expensive", "Expensive"),
        "EXPENSIVE": ("expensive", "Expensive"),

        "PRICE_LEVEL_VERY_EXPENSIVE": (
            "very_expensive",
            "Very expensive"
        ),
        "VERY_EXPENSIVE": (
            "very_expensive",
            "Very expensive"
        ),
    }

    if value in aliases:
        return aliases[value]

    supplied_label = place.get("price_level_label")

    if supplied_label:
        return None, str(supplied_label)

    return None, None


def _get_place_source(place: dict[str, Any]) -> str | None:
    """Return available source information."""

    if place.get("google_data_verified") is True:
        return str(
            place.get("google_data_source")
            or "Google Places API"
        )

    source = place.get("data_source")

    return str(source) if source else None


# ---------------------------------------------------------
# PLACE PREPARATION
# ---------------------------------------------------------

def _prepare_place(
    place: dict[str, Any],
    interests: list[str]
) -> dict[str, Any]:
    """Preserve original place data and add recommendation fields."""

    item = dict(place)

    category = _normalise_category(item.get("category"))
    item["category"] = category

    item["interest_match_score"] = _interest_score(
        item,
        interests
    )

    # Preserve actual ratings and review counts.
    rating = _number(item.get("rating"))
    review_count = _number(item.get("review_count"))

    # Do not accept invalid ratings.
    if rating is not None and not 0 <= rating <= 5:
        rating = None

    item["rating"] = rating

    item["review_count"] = (
        int(review_count)
        if review_count is not None and review_count >= 0
        else None
    )

    # Preserve actual price information.
    price = item.get("price")

    if price is None:
        price = item.get("estimated_price")

    item["price"] = price

    # Normalize Google price categories.
    price_level, price_label = _normalise_price_level(item)

    item["price_level_normalized"] = price_level

    if price_label:
        item["price_level_label"] = price_label

    # Never convert a Google price category into an INR amount.
    if price is not None:
        item["price_information"] = (
            item.get("price_information")
            or "Price information supplied by the place source."
        )

    elif price_label:
        item["price_information"] = (
            "Price category only. Exact INR price is not available."
        )

    # If price is missing, do not create a placeholder message.
    else:
        item.pop("price_information", None)

    # Relative price categories only.
    if price_level in {"free", "inexpensive"}:
        item["budget_match"] = "budget_friendly"

    elif price_level == "moderate":
        item["budget_match"] = "moderate"

    elif price_level in {"expensive", "very_expensive"}:
        item["budget_match"] = "premium"

    else:
        item["budget_match"] = "not_verified"

    item["high_rated"] = (
        rating is not None and rating >= 4.3
    )

    item["budget_friendly"] = (
        price_level in {"free", "inexpensive"}
    )

    item["premium"] = (
        price_level in {"expensive", "very_expensive"}
    )

    item["sunset_candidate"] = (
        category in {"viewpoint", "beach"}
    )

    source = _get_place_source(item)

    if source:
        item["data_source"] = source

    # Explain the actual selection factors.
    reasons = []

    if item["interest_match_score"] > 0:
        reasons.append("Matches your selected interests")

    if rating is not None:
        reasons.append(f"Actual rating: {rating:.1f}/5")

    if price_label:
        reasons.append(f"Price category: {price_label}")

    if reasons:
        item["recommendation_reason"] = ". ".join(reasons) + "."
    else:
        item["recommendation_reason"] = (
            "Selected using its location and place category."
        )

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
# DAILY RECOMMENDATION DISTRIBUTION
# ---------------------------------------------------------

def _distribute_daily_recommendations(
    categories: dict[str, list[dict[str, Any]]],
    number_of_days: int
) -> list[dict[str, Any]]:
    """
    Distribute discovered places across trip days.

    A place is assigned at most once across the daily plan.
    Only available places are included.

    This is a recommendation distribution, not a verified
    opening-hours or travel-time schedule.
    """

    days = max(int(number_of_days), 1)

    daily_recommendations = []

    # Each category has its own queue.
    queues = {
        "attractions": list(categories["attractions"]),
        "viewpoints": list(categories["viewpoints"]),
        "beaches_and_nature": list(
            categories["beaches_and_nature"]
        ),
        "food_places": list(categories["food_places"]),
    }

    # Keep track of places already assigned to a day.
    assigned_ids = set()

    def take_places(
        category_name: str,
        maximum: int
    ) -> list[dict[str, Any]]:
        """Take the next available unique places from a category."""

        selected = []
        queue = queues[category_name]

        while queue and len(selected) < maximum:
            place = queue.pop(0)

            # Prefer stable place IDs when available.
            identity = (
                place.get("google_places_id")
                or (
                    str(place.get("osm_type"))
                    + ":"
                    + str(place.get("osm_id"))
                    if place.get("osm_id") is not None
                    else None
                )
                or (
                    str(place.get("name", "")).strip().lower()
                    + "|"
                    + str(place.get("latitude", ""))
                    + "|"
                    + str(place.get("longitude", ""))
                )
            )

            if not identity or identity in assigned_ids:
                continue

            assigned_ids.add(identity)
            selected.append(place)

        return selected

    for day_number in range(1, days + 1):

        day_places = {
            "attractions": take_places("attractions", 1),
            "viewpoints": take_places("viewpoints", 1),
            "beaches_and_nature": take_places(
                "beaches_and_nature",
                1
            ),
            "food_places": take_places("food_places", 2),
        }

        total_for_day = sum(
            len(items)
            for items in day_places.values()
        )

        daily_recommendations.append({
            "day_number": day_number,
            "recommended_places": day_places,
            "total_recommended_places": total_for_day,
        })

    return daily_recommendations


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
    Build categorized and day-wise recommendations.

    Important:
    - Uses actual available ratings only.
    - Preserves actual place addresses and map links.
    - Does not invent exact INR prices.
    - Google price levels remain relative categories.
    - Does not claim budget affordability without exact prices.
    - Does not repeat places across different itinerary days.
    """

    total_budget = max(float(budget), 0.0)

    traveller_count = max(int(travellers), 1)
    days = max(int(number_of_days), 1)

    budget_per_person = total_budget / traveller_count
    budget_per_person_per_day = budget_per_person / days
    group_budget_per_day = total_budget / days

    # Prepare all discovered places.
    ranked_places = [
        _prepare_place(place, interests)
        for place in (places or [])
        if isinstance(place, dict)
        and place.get("name")
    ]

    # Rank interest matches first, then actual ratings.
    ranked_places.sort(
        key=_ranking_key,
        reverse=True
    )

    # Main recommendation categories.
    categories = {
        "attractions": [],
        "viewpoints": [],
        "sunset_candidates": [],
        "beaches_and_nature": [],
        "food_places": [],
        "accommodation": [],
        "other_places": [],

        "budget_friendly_places": [],
        "moderate_price_places": [],
        "premium_places": [],
        "high_rated_places": [],
    }

    # Categorize discovered places.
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

        # Relative price classification.
        if place["budget_friendly"]:
            categories["budget_friendly_places"].append(place)

        if place["budget_match"] == "moderate":
            categories["moderate_price_places"].append(place)

        if place["premium"]:
            categories["premium_places"].append(place)

        if place["high_rated"]:
            categories["high_rated_places"].append(place)

    # Distribute unique places across each trip day.
    daily_recommendations = _distribute_daily_recommendations(
        categories=categories,
        number_of_days=days
    )

    # Analyze data availability.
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

    places_with_addresses = [
        place for place in ranked_places
        if place.get("address")
    ]

    # Collect actual data sources.
    sources = sorted({
        str(place.get("data_source"))
        for place in ranked_places
        if place.get("data_source")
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
                total_budget,
                2
            ),

            "travellers": traveller_count,

            "number_of_days": days,

            "group_budget_per_day_inr": round(
                group_budget_per_day,
                2
            ),

            "budget_per_person_inr": round(
                budget_per_person,
                2
            ),

            "budget_per_person_per_day_inr": round(
                budget_per_person_per_day,
                2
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

        "address_analysis": {
            "places_with_addresses": len(places_with_addresses),
            "total_places_checked": len(ranked_places),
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

            "daily_distribution": (
                "Unique discovered attractions, viewpoints, nature places "
                "and food places are distributed across the trip days. "
                "Opening hours and travel durations are not assumed."
            ),
        },

        "categories": categories,

        "daily_recommendations": daily_recommendations,

        "total_recommendations": len(ranked_places),
    }
