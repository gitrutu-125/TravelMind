import asyncio
import json

from app.services.place_service import discover_places


async def main():
    # Temporary test coordinates: Panaji, Goa.
    latitude = 15.4909
    longitude = 73.8278

    print("Searching for real places near Panaji, Goa...")

    try:
        result = await discover_places(
            latitude=latitude,
            longitude=longitude,
            radius_meters=10000,
        )

        print("\nAPI Status:", result.get("status"))
        print("Data Source:", result.get("source"))
        print("Total places found:", result.get("total_places"))
        print(
            "Search radius:",
            result.get("search_radius_meters"),
            "meters",
        )
        print("Cached:", result.get("cached"))

        print("\nCategory counts:")
        print(
            json.dumps(
                result.get("category_counts", {}),
                indent=4,
            )
        )

        print("\nFirst 15 places:")

        for place in result.get("places", [])[:15]:
            print("\n------------------------------")
            print("Name:", place.get("name"))
            print("Category:", place.get("category"))
            print("Address:", place.get("address"))
            print(
                "Coordinates:",
                place.get("latitude"),
                place.get("longitude"),
            )
            print("Map:", place.get("map_url"))
            print("Rating:", place.get("rating"))
            print("Price:", place.get("estimated_price"))
            print("Website:", place.get("website"))
            print("Data source:", place.get("data_source"))

        print("\nMessage:", result.get("message"))
        print("Data note:", result.get("data_note"))

    except Exception as error:
        print("\nPLACE DISCOVERY ERROR:", error)


if __name__ == "__main__":
    asyncio.run(main())