
from datetime import date
import logging
from typing import Any

import httpx

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.services.itinerary_service import generate_itinerary
from app.services.place_service import discover_places
from app.services.recommendation_service import build_recommendations


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/trips",
    tags=["Trip Planning"]
)


class TripRequest(BaseModel):
    starting_location: str = Field(min_length=2)
    destination: str = Field(min_length=2)
    travel_date: date
    number_of_days: int = Field(ge=1, le=15)
    travellers: int = Field(ge=1, le=10)
    budget: float = Field(gt=0)
    travel_style: str
    interests: list[str]


async def verify_indian_location(
    location: str,
    field_name: str
) -> dict[str, Any]:

    if not settings.GOOGLE_MAPS_API_KEY:
        logger.error(
            "GOOGLE_MAPS_API_KEY is missing from backend settings."
        )

        raise HTTPException(
            status_code=503,
            detail="Google Maps API key is not configured."
        )

    url = "https://maps.googleapis.com/maps/api/geocode/json"

    params = {
        "address": location,
        "region": "in",
        "key": settings.GOOGLE_MAPS_API_KEY,
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:

            response = await client.get(
                url,
                params=params
            )

            response.raise_for_status()
            data = response.json()

    except httpx.HTTPStatusError as error:
        logger.exception(
            "Google Geocoding HTTP error. Status: %s",
            error.response.status_code
        )

        raise HTTPException(
            status_code=503,
            detail="Google Geocoding API returned an HTTP error."
        )

    except httpx.RequestError:
        logger.exception(
            "Unable to connect to Google Geocoding API."
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Unable to connect to Google location "
                "verification service."
            )
        )

    except ValueError:
        logger.exception(
            "Google Geocoding returned an invalid response."
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Invalid response from Google location "
                "verification service."
            )
        )

    google_status = data.get("status")

    logger.info(
        "Google Geocoding status for %s: %s",
        field_name,
        google_status
    )

    if google_status == "ZERO_RESULTS":
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid {field_name}. "
                "Please enter a valid location in India."
            )
        )

    if google_status != "OK":
        logger.error(
            "Google Geocoding failed. Status: %s | Error: %s",
            google_status,
            data.get("error_message", "No additional error message")
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Google location verification failed. "
                f"Google status: {google_status}. "
                "Check your backend terminal for details."
            )
        )

    # Find an Indian result and extract its coordinates.
    for result in data.get("results", []):

        country_codes = []

        for component in result.get("address_components", []):

            if "country" in component.get("types", []):

                country_codes.append(
                    component.get("short_name", "").upper()
                )

        if "IN" not in country_codes:
            continue

        location_data = (
            result.get("geometry", {}).get("location", {})
        )

        latitude = location_data.get("lat")
        longitude = location_data.get("lng")

        if latitude is None or longitude is None:
            continue

        logger.info(
            "%s verified as an Indian location.",
            field_name
        )

        return {
            "verified": True,
            "formatted_address": result.get(
                "formatted_address",
                location
            ),
            "latitude": latitude,
            "longitude": longitude
        }

    # If Google found results but none were in India.
    all_country_codes = []

    for result in data.get("results", []):

        for component in result.get("address_components", []):

            if "country" in component.get("types", []):

                all_country_codes.append(
                    component.get("short_name", "").upper()
                )

    if all_country_codes and "IN" not in all_country_codes:

        raise HTTPException(
            status_code=400,
            detail=(
                f"{field_name.capitalize()} must be within India. "
                "TravelMind currently supports Indian locations only."
            )
        )

    raise HTTPException(
        status_code=400,
        detail=(
            f"Could not identify the country for {field_name}. "
            "Please enter a more specific location, "
            "such as Pune, Maharashtra."
        )
    )


@router.post("/generate")
async def generate_trip(trip: TripRequest):

    # Step 1: Verify starting location.
    starting_location_data = await verify_indian_location(
        trip.starting_location,
        "starting location"
    )

    # Step 2: Verify destination and obtain its coordinates.
    destination_data = await verify_indian_location(
        trip.destination,
        "destination"
    )

    # Step 3: Generate itinerary using the existing Gemini service.
    itinerary = await generate_itinerary(
        starting_location=trip.starting_location,
        destination=trip.destination,
        travel_date=trip.travel_date,
        number_of_days=trip.number_of_days,
        travellers=trip.travellers,
        budget=trip.budget,
        travel_style=trip.travel_style,
        interests=trip.interests
    )

    generation_mode = itinerary.get(
        "generation_mode",
        "rule_based_fallback"
    )

    # Step 4: Discover actual places around the destination.
    # Place discovery is optional: its failure must not stop trip generation.
    try:

        place_result = await discover_places(
            latitude=destination_data["latitude"],
            longitude=destination_data["longitude"]
        )

    except Exception:
        logger.exception(
            "Unexpected error during place discovery for %s.",
            trip.destination
        )

        place_result = {
            "status": "unavailable",
            "source": "OpenStreetMap",
            "total_places": 0,
            "search_radius_meters": 20000,
            "places": [],
            "message": (
                "Place discovery is temporarily unavailable. "
                "Your itinerary was generated successfully."
            ),
        }

    places = place_result.get("places", [])

    # Step 5: Organise places and calculate budget context.
    recommendations = build_recommendations(
        places=places,
        budget=trip.budget,
        travellers=trip.travellers,
        number_of_days=trip.number_of_days,
        interests=trip.interests
    )

    logger.info(
        "Trip generated for %s. "
        "Itinerary mode: %s. "
        "Places found: %s. "
        "Place discovery status: %s.",
        trip.destination,
        generation_mode,
        len(places),
        place_result.get("status")
    )

    # Step 6: Return trip, itinerary and place recommendations.
    return {
        "status": "success",

        "message": (
            "Your trip itinerary has been generated successfully!"
        ),

        "generation_mode": generation_mode,

        "trip": {
            "starting_location": trip.starting_location,
            "destination": trip.destination,
            "travel_date": trip.travel_date.isoformat(),
            "number_of_days": trip.number_of_days,
            "travellers": trip.travellers,
            "budget": trip.budget,
            "travel_style": trip.travel_style,
            "interests": trip.interests
        },

        "verified_locations": {
            "starting_location": starting_location_data,
            "destination": destination_data
        },

        "itinerary": itinerary,

        "place_discovery": {
            "status": place_result.get("status"),
            "source": place_result.get("source"),
            "total_places": place_result.get("total_places", 0),
            "search_radius_meters": place_result.get(
                "search_radius_meters"
            ),
            "message": place_result.get("message"),
        },

        "recommendations": recommendations
    }
