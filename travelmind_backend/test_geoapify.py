
import asyncio
import json

from app.services.place_service import discover_places


async def main():
    print("Testing TravelMind place discovery...")
    print("Destination: Panaji, Goa")

    result = await discover_places(
        latitude=15.4909,
        longitude=73.8278,
        radius_meters=10000
    )

    print("\nAPI STATUS:", result.get("status"))
    print("DATA SOURCE:", result.get("source"))
    print("TOTAL PLACES:", result.get("total_places"))
    print("CATEGORY COUNTS:")
    print(json.dumps(
        result.get("category_counts", {}),
        indent=4
    ))

    print("\nSAMPLE PLACES:")

    for place in result.get("places", [])[:20]:
        print(
            f"{place.get('name')} | "
            f"{place.get('category')} | "
            f"Rating: {place.get('rating')} | "
            f"Price: {place.get('price')}"
        )

    print("\nDATA NOTE:")
    print(result.get("data_note"))


if __name__ == "__main__":
    asyncio.run(main())
