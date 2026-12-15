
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

from functools import wraps
import csv
import io
import os
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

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


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

initialize_database()


# ==========================================
# ACCESS CONTROL
# ==========================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            flash("Access denied. Admin permission required.", "error")
            return redirect(url_for("dashboard"))

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# LOGIN
# ==========================================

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

        try:
            user = connection.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,)
            ).fetchone()
        finally:
            connection.close()

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            return redirect(url_for("dashboard"))

        error = "Invalid username or password."

    return render_template("login.html", error=error)


# ==========================================
# STAFF ACCOUNT REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = None

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not password or not confirm_password:
            error = "Please complete all fields."

        elif len(username) < 3 or len(username) > 30:
            error = "Username must be between 3 and 30 characters."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        else:

            connection = get_db_connection()

            try:

                existing_user = connection.execute("""
                    SELECT user_id
                    FROM users
                    WHERE LOWER(TRIM(username)) = LOWER(TRIM(?))
                """, (username,)).fetchone()

                if existing_user:
                    error = "Username already exists. Please choose another."

                else:

                    hashed_password = generate_password_hash(password)

                    connection.execute("""
                        INSERT INTO users (username, password, role)
                        VALUES (?, ?, 'staff')
                    """, (
                        username,
                        hashed_password
                    ))

                    connection.commit()

                    flash(
                        "Staff account created successfully! You can now log in.",
                        "success"
                    )

                    return redirect(url_for("login"))

            except Exception:

                connection.rollback()
                error = "Unable to create account. Please try again."

            finally:
                connection.close()

    return render_template("register.html", error=error)


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/dashboard")
@login_required
def dashboard():

    connection = get_db_connection()

    try:

        total_products = connection.execute("""
            SELECT COUNT(*)
            FROM products
            WHERE is_deleted = FALSE
              AND quantity > 0
        """).fetchone()[0]

        total_stock = connection.execute("""
            SELECT COALESCE(SUM(quantity), 0)
            FROM products
            WHERE is_deleted = FALSE
        """).fetchone()[0]

        low_stock = connection.execute("""
            SELECT COUNT(*)
            FROM products
            WHERE is_deleted = FALSE
              AND quantity > 0
              AND quantity <= reorder_level
        """).fetchone()[0]

        if session["role"] == "admin":

            total_stock_in = connection.execute("""
                SELECT COALESCE(SUM(quantity), 0)
                FROM transactions
                WHERE transaction_type = 'Stock In'
            """).fetchone()[0]

            total_stock_out = connection.execute("""
                SELECT COALESCE(SUM(quantity), 0)
                FROM transactions
                WHERE transaction_type = 'Stock Out'
            """).fetchone()[0]

            inventory_value = connection.execute("""
                SELECT COALESCE(SUM(price * quantity), 0)
                FROM products
                WHERE is_deleted = FALSE
            """).fetchone()[0]

        else:

            total_stock_in = 0
            total_stock_out = 0
            inventory_value = 0

        top_products = connection.execute("""
            SELECT product_name, quantity
            FROM products
            WHERE is_deleted = FALSE
              AND quantity > 0
            ORDER BY quantity DESC
            LIMIT 5
        """).fetchall()

        if session["role"] == "admin":

            recent_transactions = connection.execute("""
                SELECT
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
                ORDER BY transactions.transaction_id DESC
                LIMIT 5
            """).fetchall()

        else:

            recent_transactions = connection.execute("""
                SELECT
                    transactions.transaction_type,
                    transactions.quantity,
                    transactions.transaction_date,
                    products.product_name
                FROM transactions
                JOIN products
                    ON transactions.product_id = products.product_id
                WHERE transactions.user_id = ?
                ORDER BY transactions.transaction_id DESC
                LIMIT 5
            """, (session["user_id"],)).fetchall()

    finally:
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


# ==========================================
# PRODUCT MANAGEMENT - SEARCH AND SORT
# ==========================================

