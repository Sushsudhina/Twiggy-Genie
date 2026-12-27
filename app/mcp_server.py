
import json
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP, Context


mcp = FastMCP(
    "Twiggy Genie",
    host="127.0.0.1",
    port=8001,
)

API_BASE_URL = "http://127.0.0.1:8000"
HTTP_TIMEOUT = 20.0


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _headers_for_customer(ctx: Context) -> dict:
    request = getattr(ctx.request_context, "request", None)

    if request is None:
        raise ValueError("No HTTP request context. Use Streamable HTTP.")

    authorization = request.headers.get("authorization", "").strip()

    if not authorization.lower().startswith("bearer "):
        raise PermissionError("Missing bearer token.")

    token = authorization[7:].strip()

    if not token:
        raise PermissionError("Bearer token is empty.")

    headers = {"Authorization": f"Bearer {token}"}

    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/customers/me",
            headers=headers,
            timeout=HTTP_TIMEOUT,
        )
        response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            raise PermissionError("Invalid or expired bearer token.")
        raise RuntimeError(
            f"Backend authentication failed: {exc.response.text}"
        )

    except httpx.HTTPError as exc:
        raise RuntimeError(f"Cannot reach backend: {exc}")

    return headers


def _request(
    method: str,
    path: str,
    headers: dict,
    params: dict | None = None,
    body: dict | None = None,
) -> str:

    try:
        response = httpx.request(
            method,
            f"{API_BASE_URL}{path}",
            headers=headers,
            params=params,
            json=body,
            timeout=HTTP_TIMEOUT,
        )

        response.raise_for_status()

        try:
            return _json(response.json())
        except ValueError:
            return response.text

    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json()
        except ValueError:
            detail = exc.response.text

        return _json({
            "success": False,
            "status_code": exc.response.status_code,
            "error": detail,
        })

    except httpx.HTTPError as exc:
        return _json({
            "success": False,
            "error": str(exc),
        })


def _tool_error(exc: Exception) -> str:
    return _json({
        "success": False,
        "error": str(exc),
    })


@mcp.tool()
def search_restaurants(
    city: str = "",
    cuisine: str = "",
    *,
    ctx: Context
) -> str:
    """Search restaurants by city and cuisine."""

    try:
        headers = _headers_for_customer(ctx)

        params = {}

        if city.strip():
            params["city"] = city.strip()

        if cuisine.strip():
            params["cuisine"] = cuisine.strip()

        return _request(
            "GET",
            "/api/restaurants",
            headers,
            params=params,
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def get_menu(
    restaurant_id: str,
    *,
    ctx: Context
) -> str:
    """Get a restaurant's food menu."""

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/restaurants/{restaurant_id}/menu",
            headers,
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def add_to_cart(
    cart_id: str,
    dish_id: str,
    quantity: int = 1,
    *,
    ctx: Context
) -> str:
    """Add food to the customer's cart."""

    if quantity < 1:
        return _json({
            "success": False,
            "error": "Quantity must be at least 1."
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            f"/api/carts/{cart_id}/items",
            headers,
            body={
                "dish_id": dish_id,
                "quantity": quantity
            },
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def view_cart(
    cart_id: str,
    *,
    ctx: Context
) -> str:
    """View the customer's cart."""

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/carts/{cart_id}",
            headers,
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def preview_order(
    cart_id: str,
    delivery_address: str,
    *,
    ctx: Context
) -> str:
    """Preview the order and generate a confirmation ID."""

    if not delivery_address.strip():
        return _json({
            "success": False,
            "error": "Delivery address is required."
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/orders/preview",
            headers,
            body={
                "cart_id": cart_id,
                "delivery_address": delivery_address.strip()
            },
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def place_order(
    confirmation_id: str,
    *,
    ctx: Context
) -> str:
    """Place an order using a valid preview confirmation ID."""

    if not confirmation_id.strip():
        return _json({
            "success": False,
            "error": "Confirmation ID is required."
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/orders/place",
            headers,
            body={
                "confirmation_id": confirmation_id.strip()
            },
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def track_order(
    order_id: str,
    *,
    ctx: Context
) -> str:
    """Track a customer's order."""

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/orders/{order_id}",
            headers,
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def cancel_order(
    order_id: str,
    *,
    ctx: Context
) -> str:
    """Cancel an eligible customer order."""

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            f"/api/orders/{order_id}/cancel",
            headers,
        )

    except Exception as exc:
        return _tool_error(exc)


@mcp.tool()
def create_cart(ctx: Context) -> str:
    """Create a cart for the authenticated customer."""

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/carts",
            headers,
        )

    except Exception as exc:
        return _tool_error(exc)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
