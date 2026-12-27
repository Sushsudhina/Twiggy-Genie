
import httpx
from mcp.server.fastmcp import FastMCP

# Create Twiggy Genie MCP server
mcp = FastMCP(
    "Twiggy Genie",
    host="127.0.0.1",
    port=8001
)

API_BASE_URL = "http://127.0.0.1:8000"


# TOOL 1: Search Restaurants
@mcp.tool()
def search_restaurants(city: str = "", cuisine: str = "") -> str:
    """Search restaurants by city and cuisine."""

    params = {}
    if city:
        params["city"] = city
    if cuisine:
        params["cuisine"] = cuisine

    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/restaurants",
            params=params,
            timeout=15.0
        )
        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Restaurant search failed: {error}"


# TOOL 2: Get Restaurant Menu
@mcp.tool()
def get_menu(restaurant_id: str) -> str:
    """Get the food menu for a selected restaurant."""

    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/restaurants/{restaurant_id}/menu",
            timeout=15.0
        )
        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Menu retrieval failed: {error}"


# TOOL 3: Create Cart
@mcp.tool()
def create_cart(access_token: str) -> str:
    """Create a cart for the authenticated customer."""

    try:
        response = httpx.post(
            f"{API_BASE_URL}/api/carts",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            timeout=15.0
        )
        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Cart creation failed: {error}"


# TOOL 4: Add Food to Cart
@mcp.tool()
def add_to_cart(
    access_token: str,
    cart_id: str,
    dish_id: str,
    quantity: int = 1
) -> str:
    """Add a food item to the authenticated customer's cart."""

    if quantity < 1:
        return "Quantity must be at least 1."

    try:
        response = httpx.post(
            f"{API_BASE_URL}/api/carts/{cart_id}/items",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            json={
                "dish_id": dish_id,
                "quantity": quantity
            },
            timeout=15.0
        )
        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Add to cart failed: {error}"

# TOOL 5: Preview Order
@mcp.tool()
def preview_order(
    access_token: str,
    cart_id: str,
    delivery_address: str
) -> str:
    """Preview the order before confirming it."""

    try:
        response = httpx.post(
            f"{API_BASE_URL}/api/orders/preview",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            json={
                "cart_id": cart_id,
                "delivery_address": delivery_address
            },
            timeout=15.0
        )

        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Order preview failed: {error}"

    
# TOOL 6: Place Order
@mcp.tool()
def place_order(
    access_token: str,
    confirmation_id: str
) -> str:
    """Confirm and place an order using its confirmation ID."""

    try:
        response = httpx.post(
            f"{API_BASE_URL}/api/orders/place",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            json={
                "confirmation_id": confirmation_id
            },
            timeout=15.0
        )

        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Order placement failed: {error}"


# TOOL 7: Track Order
@mcp.tool()
def track_order(
    access_token: str,
    order_id: str
) -> str:
    """Track the status and details of a customer's order."""

    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/orders/{order_id}",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            timeout=15.0
        )

        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Order tracking failed: {error}"


# TOOL 8: Cancel Order
@mcp.tool()
def cancel_order(
    access_token: str,
    order_id: str
) -> str:
    """Cancel an order belonging to the authenticated customer."""

    try:
        response = httpx.post(
            f"{API_BASE_URL}/api/orders/{order_id}/cancel",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            timeout=15.0
        )

        response.raise_for_status()
        return response.text

    except httpx.HTTPError as error:
        return f"Order cancellation failed: {error}"

# Start MCP server
if __name__ == "__main__":
    mcp.run(transport="streamable-http")
