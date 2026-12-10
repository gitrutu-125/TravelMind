
import logging
from datetime import date, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.services.budget_service import calculate_budget_profile
from app.services.itinerary_service import generate_itinerary
from app.services.place_service import discover_places
from app.services.recommendation_service import build_recommendations


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/trips",
    tags=["Trips"],
)


# ---------------------------------------------------------
# REQUEST MODEL
# ---------------------------------------------------------

class TripRequest(BaseModel):

    starting_location: str = Field(
        min_length=2,
        max_length=150,
    )

    destination: str = Field(
        min_length=2,
        max_length=150,
    )

    travel_date: date

    number_of_days: int = Field(
        ge=1,
        le=15,
    )

    travellers: int = Field(
        ge=1,
        le=10,
    )

    budget: float = Field(
        gt=0,
        allow_inf_nan=False,
    )

    travel_style: str = Field(
        min_length=2,
        max_length=50,
    )

    interests: list[str] = Field(
        min_length=1,
    )


# ---------------------------------------------------------
# GEOAPIFY LOCATION VERIFICATION
# ---------------------------------------------------------

async def verify_indian_location(
    location: str,
    field_name: str,
) -> dict[str, Any]:

    api_key = getattr(
        settings,
        "GEOAPIFY_API_KEY",
        None,
    )

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail=(
                "Geoapify API key is not configured. "
                "Please check the backend environment settings."
            ),
        )

    url = "https://api.geoapify.com/v1/geocode/search"

    params = {
        "text": location,
        "filter": "countrycode:in",
        "format": "json",
        "limit": 5,
        "lang": "en",
        "apiKey": api_key,
    }

    try:

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0),
        ) as client:

            response = await client.get(
                url,
                params=params,
            )

            response.raise_for_status()

            data = response.json()

    except httpx.HTTPStatusError as exc:

        status_code = exc.response.status_code

        logger.error(
            "Geoapify HTTP error for %s: %s",
            field_name,
            status_code,
        )

        if status_code in (401, 403):
            detail = (
                "Geoapify authentication failed. "
                "Check your API key."
            )

        elif status_code == 429:
            detail = (
                "Geoapify request limit reached. "
                "Please try again later."
            )

        else:
            detail = (
                f"Unable to verify {field_name}. "
                "Please try again later."
            )

        raise HTTPException(
            status_code=503,
            detail=detail,
        )

    except httpx.RequestError:

        logger.error(
            "Geoapify connection error for %s.",
            field_name,
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Unable to connect to the location service. "
                "Please try again."
            ),
        )

    except ValueError as exc:

        logger.error(
            "Invalid Geoapify response: %s",
            exc,
        )

        raise HTTPException(
            status_code=503,
            detail="Invalid response from location service.",
        )

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=503,
            detail="Invalid location service response.",
        )

    results = data.get("results", [])

    if not isinstance(results, list) or not results:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{field_name.capitalize()} could not be found. "
                "Please enter a valid Indian city or location."
            ),
        )

    for result in results:

        if not isinstance(result, dict):
            continue

        country_code = str(
            result.get("country_code", "")
        ).lower()

        latitude = result.get("lat")
        longitude = result.get("lon")

        if country_code != "in":
            continue

        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (TypeError, ValueError):
            continue

        if not (
            -90 <= latitude <= 90
            and -180 <= longitude <= 180
        ):
            continue

        return {
            "verified": True,
            "formatted_address": result.get(
                "formatted",
                location,
            ),
            "latitude": latitude,
            "longitude": longitude,
            "country_code": "IN",
            "source": "Geoapify",
        }

    raise HTTPException(
        status_code=400,
        detail=(
            f"{field_name.capitalize()} must be a valid "
            "location in India."
        ),
    )


# ---------------------------------------------------------
# PLACE DISCOVERY
# ---------------------------------------------------------

