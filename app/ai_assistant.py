
import re
import json
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


MCP_SERVER_URL = "http://127.0.0.1:8001/mcp"


def understand_request(message: str):
    """Understand a customer's food request using rule-based logic."""

    text = message.lower().strip()

    intent = {
        "action": "search_food",
        "city": "",
        "cuisine": "",
        "food_type": "",
        "jain_friendly": False,
        "spice_level": "",
        "max_price": None,
        "dish_name": "",
        "message": message
    }

    # Detect city
    cities = [
        "bengaluru", "bangalore", "hyderabad",
        "chennai", "mumbai", "delhi"
    ]

    for city in cities:
        if city in text:
            intent["city"] = city.title()

            if city == "bangalore":
                intent["city"] = "Bengaluru"

            break

    # Detect cuisine
    cuisines = [
        "south indian", "north indian", "chinese",
        "italian", "mexican", "continental",
        "indian", "punjabi"
    ]

    for cuisine in cuisines:
        if cuisine in text:
            intent["cuisine"] = cuisine.title()
            break

    # Detect specific dishes (longer names first)
    known_dishes = [
        "chicken biryani",
        "mutton biryani",
        "vegetable biryani",
        "paneer biryani",
        "veg biryani",
        "hyderabadi biryani",
        "dum biryani",
        "butter chicken",
        "chicken kathi roll",
        "chicken fried rice",
        "chicken noodles",
        "kung pao chicken",
        "chettinad chicken",
        "mysore masala dosa",
        "masala dosa",
        "plain dosa",
        "rava dosa",
        "rava upma",
        "idli sambar",
        "medu vada",
        "lemon rice",
        "paneer butter masala",
        "paneer tikka",
        "chole bhature",
        "pav bhaji",
        "fried rice",
        "noodles",
        "biryani",
        "pizza",
        "pasta",
        "burger",
        "sandwich",
        "dosa",
        "idli",
        "vada",
        "upma",
        "samosa",
        "rogan josh",
        "gulab jamun",
        "rasmalai",
        "fruit custard",
        "peanut chikki"
    ]

    for dish_name in known_dishes:
        if re.search(
            r"\b" + re.escape(dish_name) + r"\b",
            text
        ):
            intent["dish_name"] = dish_name
            break

    # Detect food preference
    if re.search(r"\bjain\b", text):
        intent["food_type"] = "Veg"
        intent["jain_friendly"] = True

    elif re.search(
        r"\bnon[\s-]?veg(?:etarian)?\b|\bchicken\b|\bmutton\b|\bfish\b|\bseafood\b",
        text
    ):
        intent["food_type"] = "Non-Veg"

    elif re.search(r"\bveg(?:etarian)?\b", text):
        intent["food_type"] = "Veg"

    # Detect spice preference
    if any(word in text for word in [
        "mild", "less spicy", "not spicy", "low spice"
    ]):
        intent["spice_level"] = "Low"

    elif any(word in text for word in [
        "medium spicy", "moderate spicy"
    ]):
        intent["spice_level"] = "Medium"

    elif any(word in text for word in [
        "very spicy", "hot spicy", "extra spicy"
    ]):
        intent["spice_level"] = "High"

    # Detect maximum price
    price_match = re.search(
        r"(?:under|below|less than|within|budget of)\s*₹?\s*(\d+)",
        text
    )

    if price_match:
        intent["max_price"] = int(price_match.group(1))

    # Detect customer action
    if any(word in text for word in [
        "show menu", "menu of"
    ]):
        intent["action"] = "get_menu"

    elif any(word in text for word in [
        "track my order", "where is my order"
    ]):
        intent["action"] = "track_order"

    elif any(word in text for word in [
        "cancel my order", "cancel order"
    ]):
        intent["action"] = "cancel_order"

    elif any(word in text for word in [
        "cart", "add this", "add to cart"
    ]):
        intent["action"] = "manage_cart"

    return intent


def generate_response(intent: dict):
    """Generate a friendly response."""

    if intent["action"] == "track_order":
        return "Sure! Let me help you track your order."

    if intent["action"] == "cancel_order":
        return "I can help you with cancelling your order."

    if intent["action"] == "get_menu":
        return "Sure! Let's explore the restaurant menu."

    if intent["action"] == "manage_cart":
        return "Great! Let's manage your food cart."

    preferences = []

    if intent["dish_name"]:
        preferences.append(intent["dish_name"].title())

    if intent["food_type"]:
        preferences.append(intent["food_type"])

    if intent["jain_friendly"]:
        preferences.append("Jain-friendly")

    if intent["cuisine"]:
        preferences.append(intent["cuisine"])

    if intent["spice_level"]:
        preferences.append(intent["spice_level"] + " spice")

    if intent["max_price"] is not None:
        preferences.append(f"under ₹{intent['max_price']}")

    if intent["city"]:
        preferences.append("in " + intent["city"])

    if preferences:
        return (
            "Got it! ✨ I'll look for "
            + ", ".join(preferences)
            + "."
        )

    return (
        "Welcome to Twiggy Genie! 🧞 "
        "Tell me what food you're craving."
    )


