
from sqlalchemy import (
    Column, String, Float, Integer, Boolean,
    ForeignKey, UniqueConstraint
)
from app.database import Base


# Restaurant table
class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    cuisine = Column(String)
    description = Column(String)
    lat = Column(Float)
    lng = Column(Float)
    rating = Column(Float)
    open_hours = Column(String)
    is_open = Column(Boolean, default=True)
    price_band = Column(Integer)


# Dish table
class Dish(Base):
    __tablename__ = "dishes"

    id = Column(String, primary_key=True, index=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id"))
    name = Column(String, nullable=False)
    veg_type = Column(String)
    jain_friendly = Column(Boolean, default=False)
    spice_level = Column(Integer)
    allergens = Column(String)
    price = Column(Integer)
    prep_minutes = Column(Integer)
    rating = Column(Float)


# Shopping cart table
class Cart(Base):
    __tablename__ = "carts"

    id = Column(String, primary_key=True, index=True)
    customer_id = Column(String, nullable=False, index=True)


# Cart items table
class CartItem(Base):
    __tablename__ = "cart_items"

    id = Column(Integer, primary_key=True, index=True)
    cart_id = Column(String, ForeignKey("carts.id"), nullable=False)
    dish_id = Column(String, ForeignKey("dishes.id"), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id", name="unique_cart_dish"),
    )
### Customer table
class Customer(Base):
    __tablename__ = "customers"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=True, index=True)
    phone = Column(String, unique=True, nullable=True, index=True)
    password = Column(String, nullable=True, default=None)
    city = Column(String, nullable=False)
    diet = Column(String, default="veg")
    allergens = Column(String, default="")
    budget = Column(Integer, default=500)
# Order table
class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, index=True)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    cart_id = Column(String, ForeignKey("carts.id"), nullable=False)
    status = Column(String, default="PLACED")
    total_price = Column(Integer, nullable=False)
    delivery_address = Column(String)
    created_at = Column(String)


# Order items table
class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    dish_id = Column(String, ForeignKey("dishes.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Integer, nullable=False)    