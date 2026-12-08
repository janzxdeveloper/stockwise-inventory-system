import sqlite3
from database import get_db_connection


sqlite_connection = sqlite3.connect("inventory.db")
sqlite_connection.row_factory = sqlite3.Row

postgres_connection = get_db_connection()

sqlite_cursor = sqlite_connection.cursor()
postgres_cursor = postgres_connection.cursor()

tables = [
    "users",
    "suppliers",
    "products",
    "transactions",
    "pending_transactions"
]

try:
    # Clear the automatically created Neon records
    postgres_cursor.execute("""
        TRUNCATE TABLE
            pending_transactions,
            transactions,
            products,
            suppliers,
            users
        RESTART IDENTITY CASCADE
    """)

    # Migrate original SQLite records
    for table in tables:

        print(f"Migrating {table}...")

        rows = sqlite_cursor.execute(
            f"SELECT * FROM {table}"
        ).fetchall()

        if not rows:
            print(f"No records found in {table}.")
            continue

        columns = rows[0].keys()

        column_names = ", ".join(columns)
        placeholders = ", ".join(
            ["%s"] * len(columns)
        )

        query = f"""
            INSERT INTO {table} ({column_names})
            VALUES ({placeholders})
        """

        for row in rows:
            postgres_cursor.execute(
                query,
                tuple(row)
            )

        print(f"{len(rows)} records migrated.")

    # Reset PostgreSQL ID sequences
    for table, column in [
        ("users", "user_id"),
        ("suppliers", "supplier_id"),
        ("products", "product_id"),
        ("transactions", "transaction_id"),
        ("pending_transactions", "queue_id")
    ]:

        postgres_cursor.execute(
            f"""
            SELECT setval(
                pg_get_serial_sequence(%s, %s),
                COALESCE(MAX({column}), 1),
                MAX({column}) IS NOT NULL
            )
            FROM {table}
            """,
            (table, column)
        )

    postgres_connection.commit()

    print("Migration completed successfully!")

except Exception as error:

    postgres_connection.rollback()
    print("Migration failed:", error)

finally:

    sqlite_connection.close()
    postgres_connection.close()