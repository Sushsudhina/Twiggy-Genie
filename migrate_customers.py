
import sqlite3

DB_NAME = "twiggy_genie.db"

conn = sqlite3.connect(DB_NAME)

try:
    # Disable foreign-key enforcement during the table rebuild.
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN")

    # Create the updated customer table.
    conn.execute("""
        CREATE TABLE customers_new (
            id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            email VARCHAR UNIQUE,
            phone VARCHAR UNIQUE,
            password VARCHAR,
            city VARCHAR NOT NULL,
            diet VARCHAR DEFAULT 'veg',
            allergens VARCHAR DEFAULT '',
            budget INTEGER DEFAULT 500
        )
    """)

    # Preserve all existing customer information.
    conn.execute("""
        INSERT INTO customers_new (
            id, name, email, password,
            city, diet, allergens, budget
        )
        SELECT
            id, name, email, password,
            city, diet, allergens, budget
        FROM customers
    """)

    # Replace the old table.
    conn.execute("DROP TABLE customers")
    conn.execute(
        "ALTER TABLE customers_new RENAME TO customers"
    )

    # Recreate indexes.
    conn.execute("""
        CREATE INDEX ix_customers_id ON customers (id)
    """)
    conn.execute("""
        CREATE INDEX ix_customers_email ON customers (email)
    """)
    conn.execute("""
        CREATE INDEX ix_customers_phone ON customers (phone)
    """)

    conn.commit()

    print("Customer database migration successful!")

except Exception as error:
    conn.rollback()
    print("Migration failed:", error)

finally:
    conn.close()
