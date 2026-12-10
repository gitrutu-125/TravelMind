
import math
from typing import Any


# ---------------------------------------------------------
# DEFAULT BUDGET ALLOCATION
# ---------------------------------------------------------

DEFAULT_ALLOCATIONS = {
    "accommodation": 0.35,
    "food": 0.25,
    "transport": 0.25,
    "activities": 0.15,
}


# ---------------------------------------------------------
# VALIDATION
# ---------------------------------------------------------

def _validate_positive_number(
    value: Any,
    field_name: str,
) -> float:

    if isinstance(value, bool):
        raise ValueError(
            f"{field_name} must be a valid number."
        )

    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"{field_name} must be a valid number."
        )

    if not math.isfinite(number) or number <= 0:
        raise ValueError(
            f"{field_name} must be greater than zero."
        )

    return number


def _validate_positive_integer(
    value: Any,
    field_name: str,
) -> int:

    if isinstance(value, bool):
        raise ValueError(
            f"{field_name} must be a valid integer."
        )

    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            f"{field_name} must be a valid integer."
        )

    # Reject values such as 2.5 instead of silently
    # converting them to 2.
    try:
        if float(value) != number:
            raise ValueError(
                f"{field_name} must be a whole number."
            )
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            f"{field_name} must be a valid integer."
        )

    if number < 1:
        raise ValueError(
            f"{field_name} must be at least 1."
        )

    return number


# ---------------------------------------------------------
# BUDGET CATEGORY
# ---------------------------------------------------------

def _get_budget_category(
    per_person_per_day: float,
) -> str:

    if per_person_per_day < 500:
        return "very_tight"

    if per_person_per_day <= 1000:
        return "budget"

    if per_person_per_day <= 2500:
        return "standard"

    if per_person_per_day <= 5000:
        return "comfort"

    return "premium"


# ---------------------------------------------------------
# BUDGET PROFILE
# ---------------------------------------------------------

def calculate_budget_profile(
    total_budget: float,
    travellers: int,
    number_of_days: int,
) -> dict[str, Any]:

    """
    Calculate the budget profile for the complete group trip.

    total_budget:
        Total budget entered by the user for all travellers.

    travellers:
        Total number of people travelling.

    number_of_days:
        Total number of trip days.
    """

    total_budget = _validate_positive_number(
        total_budget,
        "Budget",
    )

    travellers = _validate_positive_integer(
        travellers,
        "Travellers",
    )

    number_of_days = _validate_positive_integer(
        number_of_days,
        "Number of days",
    )

    # Calculate budget for one person for one day.
    per_person_per_day = (
        total_budget / (travellers * number_of_days)
    )

    budget_category = _get_budget_category(
        per_person_per_day
    )

    # Calculate group-level allocation.
    allocations = {
        category: round(
            total_budget * percentage,
            2,
        )
        for category, percentage in DEFAULT_ALLOCATIONS.items()
    }

    return {
        "total_budget": round(total_budget, 2),

        "travellers": travellers,

        "number_of_days": number_of_days,

        "per_person_per_day": round(
            per_person_per_day,
            2,
        ),

        "budget_category": budget_category,

        "allocations": allocations,

        "allocation_percentages": {
            category: round(
                percentage * 100,
                2,
            )
            for category, percentage in DEFAULT_ALLOCATIONS.items()
        },

        "currency": "INR",

        "budget_scope": "complete_group_trip",
    }


# ---------------------------------------------------------
# ESTIMATED COST VALIDATION
# ---------------------------------------------------------

def check_estimated_cost(
    total_budget: float,
    estimated_minimum_cost: float | None,
) -> dict[str, Any]:

    """
    Compare the user's total group budget with a reliable
    estimated minimum trip cost.

    If a trustworthy minimum cost is unavailable,
    return not_verified instead of inventing an estimate.
    """

    total_budget = _validate_positive_number(
        total_budget,
        "Budget",
    )

    if estimated_minimum_cost is None:
        return {
            "status": "not_verified",
            "estimated_minimum_cost": None,
            "shortfall": None,
            "message": (
                "Minimum trip cost could not be verified "
                "using available price information."
            ),
        }

    estimated_minimum_cost = _validate_positive_number(
        estimated_minimum_cost,
        "Estimated minimum cost",
    )

    if total_budget < estimated_minimum_cost:

        shortfall = (
            estimated_minimum_cost - total_budget
        )

        return {
            "status": "below_estimated_minimum",

            "estimated_minimum_cost": round(
                estimated_minimum_cost,
                2,
            ),

            "shortfall": round(
                shortfall,
                2,
            ),

            "message": (
                "Your budget may not cover the estimated "
                "minimum cost for this trip."
            ),
        }

    return {
        "status": "within_estimated_budget",

        "estimated_minimum_cost": round(
            estimated_minimum_cost,
            2,
        ),

        "shortfall": 0,

        "message": (
            "Your budget meets the estimated minimum "
            "cost for this trip."
        ),
    }
