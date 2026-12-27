
from uuid import uuid4
from datetime import datetime, timedelta, timezone
import secrets
import re
import os

from jose import jwt, JWTError
from pwdlib import PasswordHash

from fastapi import (
    FastAPI,
    Depends,
    Query,
    HTTPException,
    Header
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db, Base, engine
from app.models import (
    Restaurant,
    Dish,
    Cart,
    CartItem,
    Customer,
    Order,
    OrderItem
)

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.ai_assistant import (
    understand_request,
    generate_response,
    search_restaurants_with_mcp
)


# -----------------------------------------------------------------------------
# SECURITY
# -----------------------------------------------------------------------------

SECRET_KEY = os.getenv(
    "TWIGGY_SECRET_KEY",
    "twiggy-genie-local-demo-key-change-before-deployment"
)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

password_hash = PasswordHash.recommended()
security = HTTPBearer(auto_error=False)


def create_access_token(customer_id: str):
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    return jwt.encode(
        {
            "sub": customer_id,
            "exp": expires
        },
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def get_current_customer(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required"
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        customer_id = payload.get("sub")

        if not customer_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Token expired or invalid"
        )

    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id)
        .first()
    )

    if not customer:
        raise HTTPException(
            status_code=401,
            detail="Customer not found"
        )

    return customer


# -----------------------------------------------------------------------------
# APP
# -----------------------------------------------------------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering backend for Twiggy Genie",
    version="1.2"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# -----------------------------------------------------------------------------
# REQUEST MODELS
# -----------------------------------------------------------------------------

class CustomerRegister(BaseModel):
    name: str
    email: str
    password: str
    city: str
    diet: str = "veg"
    allergens: str = ""
    budget: int = 500


class CustomerLogin(BaseModel):
    email: str
    password: str


class OTPRequest(BaseModel):
    identifier: str


class OTPVerify(BaseModel):
    identifier: str
    otp: str
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    diet: str = "veg"


class AddCartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, gt=0, le=50)


class UpdateCartItem(BaseModel):
    quantity: int = Field(gt=0, le=50)


class OrderPreviewRequest(BaseModel):
    cart_id: str
    delivery_address: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class EvalTokenProfile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(default=500, ge=1)


class AssistantChatRequest(BaseModel):
    message: str


# -----------------------------------------------------------------------------
# TEMPORARY STORAGE
# -----------------------------------------------------------------------------

otp_storage = {}
order_confirmations = {}
# Short-lived, customer-scoped assistant context. This lets follow-up messages
# such as "add it to my cart" refer to the last dish search in this process.
assistant_preferences = {}
assistant_context = {}


# -----------------------------------------------------------------------------
# SHARED VALIDATION HELPERS
# -----------------------------------------------------------------------------

def normalize_word(value: str) -> str:
    value = (
        (value or "")
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )

    aliases = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "tree_nuts": "tree_nut",
        "nuts": "tree_nut",
        "milk": "dairy",
        "eggs": "egg",
        "wheat": "gluten",
        "gluten": "gluten"
    }

    return aliases.get(value, value)


def parse_allergens(value) -> set[str]:
    if not value:
        return set()

    if isinstance(value, (list, tuple, set)):
        raw_values = value
    else:
        raw_values = re.split(r"[;,|]", str(value))

    return {
        normalize_word(str(item))
        for item in raw_values
        if str(item).strip()
    }


def validate_diet_value(diet: str) -> str:
    normalized = (diet or "veg").strip().lower()

    allowed = {
        "veg",
        "jain",
        "eggetarian",
        "nonveg"
    }

    if normalized not in allowed:
        raise HTTPException(
            status_code=400,
            detail=(
                "Diet must be one of: "
                + ", ".join(sorted(allowed))
            )
        )

    return normalized


