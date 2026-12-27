from uuid import uuid4
from datetime import datetime, timedelta, timezone
import secrets

from jose import jwt, JWTError
from pwdlib import PasswordHash

from app.ai_assistant import (
    understand_request,
    generate_response,
    search_restaurants_with_mcp
)

from fastapi import (
    FastAPI,
    Depends,
    Query,
    HTTPException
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


# -------------------------------
# SECURITY SETTINGS
# -------------------------------

SECRET_KEY = "twiggy-genie-secret-key-change-this-later"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

password_hash = PasswordHash.recommended()
security = HTTPBearer()


def create_access_token(customer_id: str):
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": customer_id,
        "exp": expire
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_customer(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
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

    customer = db.query(Customer).filter(
        Customer.id == customer_id
    ).first()

    if not customer:
        raise HTTPException(
            status_code=401,
            detail="Customer not found"
        )

    return customer


# -------------------------------
# DATABASE AND APP
# -------------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering backend for Twiggy Genie",
    version="1.0"
)


# -------------------------------
# CORS CONFIGURATION
# -------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------------
# PYDANTIC REQUEST MODELS
# -------------------------------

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


class AddCartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, gt=0)


class UpdateCartItem(BaseModel):
    quantity: int = Field(gt=0)


class OrderPreviewRequest(BaseModel):
    cart_id: str
    delivery_address: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


# -------------------------------
# TEMPORARY STORAGE
# -------------------------------

otp_storage = {}
order_confirmations = {}


# -------------------------------
# HOME AND HEALTH
# -------------------------------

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


# -------------------------------
# RESTAURANT APIs
# -------------------------------

