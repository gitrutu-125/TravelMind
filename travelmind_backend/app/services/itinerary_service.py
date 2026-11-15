
import json
import logging
from datetime import date, timedelta

import httpx

from app.config import settings


logger = logging.getLogger(__name__)


# General activity suggestions.
# These are not verified attractions or specific places.
INTEREST_ACTIVITIES = {
    "nature": {
        "morning": "Explore a nearby natural attraction or scenic viewpoint.",
        "afternoon": "Spend time in a garden, nature area, or peaceful outdoor location.",
        "evening": "Enjoy a relaxed nature walk and capture photographs."
    },
    "adventure": {
        "morning": "Explore an outdoor adventure activity suitable for your location.",
        "afternoon": "Plan an adventure experience with a local activity provider.",
        "evening": "Relax after your activities and explore the local area."
    },
    "beaches": {
        "morning": "Visit a nearby beach and enjoy the coastal surroundings.",
        "afternoon": "Explore beachside activities and local coastal attractions.",
        "evening": "Enjoy the sunset at a suitable public beach."
    },
    "culture": {
        "morning": "Explore a local heritage site or cultural attraction.",
        "afternoon": "Discover local history, architecture, and traditions.",
        "evening": "Experience a cultural performance or local neighbourhood."
    },
    "food": {
        "morning": "Try a popular local breakfast and regional specialities.",
        "afternoon": "Explore local food markets and traditional dishes.",
        "evening": "Enjoy dinner at a local restaurant."
    },
    "shopping": {
        "morning": "Explore local markets and shopping streets.",
        "afternoon": "Visit local shops for regional products and souvenirs.",
        "evening": "Enjoy an evening market or shopping area."
    }
}


STYLE_SUGGESTIONS = {
    "adventure": "Keep an active schedule and allow time for outdoor experiences.",
    "relaxation": "Keep the schedule light and leave enough time to rest.",
    "relaxed": "Keep the schedule light and leave enough time to rest.",
    "budget": "Prefer affordable activities, public transport, and budget-friendly meals.",
    "luxury": "Consider comfortable transport, premium experiences, and quality dining.",
    "family": "Prefer family-friendly activities and allow breaks between visits.",
    "cultural": "Give more time to heritage sites, local traditions, and cultural experiences."
}


def _normalise_interests(interests: list[str]) -> list[str]:
    selected = [
        interest.strip().lower()
        for interest in interests
        if isinstance(interest, str) and interest.strip()
    ]

    selected = [
        interest
        for interest in selected
        if interest in INTEREST_ACTIVITIES
    ]

    return selected or ["nature", "culture", "food"]


def _get_style_suggestion(travel_style: str) -> str:
    normalized_style = (
        travel_style.strip().lower()
        if isinstance(travel_style, str)
        else ""
    )

    return STYLE_SUGGESTIONS.get(
        normalized_style,
        "Balance sightseeing, activities, meals, and rest."
    )


def _build_base_itinerary(
    starting_location: str,
    destination: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str]
) -> dict:

    selected_interests = _normalise_interests(interests)
    style_suggestion = _get_style_suggestion(travel_style)

    daily_plan = []

    for day_number in range(1, number_of_days + 1):
        interest = selected_interests[
            (day_number - 1) % len(selected_interests)
        ]

        activities = INTEREST_ACTIVITIES[interest]
        current_date = travel_date + timedelta(days=day_number - 1)

        daily_plan.append({
            "day": day_number,
            "date": current_date.isoformat(),
            "theme": interest.capitalize(),
            "morning": activities["morning"],
            "afternoon": activities["afternoon"],
            "evening": activities["evening"],
            "travel_tip": style_suggestion
        })

    # Budget is the total budget for the entire group.
    budget_percentages = {
        "accommodation": 0.35,
        "food": 0.25,
        "transport": 0.25,
        "activities_and_other": 0.15
    }

    budget_allocation = {
        category: round(budget * percentage, 2)
        for category, percentage in budget_percentages.items()
    }

    allocated_total = sum(budget_allocation.values())

    budget_allocation["activities_and_other"] = round(
        budget_allocation["activities_and_other"]
        + budget
        - allocated_total,
        2
    )

    return {
        "title": f"{number_of_days}-Day Trip to {destination}",
        "starting_location": starting_location,
        "destination": destination,
        "travel_date": travel_date.isoformat(),
        "return_date": (
            travel_date + timedelta(days=number_of_days - 1)
        ).isoformat(),
        "number_of_days": number_of_days,
        "travellers": travellers,
        "travel_style": travel_style,
        "interests": selected_interests,
        "daily_plan": daily_plan,
        "budget_plan": {
            "currency": "INR",
            "budget_scope": "Total budget for all travellers",
            "total_budget": round(budget, 2),
            "allocation": budget_allocation
        },
        "generation_mode": "rule_based_fallback",
        "important_note": (
            "This itinerary contains general activity suggestions, "
            "not verified destination attractions. Check local availability, "
            "safety, opening hours, and prices before travel. "
            "Budget allocations are planning estimates, not confirmed costs."
        )
    }


