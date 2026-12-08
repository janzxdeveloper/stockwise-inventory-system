from database import get_db_connection

connection = get_db_connection()
cursor = connection.cursor()

tables = [
    "users",
    "suppliers",
    "products",
    "transactions"
]

for table in tables:
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    result = cursor.fetchone()

    print(f"{table}: {result[0]} records")

connection.close()