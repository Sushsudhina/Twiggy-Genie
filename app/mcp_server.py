
"""Twiggy Genie MCP server.

The caller's bearer token is read from the incoming Streamable HTTP request
and forwarded to the Twiggy REST API. Tokens are never tool arguments.
"""

import json
import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP, Context


mcp = FastMCP(
    "Twiggy Genie",
    host="0.0.0.0",
    port=int(os.getenv("PORT", "8001")),
)

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000",
)

HTTP_TIMEOUT = 20.0


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _headers_for_customer(ctx: Context) -> dict[str, str]:
    """Read and validate the bearer token supplied to this MCP HTTP request."""
    request = getattr(ctx.request_context, "request", None)

    if request is None:
        raise ValueError(
            "No HTTP request context is available. "
            "Connect using Streamable HTTP."
        )

    authorization = request.headers.get("authorization", "").strip()

    if not authorization.lower().startswith("bearer "):
        raise PermissionError(
            "Missing bearer token. Authorize with: Bearer <token>."
        )

    token = authorization[7:].strip()

    if not token:
        raise PermissionError("Bearer token is empty.")

    headers = {"Authorization": f"Bearer {token}"}

    # Validate the token with the backend before executing any tool.
    try:
        response = httpx.get(
            f"{API_BASE_URL}/api/customers/me",
            headers=headers,
            timeout=HTTP_TIMEOUT,
        )
        response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code

        if status in (401, 403):
            raise PermissionError(
                "Bearer token is invalid or expired."
            ) from exc

        raise RuntimeError(
            f"Backend authentication check failed ({status}): "
            f"{exc.response.text}"
        ) from exc

    except httpx.HTTPError as exc:
        raise RuntimeError(
            f"Cannot reach Twiggy backend: {exc}"
        ) from exc

    return headers


def _request(
    method: str,
    path: str,
    *,
    headers: dict[str, str],
    params: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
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
            "error": f"Backend request failed: {exc}",
        })


def _tool_error(exc: Exception) -> str:
    if isinstance(exc, PermissionError):
        return _json({
            "success": False,
            "status_code": 401,
            "error": str(exc),
        })

    if isinstance(exc, ValueError):
        return _json({
            "success": False,
            "status_code": 401,
            "error": str(exc),
        })

    return _json({
        "success": False,
        "error": str(exc),
    })


# Required tool 1
@mcp.tool()
def search_restaurants(
    city: str = "",
    cuisine: str = "",
    *,
    ctx: Context,
) -> str:
    """Search restaurants by city and cuisine."""
    try:
        headers = _headers_for_customer(ctx)
        params: dict[str, str] = {}

        if city.strip():
            params["city"] = city.strip()

        if cuisine.strip():
            params["cuisine"] = cuisine.strip()

        return _request(
            "GET",
            "/api/restaurants",
            headers=headers,
            params=params,
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 2
@mcp.tool()
def get_menu(restaurant_id: str, *, ctx: Context) -> str:
    """Get the menu for a restaurant by its restaurant ID."""
    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/restaurants/{restaurant_id}/menu",
            headers=headers,
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 3
@mcp.tool()
def add_to_cart(
    cart_id: str,
    dish_id: str,
    quantity: int = 1,
    *,
    ctx: Context,
) -> str:
    """Add a dish to the authenticated customer's cart."""
    if quantity < 1:
        return _json({
            "success": False,
            "error": "Quantity must be at least 1.",
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            f"/api/carts/{cart_id}/items",
            headers=headers,
            body={
                "dish_id": dish_id,
                "quantity": quantity,
            },
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 4
@mcp.tool()
def view_cart(cart_id: str, *, ctx: Context) -> str:
    """View the authenticated customer's cart and its total."""
    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/carts/{cart_id}",
            headers=headers,
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 5
@mcp.tool()
def preview_order(
    cart_id: str,
    delivery_address: str,
    *,
    ctx: Context,
) -> str:
    """Preview the cart and obtain a confirmation ID."""
    if not delivery_address.strip():
        return _json({
            "success": False,
            "error": "Delivery address is required.",
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/orders/preview",
            headers=headers,
            body={
                "cart_id": cart_id,
                "delivery_address": delivery_address.strip(),
            },
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 6
@mcp.tool()
def place_order(
    confirmation_id: str,
    *,
    ctx: Context,
) -> str:
    """Place an order after the user explicitly agrees to the preview."""
    if not confirmation_id.strip():
        return _json({
            "success": False,
            "error": "A valid preview confirmation ID is required.",
        })

    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/orders/place",
            headers=headers,
            body={
                "confirmation_id": confirmation_id.strip(),
            },
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 7
@mcp.tool()
def track_order(order_id: str, *, ctx: Context) -> str:
    """Get the status and details of an authenticated customer's order."""
    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "GET",
            f"/api/orders/{order_id}",
            headers=headers,
        )

    except Exception as exc:
        return _tool_error(exc)


# Required tool 8
@mcp.tool()
def cancel_order(order_id: str, *, ctx: Context) -> str:
    """Cancel an eligible order belonging to the authenticated customer."""
    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            f"/api/orders/{order_id}/cancel",
            headers=headers,
        )

    except Exception as exc:
        return _tool_error(exc)


# Additional utility tool
@mcp.tool()
def create_cart(ctx: Context) -> str:
    """Create a new cart for the authenticated customer."""
    try:
        headers = _headers_for_customer(ctx)

        return _request(
            "POST",
            "/api/carts",
            headers=headers,
        )

    except Exception as exc:
        return _tool_error(exc)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