def _extract_json_response(generated_text: str) -> dict:
    """
    Extract JSON safely from Gemini's response.

    Handles:
    - Normal JSON responses.
    - JSON wrapped in Markdown code fences.
    - Extra text before or after a JSON object.
    """

    if not generated_text or not generated_text.strip():
        raise ValueError("Gemini returned an empty response.")

    text = generated_text.strip()

    # Remove Markdown code fences if present.
    if text.startswith("```"):
        lines = text.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    # First try parsing the complete response.
    try:
        result = json.loads(text)

        if isinstance(result, dict):
            return result

    except json.JSONDecodeError:
        pass

    # If Gemini added extra text, extract the JSON object.
    start_index = text.find("{")
    end_index = text.rfind("}")

    if start_index == -1 or end_index == -1:
        raise ValueError("Gemini response does not contain valid JSON.")

    json_text = text[start_index:end_index + 1]

    result = json.loads(json_text)

    if not isinstance(result, dict):
        raise ValueError("Gemini JSON response must be an object.")

    return result


def _get_fallback_day_activity(
    interest: str,
    field: str
) -> str:
    """
    Return a safe general activity when Gemini omits a field.
    These suggestions are not verified places.
    """

    activities = INTEREST_ACTIVITIES.get(
        interest,
        INTEREST_ACTIVITIES["nature"]
    )

    return activities[field]


def _normalise_daily_plan_item(
    item: dict,
    index: int,
    travel_date: date,
    interests: list[str],
    style_suggestion: str
) -> dict:
    """
    Normalise one Gemini day.

    Missing or empty fields are filled with general suggestions
    instead of rejecting the entire AI-generated itinerary.
    """

    interest = interests[index % len(interests)]

    theme = item.get("theme")
    morning = item.get("morning")
    afternoon = item.get("afternoon")
    evening = item.get("evening")
    travel_tip = item.get("travel_tip")

    # Use safe defaults when Gemini omits or returns empty fields.
    if not isinstance(theme, str) or not theme.strip():
        theme = interest.capitalize()

    if not isinstance(morning, str) or not morning.strip():
        morning = _get_fallback_day_activity(
            interest,
            "morning"
        )

    if not isinstance(afternoon, str) or not afternoon.strip():
        afternoon = _get_fallback_day_activity(
            interest,
            "afternoon"
        )

    if not isinstance(evening, str) or not evening.strip():
        evening = _get_fallback_day_activity(
            interest,
            "evening"
        )

    if not isinstance(travel_tip, str) or not travel_tip.strip():
        travel_tip = style_suggestion

    current_date = travel_date + timedelta(days=index)

    return {
        "day": index + 1,
        "date": current_date.isoformat(),
        "theme": theme.strip(),
        "morning": morning.strip(),
        "afternoon": afternoon.strip(),
        "evening": evening.strip(),
        "travel_tip": travel_tip.strip()
    }


