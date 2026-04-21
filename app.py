"""
Folio & Co. — Bookstore Backend
Flask + MySQL REST API

Setup:
  1. Open MySQL Workbench and run folio_bookstore.sql  (creates DB + all seed data)
  2. Fill in your MySQL credentials in the DB_CONFIG block below
  3. pip install -r requirements.txt
  4. python app.py
  5. Open http://localhost:5000
"""

import MySQLConnection
import hashlib
import os
import decimal
import time
from datetime import date, datetime
from functools import wraps

import mysql.connector
from mysql.connector import pooling
from flask import Flask, request, jsonify, g, send_from_directory
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from werkzeug.utils import secure_filename
from logger_config import setup_logger

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp', 'gif'}
RESOURCES_DIR = os.path.join(os.path.dirname(__file__), "resources")


class MySQLJSONProvider(DefaultJSONProvider):
    """Handle MySQL types that standard JSON can't serialize."""
    def default(self, obj):
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        return super().default(obj)


app = Flask(__name__, static_folder="static", static_url_path="")
app.json_provider_class = MySQLJSONProvider
app.json = MySQLJSONProvider(app)
CORS(app)

# Initialize Logger
logger = setup_logger()

login_attempts = {}

# ──────────────────────────────────────────────
#  CONFIG  ← edit these to match your MySQL setup
# ──────────────────────────────────────────────
DB_CONFIG = MySQLConnection.DB_CONFIG

TAX_RATE = 0.0825
SECRET   = MySQLConnection.SECRET_KEY  # used to sign session tokens

# Connection pool — reuses connections instead of opening a new one per request
_pool = None

def get_pool():
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="folio_pool",
            pool_size=5,
            **DB_CONFIG,
        )
    return _pool