@app.route("/products")
@login_required
def products():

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

    try:

        suppliers = connection.execute("""
            SELECT *
            FROM suppliers
            ORDER BY supplier_name ASC
        """).fetchall()

        all_products = connection.execute("""
            SELECT
                products.*,
                suppliers.supplier_name
            FROM products
            LEFT JOIN suppliers
                ON products.supplier_id = suppliers.supplier_id
            WHERE products.is_deleted = FALSE
              AND products.quantity > 0
        """).fetchall()

    finally:
        connection.close()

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

    if search:
        displayed_products = linear_search_products(
            displayed_products,
            search
        )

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


# ==========================================
# BINARY SEARCH AND HASH TABLE
# ==========================================

@app.route("/products/find/<int:product_id>")
@login_required
def find_product(product_id):

    connection = get_db_connection()

    try:

        all_products = connection.execute("""
            SELECT
                products.*,
                suppliers.supplier_name
            FROM products
            LEFT JOIN suppliers
                ON products.supplier_id = suppliers.supplier_id
            WHERE products.is_deleted = FALSE
              AND products.quantity > 0
            ORDER BY products.product_id ASC
        """).fetchall()

        suppliers = connection.execute("""
            SELECT *
            FROM suppliers
            ORDER BY supplier_name ASC
        """).fetchall()

    finally:
        connection.close()

    product_list = create_product_list(all_products)

    product_table = create_product_hash_table(product_list)

    product = hash_search_product(product_table, product_id)

    binary_result = binary_search_product(
        product_list,
        product_id
    )

    if product and binary_result:

        return render_template(
            "products.html",
            products=[product],
            suppliers=suppliers,
            search="",
            sort="product_id",
            algorithm="bubble",
            supplier_filter=""
        )

    flash("Product not found.", "error")

    return redirect(url_for("products"))


# ==========================================
# ADD PRODUCT - ADMIN ONLY
# ==========================================

@app.route("/products/add", methods=["GET", "POST"])
@admin_required
def add_product():

    connection = get_db_connection()

    if request.method == "POST":

        product_name = request.form.get("product_name", "").strip()
        category = request.form.get("category", "").strip()
        price_input = request.form.get("price", "").strip()
        reorder_input = request.form.get("reorder_level", "").strip()
        supplier_input = request.form.get("supplier_id", "").strip()

        if not all([
            product_name,
            category,
            price_input,
            reorder_input
        ]):

            connection.close()
            flash("Please complete all required fields.", "error")
            return redirect(url_for("add_product"))

        existing_product = connection.execute("""
            SELECT product_id
            FROM products
            WHERE LOWER(TRIM(product_name)) = LOWER(TRIM(?))
              AND is_deleted = FALSE
        """, (product_name,)).fetchone()

        if existing_product:

            connection.close()
            flash("Product name already exists!", "error")
            return redirect(url_for("add_product"))

        try:

            price = float(price_input)
            quantity = 0
            reorder_level = int(reorder_input)

            if price < 0 or reorder_level < 0:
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
                supplier_id,
                is_deleted
            )
            VALUES (?, ?, ?, ?, ?, ?, FALSE)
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


# ==========================================
# EDIT PRODUCT - ADMIN ONLY
# ==========================================