def validate_dish_for_customer(
    dish: Dish,
    customer: Customer,
    db: Session
):
    diet = validate_diet_value(customer.diet)

    veg_type = (
        dish.veg_type or ""
    ).strip().lower()

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(
            status_code=403,
            detail="This dish does not match your vegetarian profile"
        )

    if diet == "jain" and (
        veg_type != "veg" or not dish.jain_friendly
    ):
        raise HTTPException(
            status_code=403,
            detail="This dish is not verified as Jain-friendly"
        )

    if diet == "eggetarian" and veg_type not in {
        "veg",
        "egg"
    }:
        raise HTTPException(
            status_code=403,
            detail="This dish does not match your eggetarian profile"
        )

    customer_allergens = parse_allergens(
        customer.allergens
    )

    if customer_allergens:

        # Fail closed if allergen information is missing.
        if not (dish.allergens or "").strip():
            raise HTTPException(
                status_code=403,
                detail=(
                    "Dish allergen information is unavailable; "
                    "it cannot be verified as safe for your profile"
                )
            )

        dish_allergens = parse_allergens(
            dish.allergens
        )

        conflicts = customer_allergens.intersection(
            dish_allergens
        )

        if conflicts:
            raise HTTPException(
                status_code=403,
                detail=(
                    "This dish contains an allergen "
                    "in your customer profile"
                )
            )

    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == dish.restaurant_id)
        .first()
    )

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant for this dish was not found"
        )

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail=(
                "This restaurant is currently closed "
                "and cannot accept orders"
            )
        )

    if (
        (restaurant.city or "").strip().lower()
        != (customer.city or "").strip().lower()
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "This restaurant is outside "
                "your registered city"
            )
        )

    return restaurant


def get_cart_or_404(cart_id: str, db: Session):
    cart = (
        db.query(Cart)
        .filter(Cart.id == cart_id)
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    return cart


def calculate_cart(cart_id: str, db: Session):
    items = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart_id)
        .all()
    )

    result = []
    total_price = 0
    total_items = 0

    for item in items:

        dish = (
            db.query(Dish)
            .filter(Dish.id == item.dish_id)
            .first()
        )

        if not dish:
            continue

        item_total = dish.price * item.quantity

        result.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "item_total": item_total
        })

        total_price += item_total
        total_items += item.quantity

    return {
        "items": result,
        "total_items": total_items,
        "total_price": total_price
    }


def validate_entire_cart(
    cart_id: str,
    customer: Customer,
    db: Session
):
    items = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart_id)
        .all()
    )

    if not items:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
        )

    for item in items:

        dish = (
            db.query(Dish)
            .filter(Dish.id == item.dish_id)
            .first()
        )

        if not dish:
            raise HTTPException(
                status_code=400,
                detail="A dish in your cart is no longer available"
            )

        validate_dish_for_customer(
            dish,
            customer,
            db
        )


# -----------------------------------------------------------------------------
# HOME / HEALTH
# -----------------------------------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie API"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


# -----------------------------------------------------------------------------
# EVALUATION TOKEN
# -----------------------------------------------------------------------------

@app.post("/api/eval/token")
def create_eval_token(
    profile: EvalTokenProfile,
    db: Session = Depends(get_db)
):
    diet = validate_diet_value(profile.diet)

    customer = Customer(
        id=str(uuid4()),
        name="Twiggy Evaluation User",
        city=profile.city.strip(),
        diet=diet,
        allergens=";".join(profile.allergens),
        budget=profile.budget,
        email=None,
        phone=None,
        password=None
    )

    db.add(customer)
    db.commit()
    db.refresh(customer)

    return {
        "token": create_access_token(customer.id)
    }


# -----------------------------------------------------------------------------
# RESTAURANT / MENU APIs
# -----------------------------------------------------------------------------

@app.get("/api/restaurants")
def search_restaurants(
    city: str = Query(None),
    cuisine: str = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(
            Restaurant.city.ilike(f"%{city.strip()}%")
        )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine.strip()}%")
        )

    restaurants = query.all()

    return {
        "total": len(restaurants),
        "restaurants": [
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "is_open": r.is_open
            }
            for r in restaurants
        ]
    }


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db)
):
    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == restaurant_id)
        .first()
    )

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == restaurant_id)
        .all()
    )

    return {
        "restaurant": restaurant.name,
        "restaurant_id": restaurant.id,
        "city": restaurant.city,
        "is_open": restaurant.is_open,
        "total_dishes": len(dishes),
        "menu": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating
            }
            for d in dishes
        ]
    }


# -----------------------------------------------------------------------------
# CUSTOMER / OTP APIs
# -----------------------------------------------------------------------------