# ──────────────────────────────────────────────
#  DATABASE HELPERS
# ──────────────────────────────────────────────
def get_db():
    """Return a per-request MySQL connection from the pool."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = get_pool().get_connection()
    return db


@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    """Run a SELECT and return rows as dicts."""
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    # Sanitize any bytes values that couldn't decode (e.g. broken emoji from dump)
    clean = []
    for row in rows:
        clean_row = {}
        for k, v in row.items():
            if isinstance(v, (bytes, bytearray)):
                try:
                    clean_row[k] = v.decode("utf-8")
                except Exception:
                    clean_row[k] = v.decode("latin-1", errors="replace")
            else:
                clean_row[k] = v
        clean.append(clean_row)
    return (clean[0] if clean else None) if one else clean


def execute(sql, args=()):
    """Run an INSERT / UPDATE / DELETE and return lastrowid."""
    db  = get_db()
    cur = db.cursor()
    cur.execute(sql, args)
    db.commit()
    lid = cur.lastrowid
    cur.close()
    logger.critical(f"Command Execution: {sql}, {args}") 
    return lid


# ──────────────────────────────────────────────
#  AUTH HELPERS
# ──────────────────────────────────────────────
def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def make_token(user_id: int) -> str:
    sig = hashlib.sha256(f"{user_id}{SECRET}".encode()).hexdigest()[:16]
    return f"{user_id}:{sig}"


def verify_token(token: str):
    """Return user dict or None."""
    if not token:
        return None
    try:
        uid, sig = token.split(":", 1)
        expected = hashlib.sha256(f"{uid}{SECRET}".encode()).hexdigest()[:16]
        if sig != expected:
            return None
        return query("SELECT * FROM users WHERE user_id = %s", (int(uid),), one=True)
    except Exception:
        return None


def get_current_user():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    return verify_token(token)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        return f(*args, **kwargs, current_user=user)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user["user_role"] != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return f(*args, **kwargs, current_user=user)
    return decorated


# ──────────────────────────────────────────────
#  UTILITY
# ──────────────────────────────────────────────
def safe_user(u: dict) -> dict:
    """Strip password before sending to client."""
    return {k: v for k, v in u.items() if k != "user_password"}


def effective_price(book: dict) -> float:
    return float(book["book_sale_price"]) if book["book_sale"] and book["book_sale_price"] else float(book["book_price"])


# ══════════════════════════════════════════════
#  ROUTES — AUTH
# ══════════════════════════════════════════════
@app.route("/api/auth/register", methods=["POST"])
def register():
    data  = request.get_json()
    name  = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password") or ""

    if not name or not email or not pw:
        return jsonify({"error": "All fields required"}), 400
    if len(pw) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
    if query("SELECT user_id FROM users WHERE user_email = %s", (email,), one=True):
        return jsonify({"error": "Email already registered"}), 409

    uid = execute(
        "INSERT INTO users (user_name, user_email, user_password, user_role, user_joined) VALUES (%s, %s, %s, %s, %s)",
        (name, email, hash_pw(pw), "customer", date.today().isoformat()),
    )
    user = query("SELECT * FROM users WHERE user_id = %s", (uid,), one=True)
    return jsonify({"token": make_token(uid), "user": safe_user(user)}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    ip = request.remote_addr
    if ip not in login_attempts:
        login_attempts[ip] = {"count": 0, "last_attempt": time.time()}
        
    record = login_attempts[ip]
    if time.time() - record["last_attempt"] > 30:
        record["count"] = 0
        
    if record["count"] >= 5:
        return jsonify({"error": "Too many requests"}), 429
    
    data  = request.get_json()
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password") or ""
    user  = query(
        "SELECT * FROM users WHERE user_email = %s AND user_password = %s",
        (email, hash_pw(pw)), one=True,
    )
    if not user:
        record["count"] += 1
        record["last_attempt"] = time.time()
        return jsonify({"error": "Invalid email or password"}), 401
        
    login_attempts[ip] = {"count": 0, "last_attempt": time.time()}
    return jsonify({"token": make_token(user["user_id"]), "user": safe_user(user)})


@app.route("/api/auth/me", methods=["GET"])
@login_required
def me(current_user):
    return jsonify({"user": safe_user(current_user)})


# ══════════════════════════════════════════════
#  ROUTES — BOOKS
# ══════════════════════════════════════════════
@app.route("/api/books", methods=["GET"])
def get_books():
    q     = request.args.get("q", "").strip()
    genre = request.args.get("genre", "").strip()
    sort  = request.args.get("sort", "")

    # Use a computed column so we can sort by effective (sale) price
    sql  = """
        SELECT *,
               IF(book_sale = 1 AND book_sale_price IS NOT NULL, book_sale_price, book_price) AS effective_price
        FROM books WHERE 1=1
    """
    args = []

    if q:
        sql  += " AND (book_title LIKE %s OR book_author LIKE %s OR book_genre LIKE %s)"
        like  = f"%{q}%"
        args += [like, like, like]
    if genre and genre != "all":
        sql  += " AND book_genre = %s"
        args.append(genre)

    sort_map = {
        "price_asc":    "effective_price ASC",
        "price_desc":   "effective_price DESC",
        "title":        "book_title ASC",
        "availability": "book_qty DESC",
        "qty_asc":      "book_qty ASC"
    }
    if sort in sort_map:
        sql += f" ORDER BY {sort_map[sort]}"

    rows = query(sql, args)
    for r in rows:
        r.pop("effective_price", None)
        r["book_sale"] = bool(r["book_sale"])
    return jsonify(rows)


@app.route("/api/books/genres", methods=["GET"])
def get_genres():
    rows = query("SELECT DISTINCT book_genre FROM books ORDER BY book_genre")
    return jsonify([r["book_genre"] for r in rows])


@app.route("/api/books/<int:book_id>", methods=["GET"])
def get_book(book_id):
    row = query("SELECT * FROM books WHERE book_id = %s", (book_id,), one=True)
    if not row:
        return jsonify({"error": "Book not found"}), 404
    row["book_sale"] = bool(row["book_sale"])
    return jsonify(row)


@app.route("/api/books", methods=["POST"])
@admin_required
def create_book(current_user):
    d = request.get_json()
    if not d.get("title") or not d.get("author"):
        return jsonify({"error": "Title and author required"}), 400
    bid = execute(
        "INSERT INTO books (book_title, book_author, book_genre, book_price, book_qty, book_emoji, book_color, book_sale, book_sale_price) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (d["title"], d["author"], d.get("genre", ""), float(d.get("price", 0)),
         int(d.get("qty", 0)), d.get("emoji", "📖"), d.get("color", "#2d4a3e"),
         1 if d.get("sale") else 0, d.get("sale_price") or None),
    )
    row = query("SELECT * FROM books WHERE book_id = %s", (bid,), one=True)
    row["book_sale"] = bool(row["book_sale"])
    return jsonify(row), 201


@app.route("/api/books/<int:book_id>", methods=["PUT"])
@admin_required
def update_book(book_id, current_user):
    row = query("SELECT * FROM books WHERE book_id = %s", (book_id,), one=True)
    if not row:
        return jsonify({"error": "Book not found"}), 404
    d = request.get_json()
    execute(
        """UPDATE books SET book_title=%s, book_author=%s, book_genre=%s, book_price=%s,
           book_qty=%s, book_emoji=%s, book_color=%s, book_sale=%s, book_sale_price=%s WHERE book_id=%s""",
        (d.get("title",      row["book_title"]),
         d.get("author",     row["book_author"]),
         d.get("genre",      row["book_genre"]),
         float(d.get("price", row["book_price"])),
         int(d.get("qty",    row["book_qty"])),
         d.get("emoji",      row["book_emoji"]),
         d.get("color",      row["book_color"]),
         1 if d.get("sale") else 0,
         d.get("sale_price") or None,
         book_id),
    )
    updated = query("SELECT * FROM books WHERE book_id = %s", (book_id,), one=True)
    updated["book_sale"] = bool(updated["book_sale"])
    return jsonify(updated)


@app.route("/api/books/<int:book_id>", methods=["DELETE"])
@admin_required
def delete_book(book_id, current_user):
    if not query("SELECT book_id FROM books WHERE book_id = %s", (book_id,), one=True):
        return jsonify({"error": "Book not found"}), 404
    execute("DELETE FROM books WHERE book_id = %s", (book_id,))
    return jsonify({"message": "Book deleted"})


@app.route("/api/books/<int:book_id>/image", methods=["POST"])
@admin_required
def upload_book_image(book_id, current_user):
    """Upload a cover image for a book — saves to resources/<book_title>.<ext>"""
    book = query("SELECT book_title FROM books WHERE book_id = %s", (book_id,), one=True)
    if not book:
        return jsonify({"error": "Book not found"}), 404

    if "image" not in request.files:
        return jsonify({"error": "No image file provided"}), 400

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": f"File type not allowed. Use: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    # Remove any existing cover images for this book (all extensions) before saving new one
    title = book["book_title"]
    safe_title = title.replace("<", "").replace(">", "").replace(":", "").replace('"', "") \
                      .replace("/", "").replace("\\", "").replace("|", "").replace("?", "") \
                      .replace("*", "").strip()
    for old_ext in ALLOWED_EXTENSIONS:
        old_path = os.path.join(RESOURCES_DIR, f"{safe_title}.{old_ext}")
        if os.path.exists(old_path):
            os.remove(old_path)

    # Save the new image named after the book title
    os.makedirs(RESOURCES_DIR, exist_ok=True)
    save_path = os.path.join(RESOURCES_DIR, f"{safe_title}.{ext}")
    file.save(save_path)

    return jsonify({"message": "Image uploaded", "filename": f"{safe_title}.{ext}"}), 201


# ══════════════════════════════════════════════
#  ROUTES — DISCOUNTS
# ══════════════════════════════════════════════
@app.route("/api/discounts/validate", methods=["POST"])
def validate_discount():
    code = (request.get_json().get("code") or "").strip().upper()
    row  = query("SELECT * FROM discounts WHERE discount_code = %s AND discount_active = 1", (code,), one=True)
    if not row:
        return jsonify({"error": "Invalid or inactive code"}), 404
    return jsonify(row)


@app.route("/api/discounts", methods=["GET"])
@admin_required
def get_discounts(current_user):
    return jsonify(query("SELECT * FROM discounts"))


@app.route("/api/discounts", methods=["POST"])
@admin_required
def create_discount(current_user):
    d    = request.get_json()
    code = (d.get("code") or "").strip().upper()
    if not code:
        return jsonify({"error": "Code required"}), 400
    if query("SELECT discount_id FROM discounts WHERE discount_code = %s", (code,), one=True):
        return jsonify({"error": "Code already exists"}), 409
    did = execute(
        "INSERT INTO discounts (discount_code, discount_type, discount_value, discount_active) VALUES (%s, %s, %s, %s)",
        (code, d.get("type", "percent"), float(d.get("value", 0)),
         1 if d.get("active", True) else 0),
    )
    return jsonify(query("SELECT * FROM discounts WHERE discount_id = %s", (did,), one=True)), 201


@app.route("/api/discounts/<int:did>", methods=["PUT"])
@admin_required
def update_discount(did, current_user):
    row = query("SELECT * FROM discounts WHERE discount_id = %s", (did,), one=True)
    if not row:
        return jsonify({"error": "Not found"}), 404
    d = request.get_json()
    execute(
        "UPDATE discounts SET discount_code=%s, discount_type=%s, discount_value=%s, discount_active=%s WHERE discount_id=%s",
        ((d.get("code") or row["discount_code"]).upper(),
         d.get("type",  row["discount_type"]),
         float(d.get("value", row["discount_value"])),
         1 if d.get("active") else 0,
         did),
    )
    return jsonify(query("SELECT * FROM discounts WHERE discount_id = %s", (did,), one=True))


@app.route("/api/discounts/<int:did>", methods=["DELETE"])
@admin_required
def delete_discount(did, current_user):
    if not query("SELECT discount_id FROM discounts WHERE discount_id = %s", (did,), one=True):
        return jsonify({"error": "Not found"}), 404
    execute("DELETE FROM discounts WHERE discount_id = %s", (did,))
    return jsonify({"message": "Deleted"})


# ══════════════════════════════════════════════
#  ROUTES — ORDERS
# ══════════════════════════════════════════════
@app.route("/api/orders", methods=["POST"])
@login_required
def place_order(current_user):
    data          = request.get_json()
    items         = data.get("items", [])
    discount_code = (data.get("discount_code") or "").strip().upper()

    if not items:
        return jsonify({"error": "Cart is empty"}), 400

    line_items = []
    subtotal   = 0.0

    for item in items:
        book = query("SELECT * FROM books WHERE book_id = %s", (item["book_id"],), one=True)
        if not book:
            return jsonify({"error": f"Book id {item['book_id']} not found"}), 404
        book["book_sale"] = bool(book["book_sale"])
        qty = int(item["qty"])
        if qty > book["book_qty"]:
            return jsonify({"error": f"Not enough stock for '{book['book_title']}'"}), 400
        ep = effective_price(book)
        line_items.append({"title": book["book_title"], "qty": qty, "price": ep, "book_id": book["book_id"]})
        subtotal += ep * qty

    # Apply discount
    discount_amt = 0.0
    if discount_code:
        disc = query("SELECT * FROM discounts WHERE discount_code = %s AND discount_active = 1", (discount_code,), one=True)
        if disc:
            discount_value = float(disc["discount_value"])
            if disc["discount_type"] == "percent":
                discount_amt = subtotal * (discount_value / 100.0)
            else:
                discount_amt = min(discount_value, subtotal)
                
    taxable = max(0, subtotal - discount_amt)
    tax     = round(taxable * TAX_RATE, 2)
    total   = round(taxable + tax, 2)

    oid = execute(
        "INSERT INTO orders (user_id, customer_name, order_date, order_total, order_status) VALUES (%s,%s,%s,%s,%s)",
        (current_user["user_id"], current_user["user_name"], date.today().isoformat(), total, "Processing"),
    )
    for li in line_items:
        execute(
            "INSERT INTO order_items (order_id, order_item_title, order_item_qty, order_item_price) VALUES (%s,%s,%s,%s)",
            (oid, li["title"], li["qty"], li["price"]),
        )
        execute("UPDATE books SET book_qty = book_qty - %s WHERE book_id = %s", (li["qty"], li["book_id"]))

    return jsonify(full_order(oid)), 201


@app.route("/api/orders", methods=["GET"])
@admin_required
def get_orders(current_user):
    sort     = request.args.get("sort", "date_desc")
    sort_map = {
        "date_desc":   "order_date DESC",
        "date_asc":    "order_date ASC",
        "customer":    "customer_name ASC",
        "amount_desc": "order_total DESC",
        "amount_asc":  "order_total ASC",
    }
    order_by = sort_map.get(sort, "order_date DESC")
    rows = query(f"SELECT * FROM orders ORDER BY {order_by}")
    return jsonify([full_order(r["order_id"]) for r in rows])


@app.route("/api/orders/mine", methods=["GET"])
@login_required
def my_orders(current_user):
    rows = query(
        "SELECT * FROM orders WHERE user_id = %s ORDER BY order_date DESC",
        (current_user["user_id"],),
    )
    return jsonify([full_order(r["order_id"]) for r in rows])


def full_order(order_id: int) -> dict:
    order = query("SELECT * FROM orders WHERE order_id = %s", (order_id,), one=True)
    items = query("SELECT * FROM order_items WHERE order_id = %s", (order_id,))
    order["items"] = items
    return order


# ══════════════════════════════════════════════
#  ROUTES — USERS
# ══════════════════════════════════════════════
@app.route("/api/users", methods=["GET"])
@admin_required
def get_users(current_user):
    return jsonify([safe_user(u) for u in query("SELECT * FROM users")])


@app.route("/api/users/<int:uid>", methods=["DELETE"])
@admin_required
def delete_user(uid, current_user):
    row = query("SELECT * FROM users WHERE user_id = %s", (uid,), one=True)
    if not row:
        return jsonify({"error": "User not found"}), 404
    if row["user_role"] == "admin":
        return jsonify({"error": "Cannot delete admin"}), 403
    execute("DELETE FROM order_items WHERE order_id IN (SELECT order_id FROM orders WHERE user_id = %s)", (uid,))
    execute("DELETE FROM orders WHERE user_id = %s;", (uid,))
    execute("DELETE FROM users WHERE user_id = %s", (uid,))
    return jsonify({"message": "User deleted"})

@app.route("/api/users/<int:uid>", methods=["PUT"])
@admin_required
def update_user(uid, current_user):
    user = query("SELECT * FROM users WHERE user_id = %s", (uid,), one=True)
    if not user:
        return jsonify({"error": "User not found"}), 404

    data = request.get_json()

    name  = (data.get("name")  or user["user_name"]).strip()
    email = (data.get("email") or user["user_email"]).strip().lower()
    role  = data.get("role") or user["user_role"]

    # 🔒 Basic validation
    if not name or not email:
        return jsonify({"error": "Name and email required"}), 400

    # 🔒 Prevent duplicate emails
    existing = query(
        "SELECT user_id FROM users WHERE user_email = %s AND user_id != %s",
        (email, uid),
        one=True
    )
    if existing:
        return jsonify({"error": "Email already in use"}), 409

    # 🔒 Prevent removing last admin (optional but smart)
    if user["user_role"] == "admin" and role != "admin":
        admin_count = query(
            "SELECT COUNT(*) as count FROM users WHERE user_role = 'admin'",
            one=True
        )["count"]
        if admin_count <= 1:
            return jsonify({"error": "Cannot remove last admin"}), 403

    execute(
        """
        UPDATE users
        SET user_name = %s,
            user_email = %s,
            user_role = %s
        WHERE user_id = %s
        """,
        (name, email, role, uid)
    )

    updated = query("SELECT * FROM users WHERE user_id = %s", (uid,), one=True)
    return jsonify(safe_user(updated))

# ══════════════════════════════════════════════
#  SERVE RESOURCES (book cover images)
# ══════════════════════════════════════════════
@app.route("/resources/<path:filename>")
def serve_resource(filename):
    resources_path = os.path.join(os.path.dirname(__file__), "resources")
    return send_from_directory(resources_path, filename)


# ══════════════════════════════════════════════
#  SERVE FRONTEND
# ══════════════════════════════════════════════
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    static_path = os.path.join(app.static_folder, path)
    if path and os.path.exists(static_path):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")


# ══════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════
if __name__ == "__main__":
    print("\n🔖  Folio & Co. Bookstore")
    print("   Make sure MySQL is running and folio_bookstore.sql has been imported.")
    print("   API  →  http://localhost:5000/api")
    print("   App  →  http://localhost:5000\n")
    app.run(debug=True, port=5000)