async def get_destination_places(
    latitude: float,
    longitude: float,
) -> dict[str, Any]:

    try:

        result = await discover_places(
            latitude=latitude,
            longitude=longitude,
        )

        if not isinstance(result, dict):
            logger.warning(
                "Place discovery returned an invalid response."
            )

            return {
                "status": "unavailable",
                "source": "Unknown",
                "total_found": 0,
                "places": [],
                "message": (
                    "Place discovery returned an invalid response."
                ),
            }

        places = result.get("places", [])

        if not isinstance(places, list):
            places = []

        result["places"] = places

        result.setdefault(
            "status",
            "success" if places else "unavailable",
        )

        result.setdefault(
            "total_found",
            len(places),
        )

        result.setdefault(
            "source",
            "Unknown",
        )

        return result

    except Exception:

        logger.error(
            "Destination place discovery failed.",
        )

        return {
            "status": "unavailable",
            "source": "Unknown",
            "total_found": 0,
            "places": [],
            "message": (
                "Real-place discovery is temporarily unavailable. "
                "The AI itinerary can still be displayed."
            ),
        }


# ---------------------------------------------------------
# GENERATE TRIP
# ---------------------------------------------------------

@router.post("/generate")
async def generate_trip(
    request: TripRequest,
):

    logger.info(
        "Trip generation requested: %s to %s",
        request.starting_location,
        request.destination,
    )

    # -----------------------------------------------------
    # 1. VERIFY STARTING LOCATION
    # -----------------------------------------------------

    starting_location = await verify_indian_location(
        request.starting_location,
        "starting location",
    )

    # -----------------------------------------------------
    # 2. VERIFY DESTINATION
    # -----------------------------------------------------

    destination = await verify_indian_location(
        request.destination,
        "destination",
    )

    # -----------------------------------------------------
    # 3. CALCULATE GROUP BUDGET
    # -----------------------------------------------------

    try:

        budget_analysis = calculate_budget_profile(
            total_budget=request.budget,
            travellers=request.travellers,
            number_of_days=request.number_of_days,
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    # -----------------------------------------------------
    # 4. GENERATE AI ITINERARY
    # -----------------------------------------------------

    try:

        itinerary = await generate_itinerary(
            starting_location=request.starting_location,
            destination=request.destination,
            travel_date=request.travel_date,
            number_of_days=request.number_of_days,
            travellers=request.travellers,
            budget=request.budget,
            travel_style=request.travel_style,
            interests=request.interests,
        )

    except Exception as exc:

        logger.exception(
            "Itinerary generation failed: %s",
            exc,
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Unable to generate the trip itinerary. "
                "Please try again."
            ),
        )

    # -----------------------------------------------------
    # 5. DISCOVER REAL PLACES
    # -----------------------------------------------------

    place_discovery = await get_destination_places(
        latitude=destination["latitude"],
        longitude=destination["longitude"],
    )

    discovered_places = place_discovery.get(
        "places",
        [],
    )

    # -----------------------------------------------------
    # 6. BUILD RECOMMENDATIONS
    # -----------------------------------------------------

    try:

        recommendations = build_recommendations(
            places=discovered_places,
            budget=request.budget,
            travellers=request.travellers,
            number_of_days=request.number_of_days,
            interests=request.interests,
        )

    except Exception as exc:

        logger.exception(
            "Recommendation generation failed: %s",
            exc,
        )

        recommendations = {
            "status": "unavailable",
            "total_recommendations": 0,
            "categories": {},
            "daily_recommendations": [],
            "message": (
                "Place recommendations are temporarily unavailable."
            ),
        }

    # -----------------------------------------------------
    # 7. TRIP INFORMATION
    # -----------------------------------------------------

    trip_information = {
        "starting_location": request.starting_location,
        "destination": request.destination,
        "travel_date": request.travel_date.isoformat(),
        "return_date": (
                request.travel_date
                + timedelta(days=request.number_of_days - 1)
            ).isoformat(),
        "number_of_days": request.number_of_days,
        "travellers": request.travellers,
        "budget": request.budget,
        "currency": "INR",
        "travel_style": request.travel_style,
        "interests": request.interests,
    }

    # -----------------------------------------------------
    # 8. COMPLETE API RESPONSE
    # -----------------------------------------------------

    response = {
        "status": "success",

        "message": (
            "Your trip itinerary has been generated successfully!"
        ),

        "generation_mode": itinerary.get(
            "generation_mode",
            "rule_based_fallback",
        ),

        "trip": trip_information,

        "verified_locations": {
            "starting_location": starting_location,
            "destination": destination,
        },

        "budget_analysis": budget_analysis,

        "itinerary": itinerary,

        "place_discovery": place_discovery,

        "recommendations": recommendations,
    }

    logger.info(
        "Trip generated successfully. Mode: %s, Places: %s",
        response["generation_mode"],
        place_discovery.get("total_found", 0),
    )

    return response
