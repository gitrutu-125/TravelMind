import asyncio
import json
import logging
from datetime import date, timedelta
from typing import Any

import httpx

from app.config import settings


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# GENERAL ACTIVITY SUGGESTIONS
# These are generic suggestions, not verified places.
# ---------------------------------------------------------

INTEREST_ACTIVITIES = {
    "nature": {
        "morning": "Explore a natural attraction or green space.",
        "afternoon": "Enjoy a nature walk and scenic surroundings.",
        "evening": "Relax in a peaceful outdoor location.",
    },
    "adventure": {
        "morning": "Explore an adventure activity suitable for the destination.",
        "afternoon": "Enjoy an outdoor experience or local activity.",
        "evening": "Relax after your day's activities.",
    },
    "beaches": {
        "morning": "Explore a nearby beach.",
        "afternoon": "Enjoy beach activities and coastal scenery.",
        "evening": "Enjoy the coastal sunset.",
    },
    "culture": {
        "morning": "Explore local heritage and cultural attractions.",
        "afternoon": "Discover local traditions and architecture.",
        "evening": "Experience local culture and surroundings.",
    },
    "food": {
        "morning": "Try a local breakfast.",
        "afternoon": "Explore regional food and local cuisine.",
        "evening": "Enjoy dinner featuring local specialities.",
    },
    "shopping": {
        "morning": "Explore local markets.",
        "afternoon": "Discover regional products and shopping areas.",
        "evening": "Enjoy a relaxed shopping experience.",
    },
}


# ---------------------------------------------------------
# TRAVEL STYLE SUGGESTIONS
# ---------------------------------------------------------

STYLE_SUGGESTIONS = {
    "adventure": "Include active outdoor experiences and exploration.",
    "relaxation": "Maintain a comfortable pace with sufficient rest.",
    "relaxed": "Maintain a comfortable pace with sufficient rest.",
    "budget": "Prefer economical activities and low-cost experiences.",
    "luxury": "Prioritise premium experiences and comfortable activities.",
    "family": "Prefer family-friendly activities and comfortable schedules.",
    "cultural": "Prioritise heritage, local culture and traditions.",
    "solo": "Include flexible activities suitable for an individual traveller.",
}


# ---------------------------------------------------------
# BASIC HELPERS
# ---------------------------------------------------------

def _normalise_interests(
    interests: list[str] | None,
) -> list[str]:

    normalised = []

    for interest in interests or []:
        value = str(interest).strip().lower()

        value = value.replace("-", "_").replace(" ", "_")

        if value in INTEREST_ACTIVITIES:
            if value not in normalised:
                normalised.append(value)

    if not normalised:
        normalised = ["nature", "culture", "food"]

    return normalised


def _safe_text(
    value: Any,
    default: str = "",
) -> str:

    if value is None:
        return default

    result = str(value).strip()

    return result if result else default


def _get_activity_for_interest(
    interest: str,
    time_of_day: str,
) -> str:

    activity = INTEREST_ACTIVITIES.get(
        interest,
        INTEREST_ACTIVITIES["nature"],
    )

    return activity.get(
        time_of_day,
        "Enjoy a local experience.",
    )


# ---------------------------------------------------------
# RULE-BASED FALLBACK ITINERARY
# ---------------------------------------------------------

def _build_base_itinerary(
    starting_location: str,
    destination: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str],
) -> dict[str, Any]:

    selected_interests = _normalise_interests(interests)

    style = _safe_text(
        travel_style,
        "relaxation",
    ).lower()

    style_suggestion = STYLE_SUGGESTIONS.get(
        style,
        "Enjoy a balanced combination of activities and relaxation.",
    )

    daily_plan = []

    for day_number in range(1, number_of_days + 1):

        current_date = travel_date + timedelta(
            days=day_number - 1
        )

        first_interest = selected_interests[
            (day_number - 1) % len(selected_interests)
        ]

        second_interest = selected_interests[
            day_number % len(selected_interests)
        ]

        morning = _get_activity_for_interest(
            first_interest,
            "morning",
        )

        afternoon = _get_activity_for_interest(
            second_interest,
            "afternoon",
        )

        evening = _get_activity_for_interest(
            first_interest,
            "evening",
        )

        daily_plan.append({
            "day": day_number,
            "date": current_date.isoformat(),
            "title": f"Day {day_number} in {destination}",
            "morning": morning,
            "afternoon": afternoon,
            "evening": evening,
            "activities": [
                morning,
                afternoon,
                evening,
            ],
            "travel_tip": style_suggestion,
            "estimated_daily_budget": round(
                budget / number_of_days,
                2,
            ),
        })

    return {
        "starting_location": starting_location,
        "destination": destination,
        "travel_date": travel_date.isoformat(),
        "return_date": (
            travel_date + timedelta(days=number_of_days - 1)
        ).isoformat(),
        "number_of_days": number_of_days,
        "travellers": travellers,
        "total_budget": round(budget, 2),
        "currency": "INR",
        "travel_style": travel_style,
        "interests": selected_interests,
        "budget_plan": {
            "total_budget": round(budget, 2),
            "allocation": {
                "accommodation": round(budget * 0.35, 2),
                "food": round(budget * 0.25, 2),
                "transport": round(budget * 0.25, 2),
                "activities_and_other": round(
                    budget * 0.15,
                    2,
                ),
            },
        },
        "daily_plan": daily_plan,
        "important_note": (
            "This is a general fallback itinerary. "
            "Activity descriptions are suggestions and are not "
            "verified attractions, bookings, opening hours or prices. "
            "Check the separate place recommendations for discovered locations."
        ),
        "generation_mode": "rule_based_fallback",
    }