def parse_mcp_result(result):
    """Convert MCP text output into a Python dictionary."""

    for item in result.content:
        if hasattr(item, "text"):
            try:
                data = json.loads(item.text)

                if (
                    isinstance(data, dict)
                    and isinstance(data.get("result"), str)
                ):
                    data = json.loads(data["result"])

                return data if isinstance(data, dict) else {}

            except (json.JSONDecodeError, TypeError):
                continue

    return {}


def filter_dishes(menu, intent):
    """Filter menu dishes using customer preferences."""

    matching_dishes = []

    for dish in menu:

        dish_name = str(dish.get("name", "")).lower()

        # Specific dish filtering
        requested_dish = intent["dish_name"]

        if requested_dish:
            requested_words = requested_dish.lower().split()

            if not all(word in dish_name for word in requested_words):
                continue

        # Vegetarian and non-vegetarian filtering
        veg_type = str(
            dish.get("veg_type", "")
        ).lower().strip()

        if intent["food_type"] == "Veg":
            if veg_type not in ["veg", "vegetarian"]:
                continue

        elif intent["food_type"] == "Non-Veg":
            if veg_type not in [
                "nonveg",
                "non-veg",
                "non veg",
                "non-vegetarian"
            ]:
                continue

        # Jain-friendly filtering
        if intent["jain_friendly"]:
            jain_value = dish.get("jain_friendly", False)

            if str(jain_value).lower() not in ["true", "1"]:
                continue

        # Maximum price filtering
        if intent["max_price"] is not None:
            try:
                if float(dish.get("price", 0)) > intent["max_price"]:
                    continue
            except (ValueError, TypeError):
                continue

        # Spice-level filtering
        try:
            spice_level = int(dish.get("spice_level", 0))
        except (ValueError, TypeError):
            spice_level = 0

        spice = intent["spice_level"]

        if spice == "Low" and spice_level > 2:
            continue

        if spice == "Medium" and spice_level != 3:
            continue

        if spice == "High" and spice_level < 4:
            continue

        matching_dishes.append(dish)

    return matching_dishes


def get_dish_rating(dish):
    """Safely convert dish rating into a number."""

    try:
        return float(dish.get("rating") or 0)
    except (ValueError, TypeError):
        return 0.0


def get_dish_group_name(dish):
    """Group different variants of the same dish."""

    name = str(dish.get("name", "")).strip().lower()

    variants = [
        "regular", "combo", "large",
        "special", "small", "medium"
    ]

    for variant in variants:
        name = re.sub(
            r"\s*\(" + re.escape(variant) + r"\)\s*$",
            "",
            name,
            flags=re.IGNORECASE
        )

    return name.strip()


def get_dish_category_priority(dish):
    """
    Give general meal recommendations priority over desserts
    and snacks. This is a name-based heuristic.
    """

    name = str(dish.get("name", "")).lower()

    desserts = [
        "gulab jamun", "rasmalai", "fruit custard",
        "ice cream", "brownie", "cake", "sweet",
        "chikki", "dessert"
    ]

    snacks = [
        "samosa", "vada", "pakora", "puff",
        "fries", "chips", "snack"
    ]

    main_courses = [
        "biryani", "paneer", "chicken", "mutton",
        "rogan josh", "fried rice", "noodles",
        "pizza", "pasta", "burger", "sandwich",
        "dosa", "idli", "rice", "chole bhature",
        "pav bhaji", "roll", "thali", "curry",
        "upma"
    ]

    if any(word in name for word in desserts):
        return 1

    if any(word in name for word in snacks):
        return 2

    if any(word in name for word in main_courses):
        return 4

    return 3


def get_dish_sort_key(dish, intent):
    """Sort dishes by relevance and rating."""

    rating = get_dish_rating(dish)

    if intent["dish_name"]:
        return (rating, get_dish_category_priority(dish))

    return (
        get_dish_category_priority(dish),
        rating
    )