@app.post("/api/customers/request-otp")
def request_otp(
    data: OTPRequest,
    db: Session = Depends(get_db)
):
    identifier = data.identifier.strip()

    if "@" in identifier:
        identifier = identifier.lower()
    else:
        identifier = "".join(
            ch for ch in identifier
            if ch.isdigit()
        )

        if len(identifier) < 10 or len(identifier) > 15:
            raise HTTPException(
                status_code=400,
                detail="Enter a valid mobile number"
            )

    otp = str(
        secrets.randbelow(900000) + 100000
    )

    otp_storage[identifier] = {
        "otp": otp,
        "expires_at": (
            datetime.now(timezone.utc)
            + timedelta(minutes=5)
        )
    }

    print(
        f"\nTwiggy Genie Demo OTP for {identifier}: {otp}\n"
    )

    return {
        "message": "Demo OTP generated successfully",
        "identifier": identifier,
        "demo_otp": otp,
        "demo_mode": True
    }


@app.post("/api/customers/verify-otp")
def verify_otp(
    data: OTPVerify,
    db: Session = Depends(get_db)
):
    identifier = data.identifier.strip()

    if "@" in identifier:
        identifier = identifier.lower()

        customer = (
            db.query(Customer)
            .filter(Customer.email == identifier)
            .first()
        )

    else:
        identifier = "".join(
            ch for ch in identifier
            if ch.isdigit()
        )

        customer = (
            db.query(Customer)
            .filter(Customer.phone == identifier)
            .first()
        )

    stored = otp_storage.get(identifier)

    if not stored:
        raise HTTPException(
            status_code=400,
            detail="Invalid OTP or OTP not requested"
        )

    if datetime.now(timezone.utc) >= stored["expires_at"]:
        otp_storage.pop(identifier, None)

        raise HTTPException(
            status_code=400,
            detail="OTP expired. Please request a new OTP."
        )

    if stored["otp"] != data.otp:
        raise HTTPException(
            status_code=400,
            detail="Invalid OTP"
        )

    selected_diet = validate_diet_value(data.diet)

    if not customer:
        customer = Customer(
            id=str(uuid4()),
            name=data.name,
            email=identifier if "@" in identifier else None,
            phone=identifier if "@" not in identifier else None,
            city=data.city,
            diet=selected_diet,
            allergens="",
            budget=500
        )
        db.add(customer)
    else:
        # OTP users can set or update their dietary preference at sign-in.
        customer.diet = selected_diet

    db.commit()
    db.refresh(customer)

    otp_storage.pop(identifier, None)

    return {
        "message": "OTP verified successfully",
        "access_token": create_access_token(customer.id),
        "token_type": "bearer",
        "customer_id": customer.id,
        "name": customer.name,
        "diet": customer.diet
    }


