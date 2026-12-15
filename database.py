import os
import psycopg2
from psycopg2.extras import DictCursor
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()


# ==========================================
# DATABASE CONNECTION
# ==========================================

class CompatibleCursor:

    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, query, params=None):
        query = query.replace("?", "%s")

        if params is None:
            self.cursor.execute(query)
        else:
            self.cursor.execute(query, params)

        return self

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class CompatibleConnection:

    def __init__(self, connection):
        self.connection = connection

    def cursor(self):
        return CompatibleCursor(self.connection.cursor())

    def execute(self, query, params=None):
        cursor = self.cursor()
        return cursor.execute(query, params)

    def __getattr__(self, name):
        return getattr(self.connection, name)


def get_db_connection():

    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    connection = psycopg2.connect(
        database_url,
        cursor_factory=DictCursor
    )

    return CompatibleConnection(connection)


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id SERIAL PRIMARY KEY,
            username VARCHAR(100) NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role VARCHAR(20) NOT NULL
                CHECK(role IN ('admin', 'staff'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            supplier_id SERIAL PRIMARY KEY,
            supplier_name TEXT NOT NULL,
            contact_person TEXT,
            phone TEXT,
            email TEXT,
            address TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            product_id SERIAL PRIMARY KEY,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            price NUMERIC(10, 2) NOT NULL CHECK(price >= 0),
            quantity INTEGER NOT NULL CHECK(quantity >= 0),
            reorder_level INTEGER NOT NULL DEFAULT 5
                CHECK(reorder_level >= 0),
            supplier_id INTEGER REFERENCES suppliers(supplier_id)
                ON DELETE SET NULL
        )
    """)

        # Allow products to be hidden without deleting transaction history
    cursor.execute("""
        ALTER TABLE products
        ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN NOT NULL DEFAULT FALSE
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id SERIAL PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products(product_id),
            transaction_type TEXT NOT NULL
                CHECK(transaction_type IN ('Stock In', 'Stock Out')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER NOT NULL REFERENCES users(user_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pending_transactions (
            queue_id SERIAL PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products(product_id),
            transaction_type TEXT NOT NULL
                CHECK(transaction_type IN ('Stock In', 'Stock Out')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            user_id INTEGER NOT NULL REFERENCES users(user_id),
            queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute(
        "SELECT user_id FROM users WHERE username = %s",
        ("admin",)
    )

    existing_admin = cursor.fetchone()

    if existing_admin is None:

        hashed_password = generate_password_hash("admin123")

        cursor.execute("""
            INSERT INTO users (username, password, role)
            VALUES (%s, %s, %s)
        """, ("admin", hashed_password, "admin"))

    connection.commit()
    cursor.close()
    connection.close()


if __name__ == "__main__":
    initialize_database()
    print("PostgreSQL database initialized successfully!")