async def _generate_with_gemini(
    destination: str,
    starting_location: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str]
) -> list[dict]:

    if not settings.GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")

    model = settings.GEMINI_MODEL or "gemini-3.5-flash-lite"

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": settings.GEMINI_API_KEY,
        "Content-Type": "application/json"
    }

    selected_interests = _normalise_interests(interests)

    prompt = f"""
You are TravelMind, an AI travel itinerary assistant.

Create a practical day-wise travel activity plan using these details:

Starting location: {starting_location}
Destination: {destination}, India
Travel date: {travel_date.isoformat()}
Number of days: {number_of_days}
Number of travellers: {travellers}
Total group budget in INR: {budget}
Travel style: {travel_style}
Interests: {", ".join(selected_interests)}

Requirements:
1. Create exactly {number_of_days} daily plans.
2. EVERY day MUST contain all these fields:
   theme, morning, afternoon, evening, travel_tip.
3. Morning, afternoon and evening must each contain a useful activity.
4. Never leave any field empty.
5. Personalise activities according to the destination, interests and travel style.
6. Consider the total group budget, number of travellers and trip duration.
7. Do not create an excessively packed schedule.
8. Include a practical travel tip for every day.
9. Do not invent exact attraction names, restaurant names, hotel names,
   ratings, addresses, opening hours or prices.
10. Do not claim that any place has been verified.
11. Return valid JSON only. Do not include Markdown or code fences.

Return this exact JSON structure:
{{
  "daily_plan": [
    {{
      "day": 1,
      "theme": "Day theme",
      "morning": "Morning activity",
      "afternoon": "Afternoon activity",
      "evening": "Evening activity",
      "travel_tip": "Useful travel tip"
    }}
  ]
}}

Create exactly {number_of_days} objects inside daily_plan.
"""

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 4000,
            "responseMimeType": "application/json"
        }
    }

    async with httpx.AsyncClient(timeout=75.0) as client:
        response = await client.post(
            url,
            headers=headers,
            json=payload
        )

    if response.status_code != 200:
        # Never log request headers or the API key.
        logger.error(
            "Gemini API returned HTTP status %s: %s",
            response.status_code,
            response.text[:1000]
        )
        response.raise_for_status()

    response_data = response.json()

    candidates = response_data.get("candidates", [])

    if not candidates:
        raise ValueError("Gemini returned no response candidates.")

    candidate = candidates[0]

    parts = candidate.get("content", {}).get("parts", [])

    generated_text = "\n".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict) and part.get("text")
    ).strip()

    if not generated_text:
        finish_reason = candidate.get("finishReason", "unknown")

        raise ValueError(
            f"Gemini returned no usable text. Finish reason: {finish_reason}"
        )

    generated_data = _extract_json_response(generated_text)

    daily_plan = generated_data.get("daily_plan")

    if not isinstance(daily_plan, list):
        raise ValueError(
            "Gemini response does not contain a valid daily_plan."
        )

    # Keep the requested number of days strict.
    # An incorrect number of days means the response is not usable.
    if len(daily_plan) != number_of_days:
        raise ValueError(
            f"Gemini returned {len(daily_plan)} days, "
            f"but {number_of_days} days were requested."
        )

    validated_plan = []

    style_suggestion = _get_style_suggestion(travel_style)

    for index, item in enumerate(daily_plan):

        if not isinstance(item, dict):
            raise ValueError(
                f"Gemini returned an invalid item for day {index + 1}."
            )

        # Missing individual fields no longer cause the whole
        # Gemini itinerary to fail.
        normalised_item = _normalise_daily_plan_item(
            item=item,
            index=index,
            travel_date=travel_date,
            interests=selected_interests,
            style_suggestion=style_suggestion
        )

        validated_plan.append(normalised_item)

    logger.info(
        "Gemini returned a valid %s-day itinerary for %s.",
        number_of_days,
        destination
    )

    return validated_plan


async def generate_itinerary(
    starting_location: str,
    destination: str,
    travel_date: date,
    number_of_days: int,
    travellers: int,
    budget: float,
    travel_style: str,
    interests: list[str]
) -> dict:

    # Always create a fallback first.
    # If Gemini fails, the API can still return a usable itinerary.
    itinerary = _build_base_itinerary(
        starting_location=starting_location,
        destination=destination,
        travel_date=travel_date,
        number_of_days=number_of_days,
        travellers=travellers,
        budget=budget,
        travel_style=travel_style,
        interests=interests
    )

    selected_interests = _normalise_interests(interests)

    try:
        ai_daily_plan = await _generate_with_gemini(
            starting_location=starting_location,
            destination=destination,
            travel_date=travel_date,
            number_of_days=number_of_days,
            travellers=travellers,
            budget=budget,
            travel_style=travel_style,
            interests=selected_interests
        )

        itinerary["daily_plan"] = ai_daily_plan
        itinerary["generation_mode"] = "gemini_ai"

        itinerary["important_note"] = (
            "The daily activities were generated by Gemini AI using your "
            "trip preferences. If Gemini omitted an individual activity "
            "field, a general fallback suggestion was used. Exact attractions, "
            "hotels, restaurants, ratings, opening hours and live prices have "
            "not yet been verified. Budget allocation is an estimate, "
            "not a confirmed cost."
        )

        logger.info(
            "Gemini itinerary generated successfully for %s.",
            destination
        )

    except Exception:
        logger.exception(
            "Gemini itinerary generation failed. Using rule-based fallback."
        )

        # Keep the already-created rule-based itinerary.
        itinerary["generation_mode"] = "rule_based_fallback"

    return itinerary
