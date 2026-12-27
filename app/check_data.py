
from app.database import SessionLocal
from app.models import Restaurant, Dish

db = SessionLocal()

try:
    restaurant_count = db.query(Restaurant).count()
    dish_count = db.query(Dish).count()

    print("Total restaurants:", restaurant_count)
    print("Total dishes:", dish_count)

    print("\nSample restaurants:")
    restaurants = db.query(Restaurant).limit(5).all()

    for restaurant in restaurants:
        print(restaurant.name, "-", restaurant.city)

    print("\nSample dishes:")
    dishes = db.query(Dish).limit(5).all()

    for dish in dishes:
        print(dish.name, "-", dish.price)

finally:
    db.close()
