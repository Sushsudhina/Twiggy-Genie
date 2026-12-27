
import csv
from pathlib import Path

from app.database import Base, engine, SessionLocal
from app.models import Restaurant, Dish


# Find the dataset folder
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FOLDER = PROJECT_ROOT / "data" / "twiggy_genie_v1"


def to_bool(value):
    return str(value).strip().lower() == "true"


def import_restaurants(db):
    file_path = DATA_FOLDER / "restaurants.csv"

    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            restaurant = db.get(Restaurant, row["id"])

            if restaurant is None:
                restaurant = Restaurant(id=row["id"])

            restaurant.name = row["name"]
            restaurant.city = row["city"]
            restaurant.cuisine = row["cuisine"]
            restaurant.description = row["description"]
            restaurant.lat = float(row["lat"])
            restaurant.lng = float(row["lng"])
            restaurant.rating = float(row["rating"])
            restaurant.open_hours = row["open_hours"]
            restaurant.is_open = to_bool(row["is_open"])
            restaurant.price_band = int(row["price_band"])

            db.add(restaurant)

    db.commit()
    print("Restaurants imported successfully!")


def import_dishes(db):
    file_path = DATA_FOLDER / "dishes.csv"

    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            dish = db.get(Dish, row["id"])

            if dish is None:
                dish = Dish(id=row["id"])

            dish.restaurant_id = row["restaurant_id"]
            dish.name = row["name"]
            dish.veg_type = row["veg_type"]
            dish.jain_friendly = to_bool(row["jain_friendly"])
            dish.spice_level = int(row["spice_level"])
            dish.allergens = row["allergens"]
            dish.price = int(row["price"])
            dish.prep_minutes = int(row["prep_minutes"])
            dish.rating = float(row["rating"])

            db.add(dish)

    db.commit()
    print("Dishes imported successfully!")


def main():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        import_restaurants(db)
        import_dishes(db)

        print("Database setup completed!")

    except Exception as error:
        db.rollback()
        print("Import failed:", error)
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