# ---------------------------------------------------------
# EXTRACT JSON FROM GEMINI RESPONSE
# ---------------------------------------------------------

def _extract_json_response(
    response_text: str,
) -> dict[str, Any]:

    text = response_text.strip()

    if not text:
        raise ValueError("Gemini returned an empty response.")

    # Remove Markdown code fences if present.
    if text.startswith("```"):
        lines = text.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    # Extract the first JSON object.
    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end <= start:
        raise ValueError(
            "Gemini response did not contain valid JSON."
        )

    parsed = json.loads(text[start:end + 1])

    if not isinstance(parsed, dict):
        raise ValueError(
            "Gemini response must be a JSON object."
        )

    return parsed


# ---------------------------------------------------------
# NORMALISE GEMINI DAILY PLAN
# ---------------------------------------------------------

def _normalise_daily_plan_item(
    item: dict[str, Any],
    day_number: int,
    travel_date: date,
    destination: str,
    budget: float,
) -> dict[str, Any]:

    current_date = travel_date + timedelta(
        days=day_number - 1
    )

    fallback_title = f"Day {day_number} in {destination}"

    morning = _safe_text(
        item.get("morning"),
        "Explore the destination at a comfortable pace.",
    )

    afternoon = _safe_text(
        item.get("afternoon"),
        "Enjoy a local activity or attraction.",
    )

    evening = _safe_text(
        item.get("evening"),
        "Relax and enjoy the local surroundings.",
    )

    activities = item.get("activities")

    if not isinstance(activities, list):
        activities = [
            morning,
            afternoon,
            evening,
        ]

    activities = [
        str(activity).strip()
        for activity in activities
        if activity is not None and str(activity).strip()
    ]

    if not activities:
        activities = [
            morning,
            afternoon,
            evening,
        ]

    return {
        "day": day_number,
        "date": current_date.isoformat(),
        "title": _safe_text(
            item.get("title"),
            fallback_title,
        ),
        "morning": morning,
        "afternoon": afternoon,
        "evening": evening,
        "activities": activities,
        "travel_tip": _safe_text(
            item.get("travel_tip"),
            "Check local conditions and opening hours before visiting.",
        ),
        "estimated_daily_budget": round(
            budget / max(1, int(item.get("day", day_number) or day_number)
                         if False else 1),
            2,
        ) if False else round(budget, 2),
    }


# ---------------------------------------------------------
# GEMINI ITINERARY GENERATION
# ---------------------------------------------------------

