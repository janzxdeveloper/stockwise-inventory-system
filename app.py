from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    make_response
)

import csv
import io
from datetime import datetime
from werkzeug.security import check_password_hash

from database import initialize_database, get_db_connection

from algorithms import (
    linear_search_products,
    bubble_sort_products,
    binary_search_product,
    insertion_sort_products
)

from data_structures import (
    create_product_list,
    create_product_hash_table,
    hash_search_product,
    TransactionQueue,
    TransactionStack
)


# =================================
# APPLICATION CONFIGURATION
# =================================

app = Flask(__name__)

import os

app.secret_key = os.getenv("SECRET_KEY")

initialize_database()


# =================================
# LOGIN
# =================================

@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = None

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_db_connection()

        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        connection.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            return redirect(url_for("dashboard"))

        error = "Invalid username or password."

    return render_template("login.html", error=error)


# =================================
# DASHBOARD - INVENTORY ANALYTICS
# =================================

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    # 1. TOTAL PRODUCTS
    total_products = connection.execute("""
        SELECT COUNT(*)
        FROM products
    """).fetchone()[0]

    # 2. TOTAL STOCK QUANTITY
    total_stock = connection.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM products
    """).fetchone()[0]

    # 3. LOW STOCK PRODUCTS
    low_stock = connection.execute("""
        SELECT COUNT(*)
        FROM products
        WHERE quantity <= reorder_level
    """).fetchone()[0]

    # 4. TOTAL STOCK IN
    total_stock_in = connection.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM transactions
        WHERE transaction_type = 'Stock In'
    """).fetchone()[0]

    # 5. TOTAL STOCK OUT
    total_stock_out = connection.execute("""
        SELECT COALESCE(SUM(quantity), 0)
        FROM transactions
        WHERE transaction_type = 'Stock Out'
    """).fetchone()[0]

    # 6. TOTAL INVENTORY VALUE
    inventory_value = connection.execute("""
        SELECT COALESCE(SUM(price * quantity), 0)
        FROM products
    """).fetchone()[0]

    # 7. MOST STOCKED PRODUCTS
    top_products = connection.execute("""
        SELECT
            product_name,
            quantity
        FROM products
        ORDER BY quantity DESC
        LIMIT 5
    """).fetchall()

    # 8. RECENT TRANSACTIONS
    recent_transactions = connection.execute("""
        SELECT
            transactions.transaction_type,
            transactions.quantity,
            transactions.transaction_date,
            products.product_name
        FROM transactions
        JOIN products
            ON transactions.product_id = products.product_id
        ORDER BY transactions.transaction_id DESC
        LIMIT 5
    """).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        username=session["username"],
        role=session["role"],
        total_products=total_products,
        total_stock=total_stock,
        low_stock=low_stock,
        total_stock_in=total_stock_in,
        total_stock_out=total_stock_out,
        inventory_value=inventory_value,
        top_products=top_products,
        recent_transactions=recent_transactions
    )



# =================================
# PRODUCT MANAGEMENT - SEARCH, SORT & SUPPLIER FILTER
# =================================

@app.route("/products")
def products():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    sort = request.args.get("sort", "product_id")
    algorithm = request.args.get("algorithm", "bubble")
    supplier_filter = request.args.get("supplier_id", "").strip()

    allowed_sort = {
        "product_id": "product_id",
        "name": "product_name",
        "price": "price",
        "quantity": "quantity"
    }

    sort_column = allowed_sort.get(sort, "product_id")

    connection = get_db_connection()

    # GET ALL SUPPLIERS
    suppliers = connection.execute("""
        SELECT *
        FROM suppliers
        ORDER BY supplier_name ASC
    """).fetchall()

    # GET PRODUCTS WITH SUPPLIER NAMES
    all_products = connection.execute("""
        SELECT
            products.*,
            suppliers.supplier_name
        FROM products
        LEFT JOIN suppliers
            ON products.supplier_id = suppliers.supplier_id
    """).fetchall()

    connection.close()

    # FILTER PRODUCTS BY SUPPLIER
    if supplier_filter:
        try:
            selected_supplier_id = int(supplier_filter)

            displayed_products = [
                product for product in all_products
                if product["supplier_id"] == selected_supplier_id
            ]

        except ValueError:
            supplier_filter = ""
            displayed_products = list(all_products)

    else:
        displayed_products = list(all_products)

    # LINEAR SEARCH
    if search:
        displayed_products = linear_search_products(
            displayed_products,
            search
        )

    # SORTING ALGORITHM
    if algorithm == "insertion":

        displayed_products = insertion_sort_products(
            displayed_products,
            sort_column
        )

    else:

        displayed_products = bubble_sort_products(
            displayed_products,
            sort_column
        )

    return render_template(
        "products.html",
        products=displayed_products,
        suppliers=suppliers,
        search=search,
        sort=sort,
        algorithm=algorithm,
        supplier_filter=supplier_filter
    )


