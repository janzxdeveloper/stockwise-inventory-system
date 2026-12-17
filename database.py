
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

    try:

        # ==================================
        # USERS TABLE
        # ==================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id SERIAL PRIMARY KEY,
                username VARCHAR(100) NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role VARCHAR(20) NOT NULL
                    CHECK(role IN ('admin', 'staff'))
            )
        """)

        # ==================================
        # SUPPLIERS TABLE
        # ==================================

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

        # ==================================
        # PRODUCTS TABLE
        # ==================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                product_id SERIAL PRIMARY KEY,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                price NUMERIC(10, 2) NOT NULL
                    CHECK(price >= 0),
                quantity INTEGER NOT NULL
                    CHECK(quantity >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 5
                    CHECK(reorder_level >= 0),
                supplier_id INTEGER
                    REFERENCES suppliers(supplier_id)
                    ON DELETE SET NULL
            )
        """)

        # ==================================
        # COMPLETED TRANSACTIONS TABLE
        # ==================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                transaction_id SERIAL PRIMARY KEY,
                product_id INTEGER NOT NULL
                    REFERENCES products(product_id),
                transaction_type TEXT NOT NULL
                    CHECK(
                        transaction_type IN ('Stock In', 'Stock Out')
                    ),
                quantity INTEGER NOT NULL
                    CHECK(quantity > 0),
                transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER NOT NULL
                    REFERENCES users(user_id)
            )
        """)

        # ==================================
        # PENDING TRANSACTIONS TABLE
        # ==================================

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending_transactions (
                queue_id SERIAL PRIMARY KEY,

                product_id INTEGER NOT NULL
                    REFERENCES products(product_id),

                transaction_type TEXT NOT NULL
                    CHECK(
                        transaction_type IN ('Stock In', 'Stock Out')
                    ),

                quantity INTEGER NOT NULL
                    CHECK(quantity > 0),

                user_id INTEGER NOT NULL
                    REFERENCES users(user_id),

                queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                status VARCHAR(20) NOT NULL DEFAULT 'Pending',

                approved_by INTEGER
                    REFERENCES users(user_id),

                approved_at TIMESTAMP,

                rejection_reason TEXT
            )
        """)

        # ==================================
        # MIGRATION FOR EXISTING DATABASES
        # ==================================

        # Add status to existing pending request records.
        cursor.execute("""
            ALTER TABLE pending_transactions
            ADD COLUMN IF NOT EXISTS status
            VARCHAR(20) NOT NULL DEFAULT 'Pending'
        """)

        # Record the Admin who handled the request.
        cursor.execute("""
            ALTER TABLE pending_transactions
            ADD COLUMN IF NOT EXISTS approved_by
            INTEGER REFERENCES users(user_id)
        """)

        # Record approval or rejection date.
        cursor.execute("""
            ALTER TABLE pending_transactions
            ADD COLUMN IF NOT EXISTS approved_at
            TIMESTAMP
        """)

        # Store the reason when a request is rejected.
        cursor.execute("""
            ALTER TABLE pending_transactions
            ADD COLUMN IF NOT EXISTS rejection_reason
            TEXT
        """)

        # ==================================
        # STATUS VALIDATION
        # ==================================

        cursor.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname =
                        'pending_transactions_status_check'
                ) THEN

                    ALTER TABLE pending_transactions
                    ADD CONSTRAINT
                        pending_transactions_status_check
                    CHECK (
                        status IN (
                            'Pending',
                            'Approved',
                            'Rejected'
                        )
                    );

                END IF;
            END
            $$
        """)

        # ==================================
        # PERFORMANCE INDEX
        # ==================================

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_pending_transactions_status_queue
            ON pending_transactions(status, queue_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_transactions_user
            ON transactions(user_id)
        """)

        # ==================================
        # DEFAULT ADMIN ACCOUNT
        # ==================================

        cursor.execute(
            "SELECT user_id FROM users WHERE username = ?",
            ("admin",)
        )

        existing_admin = cursor.fetchone()

        if existing_admin is None:

            hashed_password = generate_password_hash("admin123")

            cursor.execute("""
                INSERT INTO users (
                    username,
                    password,
                    role
                )
                VALUES (?, ?, ?)
            """, (
                "admin",
                hashed_password,
                "admin"
            ))

            print("Default Admin account created.")

        connection.commit()

        print("PostgreSQL database initialized successfully!")

    except Exception:

        connection.rollback()
        raise

    finally:

        cursor.close()
        connection.close()


# ==========================================
# RUN DATABASE INITIALIZATION
# ==========================================

if __name__ == "__main__":

    initialize_database()
