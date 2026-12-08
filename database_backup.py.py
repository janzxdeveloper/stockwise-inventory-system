
import sqlite3
from werkzeug.security import generate_password_hash


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():

    connection = sqlite3.connect("inventory.db")
    connection.row_factory = sqlite3.Row

    # Enable foreign key constraints
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():

    connection = get_db_connection()
    cursor = connection.cursor()

    # ======================================
    # USERS TABLE
    # ======================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'staff'))
        )
    """)

    # ======================================
    # SUPPLIERS TABLE
    # ======================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_name TEXT NOT NULL,
            contact_person TEXT,
            phone TEXT,
            email TEXT,
            address TEXT
        )
    """)

    # ======================================
    # PRODUCTS TABLE
    # ======================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL CHECK(price >= 0),
            quantity INTEGER NOT NULL CHECK(quantity >= 0),
            reorder_level INTEGER NOT NULL DEFAULT 5
                CHECK(reorder_level >= 0)
        )
    """)

    # ======================================
    # ADD SUPPLIER ID TO EXISTING PRODUCTS
    # ======================================

    columns = cursor.execute(
        "PRAGMA table_info(products)"
    ).fetchall()

    column_names = [column["name"] for column in columns]

    if "supplier_id" not in column_names:

        cursor.execute("""
            ALTER TABLE products
            ADD COLUMN supplier_id INTEGER
            REFERENCES suppliers(supplier_id)
            ON DELETE SET NULL
        """)

    # ======================================
    # TRANSACTIONS TABLE
    # ======================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL
                CHECK(transaction_type IN ('Stock In', 'Stock Out')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(product_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)

    # ======================================
    # PENDING TRANSACTIONS TABLE
    # ======================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pending_transactions (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL
                CHECK(transaction_type IN ('Stock In', 'Stock Out')),
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            user_id INTEGER NOT NULL,
            queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(product_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    """)

    # ======================================
    # DEFAULT ADMIN ACCOUNT
    # ======================================

    cursor.execute(
        "SELECT user_id FROM users WHERE username = ?",
        ("admin",)
    )

    existing_admin = cursor.fetchone()

    if existing_admin is None:

        hashed_password = generate_password_hash("admin123")

        cursor.execute("""
            INSERT INTO users (username, password, role)
            VALUES (?, ?, ?)
        """, ("admin", hashed_password, "admin"))

    connection.commit()
    connection.close()


# ==========================================
# RUN DATABASE INITIALIZATION
# ==========================================

if __name__ == "__main__":

    initialize_database()

    print("Database initialized successfully!")