# =================================
# BINARY SEARCH AND HASH TABLE
# =================================

@app.route("/products/find/<int:product_id>")
def find_product(product_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    all_products = connection.execute("""
        SELECT *
        FROM products
        ORDER BY product_id ASC
    """).fetchall()

    connection.close()

    # LIST DATA STRUCTURE
    product_list = create_product_list(all_products)

    # HASH TABLE DATA STRUCTURE
    product_table = create_product_hash_table(product_list)

    # HASH TABLE SEARCH
    product = hash_search_product(product_table, product_id)

    # BINARY SEARCH
    binary_result = binary_search_product(
        product_list,
        product_id
    )

    if product and binary_result:

        return render_template(
            "products.html",
            products=[product],
            search="",
            sort="product_id"
        )

    flash("Product not found.", "error")

    return redirect(url_for("products"))


# =================================
# ADD PRODUCT WITH SUPPLIER
# =================================


@app.route("/products/add", methods=["GET", "POST"])
def add_product():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    if request.method == "POST":

        product_name = request.form.get("product_name", "").strip()
        category = request.form.get("category", "").strip()
        price = request.form.get("price", "").strip()
        quantity = request.form.get("quantity", "").strip()
        reorder_level = request.form.get("reorder_level", "").strip()
        supplier_input = request.form.get("supplier_id", "").strip()

        if not product_name or not category or not price or not quantity or not reorder_level:
            connection.close()
            flash("Please complete all required fields.", "error")
            return redirect(url_for("add_product"))

        existing_product = connection.execute("""
            SELECT product_id
            FROM products
            WHERE LOWER(TRIM(product_name)) = LOWER(TRIM(?))
        """, (product_name,)).fetchone()

        if existing_product:
            connection.close()
            flash("Product name already exists!", "error")
            return redirect(url_for("add_product"))

        try:
            price = float(price)
            quantity = int(quantity)
            reorder_level = int(reorder_level)

            if price < 0 or quantity < 0 or reorder_level < 0:
                raise ValueError

            supplier_id = int(supplier_input) if supplier_input else None

        except ValueError:
            connection.close()
            flash("Please enter valid product values.", "error")
            return redirect(url_for("add_product"))

        if supplier_id is not None:
            supplier = connection.execute("""
                SELECT supplier_id
                FROM suppliers
                WHERE supplier_id = ?
            """, (supplier_id,)).fetchone()

            if supplier is None:
                connection.close()
                flash("Selected supplier does not exist.", "error")
                return redirect(url_for("add_product"))

        connection.execute("""
            INSERT INTO products (
                product_name,
                category,
                price,
                quantity,
                reorder_level,
                supplier_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            product_name,
            category,
            price,
            quantity,
            reorder_level,
            supplier_id
        ))

        connection.commit()
        connection.close()

        flash("Product added successfully!", "success")
        return redirect(url_for("products"))

    suppliers = connection.execute("""
        SELECT *
        FROM suppliers
        ORDER BY supplier_name ASC
    """).fetchall()

    connection.close()

    return render_template(
        "add_product.html",
        suppliers=suppliers,
        product=None
    )


# =================================
# EDIT PRODUCT WITH SUPPLIER
# =================================

@app.route("/products/edit/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    product = connection.execute("""
        SELECT *
        FROM products
        WHERE product_id = ?
    """, (product_id,)).fetchone()

    if product is None:

        connection.close()

        flash("Product not found.", "error")

        return redirect(url_for("products"))

    if request.method == "POST":

        product_name = request.form.get("product_name", "").strip()
        category = request.form.get("category", "").strip()

        supplier_input = request.form.get("supplier_id", "").strip()

        try:
            price = float(request.form.get("price", ""))
            quantity = int(request.form.get("quantity", ""))
            reorder_level = int(request.form.get("reorder_level", ""))

            if not product_name or not category:
                raise ValueError

            if price < 0 or quantity < 0 or reorder_level < 0:
                raise ValueError

            supplier_id = int(supplier_input) if supplier_input else None

        except ValueError:

            connection.close()

            flash("Please enter valid product information.", "error")

            return redirect(
                url_for("edit_product", product_id=product_id)
            )

        # CHECK IF SELECTED SUPPLIER EXISTS
        if supplier_id is not None:

            supplier = connection.execute("""
                SELECT supplier_id
                FROM suppliers
                WHERE supplier_id = ?
            """, (supplier_id,)).fetchone()

            if supplier is None:

                connection.close()

                flash("Selected supplier does not exist.", "error")

                return redirect(
                    url_for("edit_product", product_id=product_id)
                )

        connection.execute("""
            UPDATE products
            SET product_name = ?,
                category = ?,
                price = ?,
                quantity = ?,
                reorder_level = ?,
                supplier_id = ?
            WHERE product_id = ?
        """, (
            product_name,
            category,
            price,
            quantity,
            reorder_level,
            supplier_id,
            product_id
        ))

        connection.commit()
        connection.close()

        flash("Product updated successfully!", "success")

        return redirect(url_for("products"))

    suppliers = connection.execute("""
        SELECT *
        FROM suppliers
        ORDER BY supplier_name ASC
    """).fetchall()

    connection.close()

    return render_template(
        "add_product.html",
        product=product,
        suppliers=suppliers
    )


# =================================
# DELETE PRODUCT
# =================================

@app.route("/products/delete/<int:product_id>", methods=["POST"])
def delete_product(product_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    product = connection.execute(
        "SELECT product_id FROM products WHERE product_id = ?",
        (product_id,)
    ).fetchone()

    if product is None:

        connection.close()

        flash("Product not found.", "error")

        return redirect(url_for("products"))

    transaction = connection.execute("""
        SELECT transaction_id
        FROM transactions
        WHERE product_id = ?
        LIMIT 1
    """, (product_id,)).fetchone()

    pending = connection.execute("""
        SELECT queue_id
        FROM pending_transactions
        WHERE product_id = ?
        LIMIT 1
    """, (product_id,)).fetchone()

    if transaction or pending:

        connection.close()

        flash(
            "Cannot delete a product with transaction history "
            "or pending transactions.",
            "error"
        )

        return redirect(url_for("products"))

    connection.execute(
        "DELETE FROM products WHERE product_id = ?",
        (product_id,)
    )

    connection.commit()
    connection.close()

    flash("Product deleted successfully!", "success")

    return redirect(url_for("products"))


# =================================
# STOCK TRANSACTIONS - FIFO QUEUE
# =================================

@app.route("/stock-transactions", methods=["GET", "POST"])
def stock_transactions():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    # ENQUEUE
    # Add a new stock request to the pending queue.

    if request.method == "POST":

        try:
            product_id = int(request.form.get("product_id", ""))
            transaction_type = request.form.get(
                "transaction_type", ""
            )
            quantity = int(request.form.get("quantity", ""))

            if product_id <= 0 or quantity <= 0:
                raise ValueError

            if transaction_type not in ["Stock In", "Stock Out"]:
                raise ValueError

        except ValueError:

            connection.close()

            flash(
                "Please enter valid transaction information.",
                "error"
            )

            return redirect(url_for("stock_transactions"))

        try:

            connection.execute("BEGIN")

            product = connection.execute("""
                SELECT product_id
                FROM products
                WHERE product_id = ?
            """, (product_id,)).fetchone()

            if product is None:

                connection.rollback()
                connection.close()

                flash("Selected product does not exist.", "error")

                return redirect(url_for("stock_transactions"))

            connection.execute("""
                INSERT INTO pending_transactions
                (
                    product_id,
                    transaction_type,
                    quantity,
                    user_id
                )
                VALUES (?, ?, ?, ?)
            """, (
                product_id,
                transaction_type,
                quantity,
                session["user_id"]
            ))

            connection.commit()

            flash(
                f"{transaction_type} request added to the FIFO queue!",
                "success"
            )

        except Exception:

            connection.rollback()

            flash(
                "An error occurred while adding the transaction to the queue.",
                "error"
            )

        finally:
            connection.close()

        return redirect(url_for("stock_transactions"))

    # DISPLAY PRODUCTS
    products_list = connection.execute("""
        SELECT product_id, product_name, quantity
        FROM products
        ORDER BY product_name ASC
    """).fetchall()

    # LOAD PENDING TRANSACTIONS IN FIFO ORDER
    pending_rows = connection.execute("""
        SELECT
            pending_transactions.queue_id,
            pending_transactions.product_id,
            pending_transactions.transaction_type,
            pending_transactions.quantity,
            pending_transactions.queued_at,
            users.username
        FROM pending_transactions
        JOIN users
            ON pending_transactions.user_id = users.user_id
        ORDER BY pending_transactions.queue_id ASC
    """).fetchall()

    connection.close()

    # QUEUE DATA STRUCTURE
    transaction_queue = TransactionQueue()

    for transaction in pending_rows:
        transaction_queue.enqueue(transaction)

    pending_transactions = transaction_queue.display()

    queue_size = transaction_queue.size()

    return render_template(
        "stock_transactions.html",
        products=products_list,
        pending_transactions=pending_transactions,
        queue_size=queue_size
    )


# =================================
# PROCESS NEXT FIFO TRANSACTION
# =================================

@app.route("/process-queue", methods=["POST"])
def process_queue():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    try:
        # Lock the database for this transaction so two requests
        # cannot process the same queue item at the same time.
        connection.execute("BEGIN")

        # Load pending requests from oldest to newest.
        pending_rows = connection.execute("""
            SELECT *
            FROM pending_transactions
            ORDER BY queue_id ASC
            FOR UPDATE
        """).fetchall()

        # Build the FIFO Queue.
        transaction_queue = TransactionQueue()

        for transaction in pending_rows:
            transaction_queue.enqueue(transaction)

        if transaction_queue.is_empty():
            connection.rollback()
            flash("There are no pending transactions.", "error")
            return redirect(url_for("stock_transactions"))

        # Get the oldest request.
        next_transaction = transaction_queue.dequeue()

        queue_id = next_transaction["queue_id"]
        product_id = next_transaction["product_id"]
        transaction_type = next_transaction["transaction_type"]
        user_id = next_transaction["user_id"]

        # Validate queued data again before changing inventory.
        try:
            quantity = int(next_transaction["quantity"])
            product_id = int(product_id)
        except (TypeError, ValueError):
            connection.execute("""
                DELETE FROM pending_transactions
                WHERE queue_id = ?
            """, (queue_id,))
            connection.commit()
            flash(
                "The oldest queued request contained invalid data "
                "and was removed.",
                "error"
            )
            return redirect(url_for("stock_transactions"))

        if quantity <= 0 or product_id <= 0:
            connection.execute("""
                DELETE FROM pending_transactions
                WHERE queue_id = ?
            """, (queue_id,))
            connection.commit()
            flash(
                "The oldest queued request had an invalid quantity "
                "or product ID and was removed.",
                "error"
            )
            return redirect(url_for("stock_transactions"))

        if transaction_type not in ("Stock In", "Stock Out"):
            connection.execute("""
                DELETE FROM pending_transactions
                WHERE queue_id = ?
            """, (queue_id,))
            connection.commit()
            flash(
                "The oldest queued request had an invalid transaction "
                "type and was removed.",
                "error"
            )
            return redirect(url_for("stock_transactions"))

        # Confirm that the product still exists.
        product = connection.execute("""
            SELECT product_name, quantity
            FROM products
            WHERE product_id = ?
        """, (product_id,)).fetchone()

        if product is None:
            connection.execute("""
                DELETE FROM pending_transactions
                WHERE queue_id = ?
            """, (queue_id,))
            connection.commit()
            flash(
                "The queued request was removed because its product "
                "no longer exists.",
                "error"
            )
            return redirect(url_for("stock_transactions"))

        # Apply the stock change with a database-level condition.
        if transaction_type == "Stock In":

            connection.execute("""
                UPDATE products
                SET quantity = quantity + ?
                WHERE product_id = ?
            """, (quantity, product_id))

        else:  # Stock Out

            update_result = connection.execute("""
                UPDATE products
                SET quantity = quantity - ?
                WHERE product_id = ?
                  AND quantity >= ?
            """, (quantity, product_id, quantity))

            if update_result.rowcount == 0:
                available_stock = product["quantity"]

                # Remove the failed request so the FIFO queue can continue.
                connection.execute("""
                    DELETE FROM pending_transactions
                    WHERE queue_id = ?
                """, (queue_id,))

                connection.commit()

                flash(
                    f"Stock Out request rejected for "
                    f"{product['product_name']}. Requested: {quantity}, "
                    f"Available: {available_stock}. "
                    f"The request was removed from the queue.",
                    "error"
                )
                return redirect(url_for("stock_transactions"))

        # Record only successfully processed transactions.
        connection.execute("""
            INSERT INTO transactions
            (
                product_id,
                transaction_type,
                quantity,
                user_id
            )
            VALUES (?, ?, ?, ?)
        """, (
            product_id,
            transaction_type,
            quantity,
            user_id
        ))

        # Remove the successfully processed request from the database queue.
        connection.execute("""
            DELETE FROM pending_transactions
            WHERE queue_id = ?
        """, (queue_id,))

        connection.commit()

        flash(
            f"FIFO successful! {transaction_type} of {quantity} units "
            f"of {product['product_name']} processed.",
            "success"
        )

    except Exception:
        connection.rollback()
        flash(
            "An error occurred while processing the queue. "
            "No inventory changes were saved.",
            "error"
        )

    finally:
        connection.close()

    return redirect(url_for("stock_transactions"))


# =================================
# TRANSACTION HISTORY - STACK (LIFO)
# =================================

@app.route("/transactions")
def transaction_history():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()

    connection = get_db_connection()

    transactions = connection.execute("""
        SELECT
            transactions.transaction_id,
            transactions.transaction_type,
            transactions.quantity,
            transactions.transaction_date,
            products.product_name,
            users.username
        FROM transactions
        JOIN products
            ON transactions.product_id = products.product_id
        JOIN users
            ON transactions.user_id = users.user_id
        WHERE products.product_name LIKE ?
           OR CAST(transactions.transaction_id AS TEXT) LIKE ?
           OR users.username LIKE ?
        ORDER BY transactions.transaction_id ASC
    """, (
        f"%{search}%",
        f"%{search}%",
        f"%{search}%"
    )).fetchall()

    connection.close()

    # STACK DATA STRUCTURE
    transaction_stack = TransactionStack()

    # PUSH transactions into the stack.
    for transaction in transactions:
        transaction_stack.push(transaction)

    # DISPLAY newest transactions first using LIFO.
    recent_transactions = transaction_stack.display()

    return render_template(
        "transactions.html",
        transactions=recent_transactions,
        search=search
    )

# =================================
# INVENTORY REPORT - CSV EXPORT
# =================================

@app.route("/reports/export")
def export_inventory_report():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    products = connection.execute("""
        SELECT
            product_id,
            product_name,
            category,
            price,
            quantity,
            reorder_level
        FROM products
        ORDER BY product_id ASC
    """).fetchall()

    connection.close()

    # CREATE CSV FILE IN MEMORY
    output = io.StringIO()
    writer = csv.writer(output)

    # CSV HEADERS
    writer.writerow([
        "Product ID",
        "Product Name",
        "Category",
        "Price",
        "Quantity",
        "Reorder Level",
        "Stock Status",
        "Total Value"
    ])

    # PRODUCT DATA
    for product in products:

        if product["quantity"] <= product["reorder_level"]:
            status = "Low Stock"
        else:
            status = "Available"

        total_value = product["price"] * product["quantity"]

        writer.writerow([
            product["product_id"],
            product["product_name"],
            product["category"],
            product["price"],
            product["quantity"],
            product["reorder_level"],
            status,
            total_value
        ])

    # CREATE DOWNLOAD RESPONSE
    response = make_response("\ufeff" + output.getvalue())

    response.headers["Content-Disposition"] = (
        "attachment; filename=StockWise_Inventory_Report.csv"
    )

    response.headers["Content-Type"] = "text/csv; charset=utf-8"

    return response


# =================================
# PRINTABLE INVENTORY REPORT
# =================================

@app.route("/reports")
def inventory_report():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    # GET PRODUCTS WITH SUPPLIER NAMES
    products = connection.execute("""
        SELECT
            products.*,
            suppliers.supplier_name
        FROM products
        LEFT JOIN suppliers
            ON products.supplier_id = suppliers.supplier_id
        ORDER BY products.product_id ASC
    """).fetchall()

    # TOTAL PRODUCTS
    total_products = len(products)

    # TOTAL STOCK QUANTITY
    total_stock = sum(
        product["quantity"] for product in products
    )

    # TOTAL INVENTORY VALUE
    inventory_value = sum(
        product["price"] * product["quantity"]
        for product in products
    )

    connection.close()

    return render_template(
        "inventory_report.html",
        products=products,
        total_products=total_products,
        total_stock=total_stock,
        inventory_value=inventory_value,
        generated_date=datetime.now().strftime("%B %d, %Y %I:%M %p")
    )


# =================================
# LOW STOCK
# =================================

@app.route("/low-stock")
def low_stock():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()

    products = conn.execute("""
        SELECT *
        FROM products
        WHERE quantity <= reorder_level
        ORDER BY quantity ASC
    """).fetchall()

    conn.close()

    return render_template(
        "low_stock.html",
        products=products
    )


# =================================
# SUPPLIER MANAGEMENT
# =================================

# VIEW SUPPLIERS
@app.route("/suppliers")
def suppliers():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    supplier_list = connection.execute("""
        SELECT
            suppliers.*,
            COUNT(products.product_id) AS product_count
        FROM suppliers
        LEFT JOIN products
            ON suppliers.supplier_id = products.supplier_id
        GROUP BY suppliers.supplier_id
        ORDER BY suppliers.supplier_name ASC
    """).fetchall()

    connection.close()

    return render_template(
        "suppliers.html",
        suppliers=supplier_list
    )



@app.route("/suppliers/add", methods=["GET", "POST"])
def add_supplier():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        supplier_name = request.form.get(
            "supplier_name", ""
        ).strip()

        contact_person = request.form.get(
            "contact_person", ""
        ).strip()

        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()

        if not supplier_name:
            flash("Supplier name is required.", "error")
            return redirect(url_for("add_supplier"))

        connection = get_db_connection()

        existing_supplier = connection.execute("""
            SELECT supplier_id
            FROM suppliers
            WHERE LOWER(TRIM(supplier_name)) = LOWER(TRIM(?))
        """, (supplier_name,)).fetchone()

        if existing_supplier:
            connection.close()
            flash("Supplier already exists!", "error")
            return redirect(url_for("add_supplier"))

        connection.execute("""
            INSERT INTO suppliers (
                supplier_name,
                contact_person,
                phone,
                email,
                address
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            supplier_name,
            contact_person,
            phone,
            email,
            address
        ))

        connection.commit()
        connection.close()

        flash("Supplier added successfully!", "success")
        return redirect(url_for("suppliers"))

    return render_template("add_supplier.html", supplier=None)


# EDIT SUPPLIER
@app.route(
    "/suppliers/edit/<int:supplier_id>",
    methods=["GET", "POST"]
)
def edit_supplier(supplier_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    supplier = connection.execute("""
        SELECT *
        FROM suppliers
        WHERE supplier_id = ?
    """, (supplier_id,)).fetchone()

    if supplier is None:

        connection.close()

        flash("Supplier not found.", "error")

        return redirect(url_for("suppliers"))

    if request.method == "POST":

        supplier_name = request.form.get(
            "supplier_name", ""
        ).strip()

        contact_person = request.form.get(
            "contact_person", ""
        ).strip()

        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()

        if not supplier_name:

            connection.close()

            flash("Supplier name is required.", "error")

            return redirect(
                url_for("edit_supplier", supplier_id=supplier_id)
            )

        connection.execute("""
            UPDATE suppliers
            SET supplier_name = ?,
                contact_person = ?,
                phone = ?,
                email = ?,
                address = ?
            WHERE supplier_id = ?
        """, (
            supplier_name,
            contact_person,
            phone,
            email,
            address,
            supplier_id
        ))

        connection.commit()
        connection.close()

        flash("Supplier updated successfully!", "success")

        return redirect(url_for("suppliers"))

    connection.close()

    return render_template(
        "add_supplier.html",
        supplier=supplier
    )


# DELETE SUPPLIER
@app.route(
    "/suppliers/delete/<int:supplier_id>",
    methods=["POST"]
)
def delete_supplier(supplier_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    supplier = connection.execute("""
        SELECT supplier_id
        FROM suppliers
        WHERE supplier_id = ?
    """, (supplier_id,)).fetchone()

    if supplier is None:

        connection.close()

        flash("Supplier not found.", "error")

        return redirect(url_for("suppliers"))

    connection.execute("""
        DELETE FROM suppliers
        WHERE supplier_id = ?
    """, (supplier_id,))

    connection.commit()
    connection.close()

    flash("Supplier deleted successfully!", "success")

    return redirect(url_for("suppliers"))

# =================================
# LOGOUT
# =================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# =================================
# RUN APPLICATION
# =================================

if __name__ == "__main__":
    app.run(debug=True)
