
import logging
import json
import time
from datetime import date, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.services.budget_service import calculate_budget_profile
from app.services.itinerary_service import generate_itinerary
from app.services.place_service import discover_places
from app.services.recommendation_service import build_recommendations
from app.database import get_db
from app.models.saved_trip import SavedTrip
from app.models.user import User
from app.core.dependencies import get_current_user


logger = logging.getLogger(__name__)
_DESTINATION_INFO_CACHE: dict[str, tuple[float, dict[str, str]]] = {}

router = APIRouter(
    prefix="/trips",
    tags=["Trips"],
)


class SavedTripRequest(BaseModel):
    destination: str = Field(min_length=2, max_length=150)
    itinerary: dict


@router.get("/saved")
def list_saved_trips(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trips = (db.query(SavedTrip)
             .filter(SavedTrip.user_id == current_user.id)
             .order_by(SavedTrip.created_at.desc())
             .all())
    return {"trips": [
        {"id": trip.id, "destination": trip.destination,
         "itinerary": trip.itinerary,
         "created_at": trip.created_at.isoformat() if trip.created_at else None}
        for trip in trips
    ]}


@router.post("/saved", status_code=status.HTTP_201_CREATED)
def save_trip(
    request: SavedTripRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = SavedTrip(
        user_id=current_user.id,
        destination=request.destination.strip(),
        itinerary=request.itinerary,
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return {"id": trip.id, "destination": trip.destination,
            "itinerary": trip.itinerary}


@router.delete("/saved/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = (db.query(SavedTrip)
            .filter(SavedTrip.id == trip_id,
                    SavedTrip.user_id == current_user.id)
            .first())
    if trip is None:
        raise HTTPException(status_code=404, detail="Saved trip not found")
    db.delete(trip)
    db.commit()


@router.get("/explore")
async def explore_destination(
    destination: str = Query(min_length=2, max_length=150),
):
    """Return verified Indian destination coordinates and discovered places."""
    location = await verify_indian_location(destination, "destination")
    places = await get_destination_places(
        latitude=location["latitude"],
        longitude=location["longitude"],
    )
    destination_info = await get_destination_information(
        destination=destination,
        location=location,
        places=places.get("places", []),
    )
    return {
        "destination": destination,
        "location": location,
        **destination_info,
        "place_discovery": places,
    }


async def get_destination_information(
    destination: str,
    location: dict[str, Any],
    places: list[dict[str, Any]],
) -> dict[str, str]:
    """Return optional Gemini context grounded in verified location/place data."""
    unavailable = {
        "overview": "",
        "culture": "",
        "local_food": "",
        "best_time_to_visit": "",
        "travel_tips": "",
    }
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        return unavailable

    cache_key = f"{destination.casefold()}:{location.get('latitude')}:{location.get('longitude')}"
    cached = _DESTINATION_INFO_CACHE.get(cache_key)
    if cached and time.monotonic() - cached[0] < 86400:
        return cached[1]

    evidence = [
        {"name": place.get("name"), "category": place.get("category")}
        for place in places[:30]
        if isinstance(place, dict)
    ]
    prompt = (
        "Create concise travel-guide fields for this verified Indian location. "
        "Treat the JSON evidence as the only verified local place data. "
        "Use general established knowledge for culture, food and seasons only "
        "when confident; otherwise return an empty string for that field. "
        "Do not invent venues, prices, hours, events or safety guarantees. "
        "Return only a JSON object with string keys overview, culture, "
        "local_food, best_time_to_visit, travel_tips.\nVERIFIED INPUT:\n"
        + json.dumps({"destination": destination, "location": location, "places": evidence})
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700, "responseMimeType": "application/json"},
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
            response = await client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
            response.raise_for_status()
            response_data = response.json()
        text = response_data["candidates"][0]["content"]["parts"][0]["text"]
        generated = json.loads(text)
        result = {
            key: str(generated.get(key, "")).strip()
            for key in unavailable
        }
        _DESTINATION_INFO_CACHE[cache_key] = (time.monotonic(), result)
        return result
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        logger.info("Optional destination information unavailable for %s", destination)
        return unavailable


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