async def search_restaurants_with_mcp(
    intent: dict,
    authorization: str = None
):
    """
    Search restaurants through MCP and return matching dishes.

    authorization should contain the complete Bearer token value,
    for example: 'Bearer eyJ...'
    """

    headers = {}

    if authorization:
        token = authorization.strip()

        if token.lower().startswith("bearer "):
            headers["Authorization"] = token
        else:
            headers["Authorization"] = f"Bearer {token}"

    try:
        async with streamablehttp_client(
            MCP_SERVER_URL,
            headers=headers if headers else None
        ) as (
            read_stream,
            write_stream,
            _
        ):
            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()

                # Step 1: Search restaurants
                restaurant_result = await session.call_tool(
                    "search_restaurants",
                    arguments={
                        "city": intent.get("city", ""),
                        "cuisine": intent.get("cuisine", "")
                    }
                )

                if restaurant_result.isError:
                    return {
                        "success": False,
                        "message": "Restaurant search failed.",
                        "restaurants": [],
                        "total_restaurants": 0
                    }

                restaurant_data = parse_mcp_result(
                    restaurant_result
                )

                restaurants = restaurant_data.get(
                    "restaurants", []
                )

                if not restaurants:
                    return {
                        "success": True,
                        "message": (
                            "Sorry! I couldn't find restaurants "
                            "matching your location or cuisine."
                        ),
                        "restaurants": [],
                        "total_restaurants": 0
                    }

                restaurant_results = []

                # Step 2: Retrieve and filter menus
                for restaurant in restaurants:

                    restaurant_id = restaurant.get("id")
                    restaurant_name = restaurant.get(
                        "name", "Restaurant"
                    )

                    if not restaurant_id:
                        continue

                    menu_result = await session.call_tool(
                        "get_menu",
                        arguments={
                            "restaurant_id": restaurant_id
                        }
                    )

                    if menu_result.isError:
                        continue

                    menu_data = parse_mcp_result(menu_result)

                    dishes = menu_data.get("menu", [])

                    matching_dishes = filter_dishes(
                        dishes,
                        intent
                    )

                    if not matching_dishes:
                        continue

                    # Step 3: Remove duplicate dish variants
                    unique_dishes = {}

                    for dish in matching_dishes:

                        name = get_dish_group_name(dish)

                        if not name:
                            continue

                        if (
                            name not in unique_dishes
                            or get_dish_rating(dish)
                            > get_dish_rating(unique_dishes[name])
                        ):
                            unique_dishes[name] = dish

                    # Step 4: Sort dishes
                    sorted_dishes = sorted(
                        unique_dishes.values(),
                        key=lambda dish: get_dish_sort_key(
                            dish, intent
                        ),
                        reverse=True
                    )

                    top_dishes = sorted_dishes[:5]

                    if not top_dishes:
                        continue

                    average_rating = sum(
                        get_dish_rating(dish)
                        for dish in top_dishes
                    ) / len(top_dishes)

                    restaurant_results.append({
                        "id": restaurant_id,
                        "name": restaurant_name,
                        "city": restaurant.get("city", ""),
                        "cuisine": restaurant.get("cuisine", ""),
                        "rating": average_rating,
                        "dishes": top_dishes
                    })

                # Step 5: Handle no matching dishes
                if not restaurant_results:

                    if intent.get("dish_name"):
                        message = (
                            f"Sorry! I couldn't find "
                            f"{intent['dish_name'].title()} "
                            "matching all your preferences."
                        )
                    else:
                        message = (
                            "Sorry! No dishes matched "
                            "all your preferences."
                        )

                    return {
                        "success": True,
                        "message": message,
                        "restaurants": [],
                        "total_restaurants": 0
                    }

                # Step 6: Sort restaurants by average dish rating
                restaurant_results.sort(
                    key=lambda restaurant: restaurant["rating"],
                    reverse=True
                )

                # Step 7: Return top five restaurants
                top_restaurants = restaurant_results[:5]

                return {
                    "success": True,
                    "message": (
                        f"Found {len(top_restaurants)} restaurants "
                        "with matching dishes."
                    ),
                    "restaurants": top_restaurants,
                    "total_restaurants": len(top_restaurants)
                }

    except Exception as error:
        print("MCP restaurant search error:", str(error))

        return {
            "success": False,
            "message": (
                "I couldn't complete the restaurant search. "
                "Please try again."
            ),
            "restaurants": [],
            "total_restaurants": 0
        }


if __name__ == "__main__":

    print("🧞 Welcome to Twiggy Genie!")
    print("Your cravings. Your choices. Your food genie.")
    print("Type 'exit' to stop.\n")

    while True:

        user_message = input("You: ")

        if user_message.lower().strip() == "exit":
            print("Twiggy: Happy eating! ✨")
            break

        result = understand_request(user_message)

        print("\nTwiggy:", generate_response(result))
        print("Detected preferences:", result)

        if result["action"] == "search_food":
            search_result = asyncio.run(
                search_restaurants_with_mcp(result)
            )

            print(search_result.get("message", ""))

            for restaurant in search_result.get("restaurants", []):
                print(f"\n🍽️ {restaurant['name']}")

                for dish in restaurant.get("dishes", []):
                    print(
                        f"{dish.get('name')} | "
                        f"₹{dish.get('price')} | "
                        f"⭐ {dish.get('rating')}"
                    )

        print()