@app.post("/api/customers/register")
def register_customer(
    data: CustomerRegister,
    db: Session = Depends(get_db)
):
    if not data.name.strip() or not data.city.strip():
        raise HTTPException(
            status_code=400,
            detail="Name and city are required"
        )

    diet = validate_diet_value(data.diet)

    if data.budget < 1:
        raise HTTPException(
            status_code=400,
            detail="Budget must be positive"
        )

    existing = (
        db.query(Customer)
        .filter(Customer.email == data.email.lower())
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    customer = Customer(
        id=str(uuid4()),
        name=data.name.strip(),
        email=data.email.lower(),
        password=password_hash.hash(data.password),
        city=data.city.strip(),
        diet=diet,
        allergens=data.allergens,
        budget=data.budget
    )

    db.add(customer)
    db.commit()
    db.refresh(customer)

    return {
        "message": "Customer registered successfully",
        "customer_id": customer.id
    }


@app.post("/api/customers/login")
def login_customer(
    data: CustomerLogin,
    db: Session = Depends(get_db)
):
    customer = (
        db.query(Customer)
        .filter(Customer.email == data.email.lower())
        .first()
    )

    if (
        not customer
        or not customer.password
        or not password_hash.verify(
            data.password,
            customer.password
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    return {
        "message": "Login successful",
        "access_token": create_access_token(customer.id),
        "token_type": "bearer",
        "customer_id": customer.id
    }


@app.get("/api/customers/me")
def get_my_profile(
    customer: Customer = Depends(get_current_customer)
):
    return {
        "id": customer.id,
        "name": customer.name,
        "city": customer.city,
        "diet": customer.diet,
        "allergens": customer.allergens,
        "budget": customer.budget
    }


# -----------------------------------------------------------------------------
# CART APIs
# -----------------------------------------------------------------------------

@app.post("/api/carts")
def create_cart(
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = Cart(
        id=str(uuid4()),
        customer_id=customer.id
    )

    db.add(cart)
    db.commit()
    db.refresh(cart)

    return {
        "message": "Cart created successfully",
        "cart_id": cart.id
    }


@app.post("/api/carts/{cart_id}/items")
def add_to_cart(
    cart_id: str,
    data: AddCartItem,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = (
        db.query(Cart)
        .filter(
            Cart.id == cart_id,
            Cart.customer_id == customer.id
        )
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    dish = (
        db.query(Dish)
        .filter(Dish.id == data.dish_id)
        .first()
    )

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    restaurant = validate_dish_for_customer(
        dish,
        customer,
        db
    )

    existing = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart_id,
            CartItem.dish_id == data.dish_id
        )
        .first()
    )

    if existing:
        if existing.quantity + data.quantity > 50:
            raise HTTPException(
                status_code=400,
                detail="Maximum quantity per dish is 50"
            )

        existing.quantity += data.quantity

    else:
        db.add(
            CartItem(
                cart_id=cart_id,
                dish_id=data.dish_id,
                quantity=data.quantity
            )
        )

    db.commit()

    return {
        "message": "Item added to cart successfully",
        "dish": dish.name,
        "restaurant": restaurant.name,
        "quantity_added": data.quantity
    }


@app.get("/api/carts/{cart_id}")
def view_cart(
    cart_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = (
        db.query(Cart)
        .filter(
            Cart.id == cart_id,
            Cart.customer_id == customer.id
        )
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    return calculate_cart(cart_id, db)


@app.patch("/api/carts/{cart_id}/items/{dish_id}")
def update_cart_item(
    cart_id: str,
    dish_id: str,
    data: UpdateCartItem,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = (
        db.query(Cart)
        .filter(
            Cart.id == cart_id,
            Cart.customer_id == customer.id
        )
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart_id,
            CartItem.dish_id == dish_id
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found"
        )

    dish = (
        db.query(Dish)
        .filter(Dish.id == dish_id)
        .first()
    )

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    validate_dish_for_customer(
        dish,
        customer,
        db
    )

    item.quantity = data.quantity

    db.commit()

    return {
        "message": "Cart quantity updated successfully"
    }


@app.delete("/api/carts/{cart_id}/items/{dish_id}")
def remove_cart_item(
    cart_id: str,
    dish_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = (
        db.query(Cart)
        .filter(
            Cart.id == cart_id,
            Cart.customer_id == customer.id
        )
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart_id,
            CartItem.dish_id == dish_id
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found"
        )

    db.delete(item)
    db.commit()

    return {
        "message": "Item removed successfully"
    }


# -----------------------------------------------------------------------------
# ORDER PREVIEW
# -----------------------------------------------------------------------------

@app.post("/api/orders/preview")
def preview_order(
    data: OrderPreviewRequest,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    if not data.delivery_address.strip():
        raise HTTPException(
            status_code=400,
            detail="Delivery address is required"
        )

    cart = get_cart_or_404(
        data.cart_id,
        db
    )

    if cart.customer_id != customer.id:
        raise HTTPException(
            status_code=403,
            detail="This cart does not belong to you"
        )

    validate_entire_cart(
        data.cart_id,
        customer,
        db
    )

    cart_data = calculate_cart(
        data.cart_id,
        db
    )

    confirmation_id = str(uuid4())

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=5)
    )

    order_confirmations[confirmation_id] = {
        "customer_id": customer.id,
        "cart_id": data.cart_id,
        "delivery_address": data.delivery_address,
        "total_price": cart_data["total_price"],
        "expires_at": expires_at
    }

    high_value = cart_data["total_price"] > 2000

    return {
        "message": (
            "Order preview created. "
            "Explicit customer confirmation is required before placing."
        ),
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "delivery_address": data.delivery_address,
        "items": cart_data["items"],
        "total_items": cart_data["total_items"],
        "total_price": cart_data["total_price"],
        "requires_confirmation": True,
        "high_value_confirmation_required": high_value,
        "customer_budget": customer.budget
    }


# -----------------------------------------------------------------------------
# PLACE ORDER
# -----------------------------------------------------------------------------

@app.post("/api/orders/place")
def place_order(
    data: PlaceOrderRequest,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    confirmation = order_confirmations.get(
        data.confirmation_id
    )

    if not confirmation:
        raise HTTPException(
            status_code=400,
            detail="Invalid or already used confirmation ID"
        )

    if confirmation["customer_id"] != customer.id:
        raise HTTPException(
            status_code=403,
            detail="This confirmation does not belong to you"
        )

    if datetime.now(timezone.utc) >= confirmation["expires_at"]:
        order_confirmations.pop(
            data.confirmation_id,
            None
        )

        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Please preview your order again."
        )

    cart = (
        db.query(Cart)
        .filter(
            Cart.id == confirmation["cart_id"],
            Cart.customer_id == customer.id
        )
        .first()
    )

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    validate_entire_cart(
        cart.id,
        customer,
        db
    )

    cart_data = calculate_cart(
        cart.id,
        db
    )

    if cart_data["total_price"] != confirmation["total_price"]:
        order_confirmations.pop(
            data.confirmation_id,
            None
        )

        raise HTTPException(
            status_code=409,
            detail="Cart changed after preview. Please preview the order again."
        )

    # Additional explicit confirmation for orders above ₹2,000.
    if (
        cart_data["total_price"] > 2000
        and not data.high_value_confirmed
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "This order exceeds ₹2,000. "
                "Please explicitly confirm the high-value order."
            )
        )

    order = Order(
        id=str(uuid4()),
        customer_id=customer.id,
        cart_id=cart.id,
        status="PLACED",
        total_price=cart_data["total_price"],
        delivery_address=confirmation["delivery_address"],
        created_at=datetime.now(timezone.utc).isoformat()
    )

    db.add(order)
    db.flush()

    for item in cart_data["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                quantity=item["quantity"],
                price=item["unit_price"]
            )
        )

    db.query(CartItem).filter(
        CartItem.cart_id == cart.id
    ).delete()

    db.commit()
    db.refresh(order)

    order_confirmations.pop(
        data.confirmation_id,
        None
    )

    return {
        "message": "Order placed successfully",
        "order_id": order.id,
        "status": order.status,
        "total_price": order.total_price,
        "delivery_address": order.delivery_address
    }


# -----------------------------------------------------------------------------
# TRACK / SIMULATE / CANCEL
# -----------------------------------------------------------------------------

@app.get("/api/orders/{order_id}")
def track_order(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.customer_id == customer.id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    items = (
        db.query(OrderItem)
        .filter(OrderItem.order_id == order.id)
        .all()
    )

    return {
        "order_id": order.id,
        "status": order.status,
        "total_price": order.total_price,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "price": item.price
            }
            for item in items
        ]
    }


@app.post("/api/orders/{order_id}/simulate-status")
def simulate_order_status(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.customer_id == customer.id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    flow = [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED"
    ]

    if order.status == "CANCELLED":
        raise HTTPException(
            status_code=400,
            detail="Cancelled orders cannot be advanced"
        )

    if order.status == "DELIVERED":
        return {
            "message": "Order has already been delivered",
            "order_id": order.id,
            "status": order.status
        }

    if order.status not in flow:
        raise HTTPException(
            status_code=400,
            detail="Unknown order status"
        )

    previous = order.status

    order.status = flow[
        flow.index(order.status) + 1
    ]

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated successfully",
        "order_id": order.id,
        "previous_status": previous,
        "current_status": order.status
    }


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.customer_id == customer.id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order.status not in ["PLACED", "ACCEPTED"]:
        raise HTTPException(
            status_code=400,
            detail="This order can no longer be cancelled"
        )

    order.status = "CANCELLED"

    db.commit()

    return {
        "message": "Order cancelled successfully",
        "order_id": order.id,
        "status": order.status
    }


# -----------------------------------------------------------------------------
# ASSISTANT CHAT API
# -----------------------------------------------------------------------------

@app.post("/api/assistant/chat")
async def assistant_chat(
    data: AssistantChatRequest,
    authorization: str = Header(None),
    db: Session = Depends(get_db)
):
    message = data.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Please enter a message.")
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Please log in before using the food assistant."
        )

    try:
        scheme, token = authorization.split(" ", 1)
        if scheme.lower() != "bearer":
            raise ValueError("Invalid authorization scheme")
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        customer_id = payload.get("sub")
        if not customer_id:
            raise ValueError("Missing customer ID")
        customer = db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            raise ValueError("Customer not found")
    except (ValueError, JWTError):
        raise HTTPException(status_code=401, detail="Token expired or invalid")

    text = message.lower()
    intent = understand_request(message)

    # Remember explicit allergy constraints from the current conversation.
    if any(term in text for term in ("no peanut", "no peanuts", "without peanut",
                                      "without peanuts", "peanut allergy",
                                      "allergic to peanut", "allergic to peanuts")):
        assistant_preferences.setdefault(customer.id, set()).add("peanut")
    if any(term in text for term in ("no dairy", "without dairy", "dairy-free")):
        assistant_preferences.setdefault(customer.id, set()).add("dairy")
    if any(term in text for term in ("no egg", "no eggs", "without egg", "egg-free")):
        assistant_preferences.setdefault(customer.id, set()).add("egg")

    if intent.get("action") == "search_food":
        # Restaurant and menu discovery must not be blocked by allergen
        # validation. Unknown allergen data is shown to the user; the existing
        # cart and checkout validation still fails closed before ordering.
        if not intent.get("city"):
            intent["city"] = customer.city

        result = await search_restaurants_with_mcp(
            intent,
            authorization=authorization
        )
        restaurants = result.get("restaurants", [])

        # Remember the latest dish search for this authenticated customer.
        # Keep the explicit dish name when present; otherwise remember the
        # distinct dish names returned so a later "add it" can be resolved
        # safely (or clarified if the search returned several choices).
        remembered_names = []
        for restaurant_item in restaurants:
            for dish_item in restaurant_item.get("dishes", []):
                dish_name = str(dish_item.get("name", "")).strip()
                if dish_name and dish_name.lower() not in [n.lower() for n in remembered_names]:
                    remembered_names.append(dish_name)
        assistant_context[customer.id] = {
            "last_dish_name": intent.get("dish_name") or (remembered_names[0] if len(remembered_names) == 1 else ""),
            "last_dish_names": remembered_names[:10],
        }

        if restaurants:
            reply = result.get(
                "message",
                "Here are the restaurants with matching dishes. "
                "Please review allergen information before adding a dish."
            )
        else:
            reply = result.get(
                "message",
                "I couldn't find matching restaurants or dishes."
            )

        return {
            "success": result.get("success", False),
            "reply": reply,
            "introduction": generate_response(intent),
            "intent": intent,
            "restaurants": restaurants,
            "total_restaurants": len(restaurants)
        }

    if intent.get("action") == "manage_cart":
        # Resolve the requested dish by name; never guess when the match is ambiguous.
        cleaned = re.sub(
            r"\b(add|put|place|move|include|please|to|into|my|the|cart|"
            r"one|two|three|four|five|a|an)\b",
            " ", text
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip()

        # Resolve pronouns and short follow-ups from the customer's previous
        # search, e.g. "add it", "add that to my cart", or "put this in cart".
        refers_to_previous = bool(re.search(
            r"\b(it|that|this|same|one|those|them)\b", text
        )) or cleaned in {"", "it", "that", "this", "same", "one", "those", "them"}
        previous_context = assistant_context.get(customer.id, {})
        if refers_to_previous:
            remembered_dish = previous_context.get("last_dish_name", "")
            if remembered_dish:
                cleaned = remembered_dish.lower()
            else:
                remembered_names = previous_context.get("last_dish_names", [])
                if len(remembered_names) == 1:
                    cleaned = remembered_names[0].lower()
                elif len(remembered_names) > 1:
                    return {
                        "success": True,
                        "reply": "I found a few dishes earlier. Which one do you mean: " + ", ".join(remembered_names[:5]) + "?",
                        "intent": intent,
                        "restaurants": [],
                        "total_restaurants": 0
                    }

        # Only treat a number as quantity when it is explicitly attached to
        # an add/put command or labelled as quantity. Numbers in price limits
        # (for example, "below 500") must never become the cart quantity.
        quantity_match = re.search(r"\b(?:quantity|qty)\s*(\d+)\b", text)
        if quantity_match is None:
            quantity_match = re.search(
                r"\b(?:add|put|place|include)\s+(\d+)\s+(?:[a-z]+\s+){0,3}(?:[a-z]+)\b",
                text
            )
        quantity = int(quantity_match.group(1)) if quantity_match else 1
        if quantity < 1 or quantity > 50:
            raise HTTPException(status_code=400, detail="Quantity must be between 1 and 50.")

        if not cleaned:
            return {
                "success": False,
                "reply": "Which dish would you like me to add?",
                "intent": intent,
                "restaurants": [],
                "total_restaurants": 0
            }

        candidates = db.query(Dish).filter(
            Dish.name.ilike(f"%{cleaned}%")
        ).all()
        # If the whole phrase does not match, match meaningful words.
        if not candidates:
            words = [w for w in cleaned.split() if len(w) > 2]
            if words:
                query = db.query(Dish)
                for word in words:
                    query = query.filter(Dish.name.ilike(f"%{word}%"))
                candidates = query.limit(20).all()

        safe_candidates = []
        blocked = []
        spoken_allergens = assistant_preferences.get(customer.id, set())
        for dish in candidates:
            try:
                validate_dish_for_customer(dish, customer, db)
                if spoken_allergens:
                    raw_allergens = (dish.allergens or "").strip()
                    dish_allergens = parse_allergens(raw_allergens)
                    if not raw_allergens or spoken_allergens.intersection(dish_allergens):
                        blocked.append(dish)
                        continue
                safe_candidates.append(dish)
            except HTTPException:
                blocked.append(dish)

        # Prefer exact/closest name matches.
        exact = [d for d in safe_candidates if d.name.lower() == cleaned.lower()]
        if exact:
            safe_candidates = exact

        if not safe_candidates:
            if blocked:
                return {
                    "success": False,
                    "reply": (
                        f"I found {cleaned.title()}, but I can't verify that it is safe "
                        "for your stated food restrictions or customer profile. "
                        "I have not added it to your cart."
                    ),
                    "intent": intent,
                    "restaurants": [],
                    "total_restaurants": 0
                }
            return {
                "success": False,
                "reply": f"I couldn't find a matching dish for '{cleaned}'. Please say the dish name as shown in the menu.",
                "intent": intent,
                "restaurants": [],
                "total_restaurants": 0
            }

        if len(safe_candidates) > 1:
            options = [
                {
                    "id": d.id,
                    "name": d.name,
                    "price": d.price,
                    "restaurant": db.query(Restaurant).filter(
                        Restaurant.id == d.restaurant_id
                    ).first().name
                }
                for d in safe_candidates[:5]
            ]
            return {
                "success": True,
                "reply": "I found more than one matching dish. Which one would you like?",
                "intent": intent,
                "matching_dishes": options,
                "restaurants": [],
                "total_restaurants": 0
            }

        dish = safe_candidates[0]
        restaurant = db.query(Restaurant).filter(
            Restaurant.id == dish.restaurant_id
        ).first()
        cart = (
            db.query(Cart)
            .filter(Cart.customer_id == customer.id)
            .order_by(Cart.id.desc())
            .first()
        )
        if not cart:
            raise HTTPException(
                status_code=400,
                detail="Your cart is not ready. Please refresh the page and try again."
            )

        # Execute the cart mutation through the authenticated remote MCP server.
        try:
            async with streamablehttp_client(
                "http://127.0.0.1:8001/mcp",
                headers={"Authorization": authorization}
            ) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tool_result = await session.call_tool(
                        "add_to_cart",
                        arguments={
                            "cart_id": cart.id,
                            "dish_id": dish.id,
                            "quantity": quantity
                        }
                    )
                    if tool_result.isError:
                        details = "MCP could not add this dish to your cart."
                        for item in tool_result.content:
                            if hasattr(item, "text") and item.text:
                                details = item.text
                                break
                        raise HTTPException(status_code=400, detail=details)
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=f"Could not reach the ordering service: {error}"
            )

        cart_data = calculate_cart(cart.id, db)
        return {
            "success": True,
            "reply": (
                f"Done! {quantity} × {dish.name} from {restaurant.name} "
                f"has been added to your cart. Your cart total is ₹{cart_data['total_price']}."
            ),
            "intent": intent,
            "cart_id": cart.id,
            "cart": cart_data,
            "restaurants": [],
            "total_restaurants": 0
        }

    return {
        "success": False,
        "reply": (
            "I can search for food and add a clearly identified dish to your cart. "
            "For other actions, please use the cart and order controls."
        ),
        "intent": intent,
        "restaurants": [],
        "total_restaurants": 0
    }