@app.route("/products/edit/<int:product_id>", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):

    connection = get_db_connection()

    product = connection.execute("""
        SELECT *
        FROM products
        WHERE product_id = ?
          AND is_deleted = FALSE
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
            reorder_level = int(request.form.get("reorder_level", ""))

            if not product_name or not category:
                raise ValueError

            if price < 0 or reorder_level < 0:
                raise ValueError

            supplier_id = int(supplier_input) if supplier_input else None

        except ValueError:

            connection.close()
            flash("Please enter valid product information.", "error")

            return redirect(
                url_for("edit_product", product_id=product_id)
            )

        duplicate = connection.execute("""
            SELECT product_id
            FROM products
            WHERE LOWER(TRIM(product_name)) = LOWER(TRIM(?))
              AND product_id != ?
              AND is_deleted = FALSE
        """, (product_name, product_id)).fetchone()

        if duplicate:

            connection.close()
            flash("Another product already uses that name.", "error")

            return redirect(
                url_for("edit_product", product_id=product_id)
            )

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
                reorder_level = ?,
                supplier_id = ?
            WHERE product_id = ?
              AND is_deleted = FALSE
        """, (
            product_name,
            category,
            price,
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


# ==========================================
# DELETE PRODUCT - ADMIN ONLY
# SOFT DELETE - PRESERVE HISTORY
# ==========================================

@app.route("/products/delete/<int:product_id>", methods=["POST"])
@admin_required
def delete_product(product_id):

    connection = get_db_connection()

    try:

        product = connection.execute("""
            SELECT product_id, product_name
            FROM products
            WHERE product_id = ?
              AND is_deleted = FALSE
        """, (product_id,)).fetchone()

        if product is None:

            flash("Product not found.", "error")
            return redirect(url_for("products"))

        pending = connection.execute("""
            SELECT queue_id
            FROM pending_transactions
            WHERE product_id = ?
              AND status = 'Pending'
            LIMIT 1
        """, (product_id,)).fetchone()

        if pending:

            flash(
                "Cannot delete this product while it has pending stock requests.",
                "error"
            )

            return redirect(url_for("products"))

        connection.execute("""
            UPDATE products
            SET is_deleted = TRUE
            WHERE product_id = ?
        """, (product_id,))

        connection.commit()

        flash(
            "Product deleted successfully! Transaction history was preserved.",
            "success"
        )

    except Exception:

        connection.rollback()

        flash(
            "Unable to delete product. Please try again.",
            "error"
        )

    finally:
        connection.close()

    return redirect(url_for("products"))


# ==========================================
# STOCK TRANSACTIONS - SUBMIT REQUEST
# ==========================================

@app.route("/stock-transactions", methods=["GET", "POST"])
@login_required
def stock_transactions():

    connection = get_db_connection()

    if request.method == "POST":

        try:

            product_id = int(request.form.get("product_id", ""))
            transaction_type = request.form.get("transaction_type", "")
            quantity = int(request.form.get("quantity", ""))

            if product_id <= 0 or quantity <= 0:
                raise ValueError

            if transaction_type not in ["Stock In", "Stock Out"]:
                raise ValueError

        except ValueError:

            connection.close()
            flash("Please enter valid transaction information.", "error")
            return redirect(url_for("stock_transactions"))

        product = connection.execute("""
            SELECT product_id
            FROM products
            WHERE product_id = ?
              AND is_deleted = FALSE
        """, (product_id,)).fetchone()

        if product is None:

            connection.close()
            flash("Selected product does not exist or has been deleted.", "error")
            return redirect(url_for("stock_transactions"))

        connection.execute("""
            INSERT INTO pending_transactions (
                product_id,
                transaction_type,
                quantity,
                user_id,
                status
            )
            VALUES (?, ?, ?, ?, 'Pending')
        """, (
            product_id,
            transaction_type,
            quantity,
            session["user_id"]
        ))

        connection.commit()
        connection.close()

        flash(
            "Your stock request has been submitted for Admin approval.",
            "success"
        )

        return redirect(url_for("stock_transactions"))

    try:

        # Zero-stock products are still available for Stock In.
        # Deleted products are excluded.
        products_list = connection.execute("""
            SELECT product_id, product_name, quantity
            FROM products
            WHERE is_deleted = FALSE
            ORDER BY product_name ASC
        """).fetchall()

        # ======================================
        # PENDING REQUESTS
        # ======================================

        if session["role"] == "admin":

            pending_rows = connection.execute("""
                SELECT
                    pending_transactions.queue_id,
                    pending_transactions.product_id,
                    pending_transactions.transaction_type,
                    pending_transactions.quantity,
                    pending_transactions.queued_at,
                    pending_transactions.status,
                    pending_transactions.user_id,
                    users.username,
                    products.product_name
                FROM pending_transactions
                JOIN users
                    ON pending_transactions.user_id = users.user_id
                JOIN products
                    ON pending_transactions.product_id = products.product_id
                WHERE pending_transactions.status = 'Pending'
                ORDER BY pending_transactions.queue_id ASC
            """).fetchall()

        else:

            pending_rows = connection.execute("""
                SELECT
                    pending_transactions.queue_id,
                    pending_transactions.product_id,
                    pending_transactions.transaction_type,
                    pending_transactions.quantity,
                    pending_transactions.queued_at,
                    pending_transactions.status,
                    pending_transactions.user_id,
                    users.username,
                    products.product_name
                FROM pending_transactions
                JOIN users
                    ON pending_transactions.user_id = users.user_id
                JOIN products
                    ON pending_transactions.product_id = products.product_id
                WHERE pending_transactions.status = 'Pending'
                  AND pending_transactions.user_id = ?
                ORDER BY pending_transactions.queue_id ASC
            """, (session["user_id"],)).fetchall()

        # ======================================
        # FIFO QUEUE
        # ======================================

        transaction_queue = TransactionQueue()

        for transaction in pending_rows:
            transaction_queue.enqueue(transaction)

        pending_transactions = transaction_queue.display()
        queue_size = transaction_queue.size()

        # ======================================
        # COMPLETED REQUEST HISTORY
        # ======================================

        if session["role"] == "admin":

            request_history = connection.execute("""
                SELECT
                    pending_transactions.queue_id,
                    pending_transactions.product_id,
                    pending_transactions.transaction_type,
                    pending_transactions.quantity,
                    pending_transactions.user_id,
                    pending_transactions.queued_at,
                    pending_transactions.status,
                    pending_transactions.approved_by,
                    pending_transactions.approved_at,
                    pending_transactions.rejection_reason,
                    products.product_name,
                    requester.username,
                    admin.username AS admin_username
                FROM pending_transactions
                JOIN products
                    ON pending_transactions.product_id = products.product_id
                JOIN users AS requester
                    ON pending_transactions.user_id = requester.user_id
                LEFT JOIN users AS admin
                    ON pending_transactions.approved_by = admin.user_id
                WHERE pending_transactions.status IN ('Approved', 'Rejected')
                ORDER BY pending_transactions.queue_id DESC
            """).fetchall()

        else:

            request_history = connection.execute("""
                SELECT
                    pending_transactions.queue_id,
                    pending_transactions.product_id,
                    pending_transactions.transaction_type,
                    pending_transactions.quantity,
                    pending_transactions.user_id,
                    pending_transactions.queued_at,
                    pending_transactions.status,
                    pending_transactions.approved_by,
                    pending_transactions.approved_at,
                    pending_transactions.rejection_reason,
                    products.product_name,
                    requester.username,
                    admin.username AS admin_username
                FROM pending_transactions
                JOIN products
                    ON pending_transactions.product_id = products.product_id
                JOIN users AS requester
                    ON pending_transactions.user_id = requester.user_id
                LEFT JOIN users AS admin
                    ON pending_transactions.approved_by = admin.user_id
                WHERE pending_transactions.user_id = ?
                  AND pending_transactions.status IN ('Approved', 'Rejected')
                ORDER BY pending_transactions.queue_id DESC
            """, (session["user_id"],)).fetchall()

    finally:
        connection.close()

    return render_template(
        "stock_transactions.html",
        products=products_list,
        pending_transactions=pending_transactions,
        queue_size=queue_size,
        request_history=request_history,
        role=session["role"]
    )


# ==========================================
# ADMIN - APPROVE OR REJECT REQUEST
# ==========================================

@app.route("/process-queue/<int:queue_id>", methods=["POST"])
@admin_required
def process_queue(queue_id):

    action = request.form.get("action", "").strip()
    rejection_reason = request.form.get("rejection_reason", "").strip()

    if action not in ["approve", "reject"]:

        flash("Invalid request action.", "error")
        return redirect(url_for("stock_transactions"))

    connection = get_db_connection()

    try:

        connection.execute("BEGIN")

        pending = connection.execute("""
            SELECT *
            FROM pending_transactions
            WHERE queue_id = ?
            FOR UPDATE
        """, (queue_id,)).fetchone()

        if pending is None:

            connection.rollback()
            flash("Request not found.", "error")
            return redirect(url_for("stock_transactions"))

        if pending["status"] != "Pending":

            connection.rollback()
            flash("This request has already been handled.", "error")
            return redirect(url_for("stock_transactions"))

        # ======================================
        # REJECT REQUEST
        # ======================================

        if action == "reject":

            connection.execute("""
                UPDATE pending_transactions
                SET status = 'Rejected',
                    approved_by = ?,
                    approved_at = CURRENT_TIMESTAMP,
                    rejection_reason = ?
                WHERE queue_id = ?
            """, (
                session["user_id"],
                rejection_reason or "Rejected by Admin",
                queue_id
            ))

            connection.commit()

            flash("Stock request rejected successfully.", "success")

            return redirect(url_for("stock_transactions"))

        # ======================================
        # APPROVE REQUEST
        # ======================================

        product = connection.execute("""
            SELECT product_id, product_name, quantity
            FROM products
            WHERE product_id = ?
              AND is_deleted = FALSE
            FOR UPDATE
        """, (pending["product_id"],)).fetchone()

        if product is None:

            connection.rollback()
            flash(
                "This product has been deleted. The request cannot be approved.",
                "error"
            )
            return redirect(url_for("stock_transactions"))

        quantity = pending["quantity"]
        transaction_type = pending["transaction_type"]

        if transaction_type == "Stock In":

            connection.execute("""
                UPDATE products
                SET quantity = quantity + ?
                WHERE product_id = ?
            """, (quantity, pending["product_id"]))

        elif transaction_type == "Stock Out":

            if product["quantity"] < quantity:

                connection.rollback()

                flash(
                    f"Cannot approve this Stock Out request. "
                    f"{product['product_name']} has only "
                    f"{product['quantity']} units available, "
                    f"but {quantity} units were requested.",
                    "error"
                )

                return redirect(url_for("stock_transactions"))

            connection.execute("""
                UPDATE products
                SET quantity = quantity - ?
                WHERE product_id = ?
            """, (quantity, pending["product_id"]))

        else:

            connection.rollback()
            flash("Invalid transaction type.", "error")
            return redirect(url_for("stock_transactions"))

        connection.execute("""
            INSERT INTO transactions (
                product_id,
                transaction_type,
                quantity,
                user_id
            )
            VALUES (?, ?, ?, ?)
        """, (
            pending["product_id"],
            transaction_type,
            quantity,
            pending["user_id"]
        ))

        connection.execute("""
            UPDATE pending_transactions
            SET status = 'Approved',
                approved_by = ?,
                approved_at = CURRENT_TIMESTAMP,
                rejection_reason = NULL
            WHERE queue_id = ?
        """, (
            session["user_id"],
            queue_id
        ))

        connection.commit()

        flash(
            f"Request approved! {quantity} units of "
            f"{product['product_name']} have been processed.",
            "success"
        )

    except Exception:

        connection.rollback()

        flash(
            "An error occurred while handling the request. "
            "No changes were saved.",
            "error"
        )

    finally:
        connection.close()

    return redirect(url_for("stock_transactions"))


# ==========================================
# TRANSACTION HISTORY - LIFO STACK
# ==========================================

@app.route("/transactions")
@login_required
def transaction_history():

    search = request.args.get("search", "").strip()

    connection = get_db_connection()

    try:

        # Admin sees all transactions.
        # Staff sees only their own transactions.
        if session["role"] == "admin":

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

        else:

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
                WHERE transactions.user_id = ?
                  AND (
                        products.product_name LIKE ?
                        OR CAST(transactions.transaction_id AS TEXT) LIKE ?
                  )
                ORDER BY transactions.transaction_id ASC
            """, (
                session["user_id"],
                f"%{search}%",
                f"%{search}%"
            )).fetchall()

    finally:
        connection.close()

    transaction_stack = TransactionStack()

    for transaction in transactions:
        transaction_stack.push(transaction)

    recent_transactions = transaction_stack.display()

    return render_template(
        "transactions.html",
        transactions=recent_transactions,
        search=search
    )


# ==========================================
# INVENTORY REPORT - CSV EXPORT
# ADMIN AND STAFF
# ==========================================

@app.route("/reports/export")
@login_required
def export_inventory_report():

    connection = get_db_connection()

    try:

        products = connection.execute("""
            SELECT
                product_id,
                product_name,
                category,
                price,
                quantity,
                reorder_level
            FROM products
            WHERE is_deleted = FALSE
              AND quantity > 0
            ORDER BY product_id ASC
        """).fetchall()

        if session["role"] == "admin":

            transactions = connection.execute("""
                SELECT
                    transactions.transaction_id,
                    products.product_name,
                    transactions.transaction_type,
                    transactions.quantity,
                    transactions.transaction_date,
                    users.username
                FROM transactions
                JOIN products
                    ON transactions.product_id = products.product_id
                JOIN users
                    ON transactions.user_id = users.user_id
                ORDER BY transactions.transaction_id DESC
            """).fetchall()

        else:

            transactions = connection.execute("""
                SELECT
                    transactions.transaction_id,
                    products.product_name,
                    transactions.transaction_type,
                    transactions.quantity,
                    transactions.transaction_date,
                    users.username
                FROM transactions
                JOIN products
                    ON transactions.product_id = products.product_id
                JOIN users
                    ON transactions.user_id = users.user_id
                WHERE transactions.user_id = ?
                ORDER BY transactions.transaction_id DESC
            """, (session["user_id"],)).fetchall()

    finally:
        connection.close()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["INVENTORY REPORT"])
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

    for product in products:

        status = (
            "Low Stock"
            if product["quantity"] <= product["reorder_level"]
            else "Available"
        )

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

    writer.writerow([])
    writer.writerow(["TRANSACTION HISTORY"])
    writer.writerow([
        "Transaction ID",
        "Product Name",
        "Transaction Type",
        "Quantity",
        "Transaction Date",
        "Recorded By"
    ])

    for transaction in transactions:

        writer.writerow([
            transaction["transaction_id"],
            transaction["product_name"],
            transaction["transaction_type"],
            transaction["quantity"],
            transaction["transaction_date"],
            transaction["username"]
        ])

    filename = (
        "StockWise_Admin_Report.csv"
        if session["role"] == "admin"
        else "StockWise_Staff_Report.csv"
    )

    response = make_response("\ufeff" + output.getvalue())

    response.headers["Content-Disposition"] = (
        f"attachment; filename={filename}"
    )

    response.headers["Content-Type"] = "text/csv; charset=utf-8"

    return response


# ==========================================
# PRINTABLE INVENTORY REPORT
# ADMIN AND STAFF
# ==========================================

@app.route("/reports")
@login_required
def inventory_report():

    connection = get_db_connection()

    try:

        # Current inventory excludes deleted and zero-stock products.
        products = connection.execute("""
            SELECT
                products.*,
                suppliers.supplier_name
            FROM products
            LEFT JOIN suppliers
                ON products.supplier_id = suppliers.supplier_id
            WHERE products.is_deleted = FALSE
              AND products.quantity > 0
            ORDER BY products.product_id ASC
        """).fetchall()

        # Historical transactions include deleted products.
        if session["role"] == "admin":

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
                ORDER BY transactions.transaction_id DESC
            """).fetchall()

        else:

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
                WHERE transactions.user_id = ?
                ORDER BY transactions.transaction_id DESC
            """, (session["user_id"],)).fetchall()

        total_products = len(products)

        total_stock = sum(
            product["quantity"] for product in products
        )

        inventory_value = sum(
            product["price"] * product["quantity"]
            for product in products
        )

    finally:
        connection.close()

    return render_template(
        "inventory_report.html",
        products=products,
        transactions=transactions,
        total_products=total_products,
        total_stock=total_stock,
        inventory_value=inventory_value,
        role=session["role"],
        username=session["username"],
        generated_date=datetime.now().strftime(
            "%B %d, %Y %I:%M %p"
        )
    )


# ==========================================
# LOW STOCK
# ==========================================

@app.route("/low-stock")
@login_required
def low_stock():

    connection = get_db_connection()

    try:

        products = connection.execute("""
            SELECT *
            FROM products
            WHERE is_deleted = FALSE
              AND quantity > 0
              AND quantity <= reorder_level
            ORDER BY quantity ASC
        """).fetchall()

    finally:
        connection.close()

    return render_template(
        "low_stock.html",
        products=products
    )


# ==========================================
# SUPPLIER MANAGEMENT - VIEW
# ==========================================

@app.route("/suppliers")
@login_required
def suppliers():

    connection = get_db_connection()

    try:

        supplier_list = connection.execute("""
            SELECT
                suppliers.*,
                COUNT(products.product_id) AS product_count
            FROM suppliers
            LEFT JOIN products
                ON suppliers.supplier_id = products.supplier_id
               AND products.is_deleted = FALSE
            GROUP BY suppliers.supplier_id
            ORDER BY suppliers.supplier_name ASC
        """).fetchall()

    finally:
        connection.close()

    return render_template(
        "suppliers.html",
        suppliers=supplier_list
    )


# ==========================================
# ADD SUPPLIER - ADMIN ONLY
# ==========================================

@app.route("/suppliers/add", methods=["GET", "POST"])
@admin_required
def add_supplier():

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

        try:

            existing_supplier = connection.execute("""
                SELECT supplier_id
                FROM suppliers
                WHERE LOWER(TRIM(supplier_name)) = LOWER(TRIM(?))
            """, (supplier_name,)).fetchone()

            if existing_supplier:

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

        except Exception:

            connection.rollback()
            flash("Unable to add supplier. Please try again.", "error")
            return redirect(url_for("add_supplier"))

        finally:
            connection.close()

        flash("Supplier added successfully!", "success")
        return redirect(url_for("suppliers"))

    return render_template(
        "add_supplier.html",
        supplier=None
    )


# ==========================================
# EDIT SUPPLIER - ADMIN ONLY
# ==========================================

@app.route(
    "/suppliers/edit/<int:supplier_id>",
    methods=["GET", "POST"]
)
@admin_required
def edit_supplier(supplier_id):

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

        duplicate = connection.execute("""
            SELECT supplier_id
            FROM suppliers
            WHERE LOWER(TRIM(supplier_name)) = LOWER(TRIM(?))
              AND supplier_id != ?
        """, (supplier_name, supplier_id)).fetchone()

        if duplicate:

            connection.close()
            flash("Another supplier already uses that name.", "error")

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


# ==========================================
# DELETE SUPPLIER - ADMIN ONLY
# ==========================================

@app.route(
    "/suppliers/delete/<int:supplier_id>",
    methods=["POST"]
)
@admin_required
def delete_supplier(supplier_id):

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


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":
    app.run(debug=True)