async def _generate_with_gemini(
    starting_location: str,
    destination: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str],
) -> list[dict[str, Any]]:

    api_key = getattr(
        settings,
        "GEMINI_API_KEY",
        None,
    )

    if not api_key:
        raise ValueError(
            "Gemini API key is not configured."
        )

    model = getattr(
        settings,
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite",
    )

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )

    prompt = f"""
You are TravelMind, an AI travel itinerary planner.

Create a practical travel itinerary.

TRIP DETAILS:
Starting location: {starting_location}
Destination: {destination}
Travel start date: {travel_date.isoformat()}
Number of days: {number_of_days}
Travellers: {travellers}
Total group budget: INR {budget}
Travel style: {travel_style}
Selected interests: {", ".join(interests)}

REQUIREMENTS:

1. Generate exactly {number_of_days} days.
2. Follow the requested travel date.
3. Consider the total budget for all travellers.
4. Consider the selected interests and travel style.
5. Divide activities into morning, afternoon and evening.
6. Keep the schedule practical and comfortable.
7. Avoid repetitive activities.
8. Do not invent specific attraction names.
9. Do not invent restaurant or hotel names.
10. Do not invent ratings, review counts, prices or addresses.
11. Do not invent opening hours or booking availability.
12. Use general activity descriptions when verified place information is unavailable.
13. Provide useful travel tips.
14. Return only valid JSON.

RESPONSE FORMAT:

{{
  "daily_plan": [
    {{
      "day": 1,
      "title": "Day 1",
      "morning": "Activity description",
      "afternoon": "Activity description",
      "evening": "Activity description",
      "activities": [
        "Activity 1",
        "Activity 2",
        "Activity 3"
      ],
      "travel_tip": "Useful travel tip"
    }}
  ]
}}
"""

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt,
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 4000,
            "responseMimeType": "application/json",
        },
    }

    timeout = httpx.Timeout(
        connect=15.0,
        read=75.0,
        write=15.0,
        pool=10.0,
    )


    max_attempts = 3
    retryable_status_codes = {500, 502, 503, 504}

    async with httpx.AsyncClient(
        timeout=timeout,
    ) as client:

        response_data = None

        for attempt in range(max_attempts):
            try:
                response = await client.post(
                    url,
                    headers={
                        "x-goog-api-key": api_key,
                    },
                    json=payload,
                )

                if response.status_code in retryable_status_codes:
                    if attempt < max_attempts - 1:
                        wait_seconds = 2 ** attempt

                        logger.warning(
                            "Gemini temporarily unavailable. "
                            "Retrying in %s seconds (attempt %s/%s).",
                            wait_seconds,
                            attempt + 1,
                            max_attempts,
                        )

                        await asyncio.sleep(wait_seconds)
                        continue

                response.raise_for_status()
                response_data = response.json()
                break

            except httpx.RequestError:
                if attempt == max_attempts - 1:
                    raise

                wait_seconds = 2 ** attempt

                logger.warning(
                    "Gemini network error. Retrying in %s seconds.",
                    wait_seconds,
                )

                await asyncio.sleep(wait_seconds)

        if response_data is None:
            raise ValueError(
                "Gemini could not generate an itinerary after retries."
            )


    candidates = response_data.get(
        "candidates",
        [],
    )

    if not candidates:
        raise ValueError(
            "Gemini did not return an itinerary."
        )

    content = candidates[0].get(
        "content",
        {},
    )

    parts = content.get(
        "parts",
        [],
    )

    if not parts:
        raise ValueError(
            "Gemini returned an empty itinerary."
        )

    response_text = parts[0].get(
        "text",
        "",
    )

    parsed = _extract_json_response(response_text)

    daily_plan = parsed.get("daily_plan")

    if not isinstance(daily_plan, list):
        raise ValueError(
            "Gemini response is missing daily_plan."
        )

    if len(daily_plan) != number_of_days:
        raise ValueError(
            "Gemini returned an incorrect number of days."
        )

    normalised_plan = []

    for index, item in enumerate(daily_plan):

        if not isinstance(item, dict):
            raise ValueError(
                f"Invalid itinerary information for day {index + 1}."
            )

        normalised_plan.append(
            _normalise_daily_plan_item(
                item=item,
                day_number=index + 1,
                travel_date=travel_date,
                destination=destination,
                budget=round(budget / number_of_days, 2),
            )
        )

    return normalised_plan


# ---------------------------------------------------------
# MAIN ITINERARY GENERATION FUNCTION
# ---------------------------------------------------------

async def generate_itinerary(
    starting_location: str,
    destination: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str],
) -> dict[str, Any]:

    if number_of_days < 1 or number_of_days > 15:
        raise ValueError(
            "Number of days must be between 1 and 15."
        )

    if travellers < 1:
        raise ValueError(
            "At least one traveller is required."
        )

    if budget <= 0:
        raise ValueError(
            "Budget must be greater than zero."
        )

    selected_interests = _normalise_interests(
        interests
    )

    # Always prepare fallback first.
    itinerary = _build_base_itinerary(
        starting_location=starting_location,
        destination=destination,
        travel_date=travel_date,
        number_of_days=number_of_days,
        travellers=travellers,
        budget=budget,
        travel_style=travel_style,
        interests=selected_interests,
    )

    try:

        daily_plan = await _generate_with_gemini(
            starting_location=starting_location,
            destination=destination,
            travel_date=travel_date,
            number_of_days=number_of_days,
            travellers=travellers,
            budget=budget,
            travel_style=travel_style,
            interests=selected_interests,
        )

        itinerary["daily_plan"] = daily_plan

        itinerary["generation_mode"] = "gemini_ai"

        itinerary["important_note"] = (
            "AI-generated activity suggestions. "
            "Specific real-world places, prices, ratings and opening "
            "hours must be checked using the separate place recommendations."
        )

        logger.info(
            "Gemini itinerary generated successfully for %s.",
            destination,
        )

    except Exception as exc:

        logger.exception(
            "Gemini itinerary generation failed: %s",
            exc,
        )

        itinerary["generation_mode"] = "rule_based_fallback"

        itinerary["generation_message"] = (
            "AI itinerary generation was unavailable. "
            "A general fallback itinerary has been provided."
        )

    return itinerary