@app.get("/api/restaurants")
def search_restaurants(
    city: str = Query(None),
    cuisine: str = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(
            Restaurant.city.ilike(f"%{city}%")
        )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine}%")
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
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).all()

    return {
        "restaurant": restaurant.name,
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


# -------------------------------
# CUSTOMER APIs
# -------------------------------

# -------------------------------
# OTP LOGIN APIs
# -------------------------------

@app.post("/api/customers/request-otp")
def request_otp(
    data: OTPRequest,
    db: Session = Depends(get_db)
):
    identifier = data.identifier.strip()

    if "@" in identifier:
        identifier = identifier.lower()

        customer = db.query(Customer).filter(
            Customer.email == identifier
        ).first()

    else:
        identifier = "".join(
            char for char in identifier if char.isdigit()
        )

        if len(identifier) < 10 or len(identifier) > 15:
            raise HTTPException(
                status_code=400,
                detail="Enter a valid mobile number"
            )

        customer = db.query(Customer).filter(
            Customer.phone == identifier
        ).first()

    otp = str(secrets.randbelow(900000) + 100000)

    otp_storage[identifier] = {
        "otp": otp,
        "expires_at": datetime.now(timezone.utc)
        + timedelta(minutes=5)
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

        customer = db.query(Customer).filter(
            Customer.email == identifier
        ).first()

    else:
        identifier = "".join(
            char for char in identifier if char.isdigit()
        )

        customer = db.query(Customer).filter(
            Customer.phone == identifier
        ).first()

    stored_otp = otp_storage.get(identifier)

    if not stored_otp:
        raise HTTPException(
            status_code=400,
            detail="Invalid OTP or OTP not requested"
        )

    if datetime.now(timezone.utc) >= stored_otp["expires_at"]:
        otp_storage.pop(identifier, None)

        raise HTTPException(
            status_code=400,
            detail="OTP expired. Please request a new OTP."
        )

    if stored_otp["otp"] != data.otp:
        raise HTTPException(
            status_code=400,
            detail="Invalid OTP"
        )

    if not customer:
        customer = Customer(
            id=str(uuid4()),
            name=data.name,
            email=identifier if "@" in identifier else None,
            phone=identifier if "@" not in identifier else None,
            city=data.city,
            diet="veg",
            allergens="",
            budget=500
        )

        db.add(customer)
        db.commit()
        db.refresh(customer)

    otp_storage.pop(identifier, None)

    token = create_access_token(customer.id)

    return {
        "message": "OTP verified successfully",
        "access_token": token,
        "token_type": "bearer",
        "customer_id": customer.id,
        "name": customer.name
    }


@app.post("/api/customers/register")
def register_customer(
    data: CustomerRegister,
    db: Session = Depends(get_db)
):
    existing = db.query(Customer).filter(
        Customer.email == data.email
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    customer = Customer(
        id=str(uuid4()),
        name=data.name,
        email=data.email,
        password=password_hash.hash(data.password),
        city=data.city,
        diet=data.diet,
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
    customer = db.query(Customer).filter(
        Customer.email == data.email
    ).first()

    if not customer or not password_hash.verify(
        data.password,
        customer.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token(customer.id)

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "customer_id": customer.id
    }


# -------------------------------
# CART APIs
# -------------------------------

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


def get_cart_or_404(cart_id: str, db: Session):
    cart = db.query(Cart).filter(
        Cart.id == cart_id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    return cart


def calculate_cart(cart_id: str, db: Session):
    items = db.query(CartItem).filter(
        CartItem.cart_id == cart_id
    ).all()

    result = []
    total_price = 0
    total_items = 0

    for item in items:
        dish = db.query(Dish).filter(
            Dish.id == item.dish_id
        ).first()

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


@app.post("/api/carts/{cart_id}/items")
def add_to_cart(
    cart_id: str,
    data: AddCartItem,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = db.query(Cart).filter(
        Cart.id == cart_id,
        Cart.customer_id == customer.id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    dish = db.query(Dish).filter(
        Dish.id == data.dish_id
    ).first()

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    cart_item = db.query(CartItem).filter(
        CartItem.cart_id == cart_id,
        CartItem.dish_id == data.dish_id
    ).first()

    if cart_item:
        cart_item.quantity += data.quantity

    else:
        cart_item = CartItem(
            cart_id=cart_id,
            dish_id=data.dish_id,
            quantity=data.quantity
        )

        db.add(cart_item)

    db.commit()

    return {
        "message": "Item added to cart successfully"
    }


@app.get("/api/carts/{cart_id}")
def view_cart(
    cart_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = db.query(Cart).filter(
        Cart.id == cart_id,
        Cart.customer_id == customer.id
    ).first()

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
    cart = db.query(Cart).filter(
        Cart.id == cart_id,
        Cart.customer_id == customer.id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    item = db.query(CartItem).filter(
        CartItem.cart_id == cart_id,
        CartItem.dish_id == dish_id
    ).first()

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found"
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
    cart = db.query(Cart).filter(
        Cart.id == cart_id,
        Cart.customer_id == customer.id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    item = db.query(CartItem).filter(
        CartItem.cart_id == cart_id,
        CartItem.dish_id == dish_id
    ).first()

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


# -------------------------------
# ORDER PREVIEW API
# -------------------------------

@app.post("/api/orders/preview")
def preview_order(
    data: OrderPreviewRequest,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    cart = get_cart_or_404(data.cart_id, db)

    if cart.customer_id != customer.id:
        raise HTTPException(
            status_code=403,
            detail="This cart does not belong to you"
        )

    cart_data = calculate_cart(data.cart_id, db)

    if not cart_data["items"]:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
        )

    confirmation_id = str(uuid4())

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    order_confirmations[confirmation_id] = {
        "customer_id": customer.id,
        "cart_id": data.cart_id,
        "delivery_address": data.delivery_address,
        "total_price": cart_data["total_price"],
        "expires_at": expires_at
    }

    return {
        "message": "Order preview created. Please confirm before placing.",
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "delivery_address": data.delivery_address,
        "items": cart_data["items"],
        "total_items": cart_data["total_items"],
        "total_price": cart_data["total_price"],
        "requires_confirmation": True
    }


# -------------------------------
# PLACE ORDER API
# -------------------------------

@app.post("/api/orders/place")
def place_order(
    data: PlaceOrderRequest,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    confirmation = order_confirmations.get(data.confirmation_id)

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
        order_confirmations.pop(data.confirmation_id, None)

        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Please preview your order again."
        )

    cart = db.query(Cart).filter(
        Cart.id == confirmation["cart_id"],
        Cart.customer_id == customer.id
    ).first()

    if not cart:
        raise HTTPException(
            status_code=404,
            detail="Cart not found"
        )

    cart_data = calculate_cart(cart.id, db)

    if not cart_data["items"]:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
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
        order_item = OrderItem(
            order_id=order.id,
            dish_id=item["dish_id"],
            quantity=item["quantity"],
            price=item["unit_price"]
        )

        db.add(order_item)

    db.query(CartItem).filter(
        CartItem.cart_id == cart.id
    ).delete()

    db.commit()
    db.refresh(order)

    order_confirmations.pop(data.confirmation_id, None)

    return {
        "message": "Order placed successfully",
        "order_id": order.id,
        "status": order.status,
        "total_price": order.total_price,
        "delivery_address": order.delivery_address
    }


# -------------------------------
# TRACK ORDER API
# -------------------------------

@app.get("/api/orders/{order_id}")
def track_order(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.customer_id == customer.id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    items = db.query(OrderItem).filter(
        OrderItem.order_id == order.id
    ).all()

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


# -------------------------------
# ORDER STATUS SIMULATION API
# -------------------------------

@app.post("/api/orders/{order_id}/simulate-status")
def simulate_order_status(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.customer_id == customer.id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    status_flow = [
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

    current_index = status_flow.index(order.status)
    next_status = status_flow[current_index + 1]

    order.status = next_status

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated successfully",
        "order_id": order.id,
        "previous_status": status_flow[current_index],
        "current_status": order.status
    }


# -------------------------------
# CANCEL ORDER API
# -------------------------------

@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    db: Session = Depends(get_db),
    customer: Customer = Depends(get_current_customer)
):
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.customer_id == customer.id
    ).first()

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
# -------------------------------
# AI ASSISTANT CHAT API
# -------------------------------

class AssistantChatRequest(BaseModel):
    message: str


@app.post("/api/assistant/chat")
async def assistant_chat(data: AssistantChatRequest):

    message = data.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Please enter a message."
        )

    intent = understand_request(message)

    if intent.get("action") != "search_food":
        return {
            "success": False,
            "reply": "I can currently help you discover restaurants and food. Try asking me what you'd like to eat!",
            "restaurants": [],
            "total_restaurants": 0
        }

    result = await search_restaurants_with_mcp(intent)

    return {
        "success": result.get("success", False),
        "reply": result.get("message", "I couldn't find matching food."),
        "introduction": generate_response(intent),
        "intent": intent,
        "restaurants": result.get("restaurants", []),
        "total_restaurants": result.get("total_restaurants", 0)
    }