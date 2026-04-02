"""
Folio & Co. — Bookstore Backend
Flask + SQLite REST API

Run:  python app.py
API:  http://localhost:5000
"""

import sqlite3
import hashlib
import os
import json
from datetime import datetime, date
from functools import wraps
from flask import Flask, request, jsonify, g, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder="static", static_url_path="")
CORS(app)

# ──────────────────────────────────────────────
#  CONFIG
# ──────────────────────────────────────────────
DATABASE = "bookstore.db"
TAX_RATE = 0.0825
SECRET    = "change-me-in-production"   # used for simple session tokens


# ──────────────────────────────────────────────
#  DATABASE HELPERS
# ──────────────────────────────────────────────
def get_db():
    """Return a per-request database connection."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row          # rows behave like dicts
        db.execute("PRAGMA foreign_keys = ON")
    return db


@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rv  = cur.fetchall()
    return (rv[0] if rv else None) if one else rv


def execute(sql, args=()):
    db  = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def row_to_dict(row):
    return dict(row) if row else None


# ──────────────────────────────────────────────
#  SCHEMA & SEED DATA
# ──────────────────────────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT    NOT NULL,
    email     TEXT    NOT NULL UNIQUE,
    password  TEXT    NOT NULL,          -- sha256 hex
    role      TEXT    NOT NULL DEFAULT 'customer',
    joined    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS books (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL,
    author     TEXT    NOT NULL,
    genre      TEXT    NOT NULL,
    price      REAL    NOT NULL,
    qty        INTEGER NOT NULL DEFAULT 0,
    emoji      TEXT    NOT NULL DEFAULT '📖',
    color      TEXT    NOT NULL DEFAULT '#2d4a3e',
    sale       INTEGER NOT NULL DEFAULT 0,   -- boolean
    sale_price REAL
);

CREATE TABLE IF NOT EXISTS discounts (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    code   TEXT    NOT NULL UNIQUE,
    type   TEXT    NOT NULL,   -- 'percent' | 'fixed'
    value  REAL    NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    customer_name TEXT    NOT NULL,
    date          TEXT    NOT NULL,
    total         REAL    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'Processing'
);

CREATE TABLE IF NOT EXISTS order_items (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    title    TEXT    NOT NULL,
    qty      INTEGER NOT NULL,
    price    REAL    NOT NULL
);
"""

SEED_BOOKS = [
    ("The Midnight Library",    "Matt Haig",             "Fiction",    16.99, 42, "🌙", "#1a3a5c", 0, None),
    ("Atomic Habits",           "James Clear",           "Self-Help",  18.00, 30, "⚛️", "#2d4a3e", 0, None),
    ("Dune",                    "Frank Herbert",         "Sci-Fi",     14.99, 18, "🏜️", "#8b6914", 1, 10.99),
    ("The Name of the Wind",    "Patrick Rothfuss",      "Fantasy",    15.99, 12, "🎶", "#4a2d6b", 0, None),
    ("Gone Girl",               "Gillian Flynn",         "Mystery",    13.99,  0, "🔪", "#5c1a1a", 0, None),
    ("Sapiens",                 "Yuval Noah Harari",     "History",    19.99, 25, "🦴", "#3d3d2d", 1, 14.99),
    ("The Great Gatsby",        "F. Scott Fitzgerald",   "Classic",     9.99, 55, "🥂", "#1a4a3a", 0, None),
    ("Educated",                "Tara Westover",         "Memoir",     17.50,  8, "📚", "#4a3d2d", 0, None),
    ("Project Hail Mary",       "Andy Weir",             "Sci-Fi",     16.00, 20, "🚀", "#1a2a4a", 0, None),
    ("Normal People",           "Sally Rooney",          "Fiction",    14.50, 33, "💬", "#4a2d4a", 1, 11.99),
    ("The Alchemist",           "Paulo Coelho",          "Fiction",    12.99, 60, "✨", "#5c4a14", 0, None),
    ("Thinking Fast and Slow",  "Daniel Kahneman",       "Psychology", 20.00, 14, "🧠", "#2d3d4a", 0, None),
]

SEED_DISCOUNTS = [
    ("WELCOME10", "percent", 10, 1),
    ("SAVE5",     "fixed",    5, 1),
    ("SUMMER25",  "percent", 25, 0),
]


def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def init_db():
    """Create tables and insert seed data if the DB is empty."""
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    db.commit()

    # Only seed if tables are empty
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute(
            "INSERT INTO users (name, email, password, role, joined) VALUES (?,?,?,?,?)",
            ("Admin User", "admin@folio.com", hash_pw("admin123"), "admin", "2024-01-15"),
        )
        db.execute(
            "INSERT INTO users (name, email, password, role, joined) VALUES (?,?,?,?,?)",
            ("Jane Reader", "jane@example.com", hash_pw("pass123"), "customer", "2025-03-10"),
        )
        db.execute(
            "INSERT INTO users (name, email, password, role, joined) VALUES (?,?,?,?,?)",
            ("Bob Books", "bob@example.com", hash_pw("pass123"), "customer", "2025-06-22"),
        )

    if db.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO books (title, author, genre, price, qty, emoji, color, sale, sale_price) VALUES (?,?,?,?,?,?,?,?,?)",
            SEED_BOOKS,
        )

    if db.execute("SELECT COUNT(*) FROM discounts").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO discounts (code, type, value, active) VALUES (?,?,?,?)",
            SEED_DISCOUNTS,
        )

    # Seed a couple of sample orders
    if db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
        oid1 = db.execute(
            "INSERT INTO orders (user_id, customer_name, date, total, status) VALUES (?,?,?,?,?)",
            (2, "Jane Reader", "2025-11-01", 43.77, "Delivered"),
        ).lastrowid
        db.executemany(
            "INSERT INTO order_items (order_id, title, qty, price) VALUES (?,?,?,?)",
            [(oid1, "Dune", 1, 10.99), (oid1, "Sapiens", 2, 14.99)],
        )
        oid2 = db.execute(
            "INSERT INTO orders (user_id, customer_name, date, total, status) VALUES (?,?,?,?,?)",
            (3, "Bob Books", "2025-12-14", 14.06, "Shipped"),
        ).lastrowid
        db.execute(
            "INSERT INTO order_items (order_id, title, qty, price) VALUES (?,?,?,?)",
            (oid2, "The Alchemist", 1, 12.99),
        )

    db.commit()
    db.close()
    print("✅  Database ready:", DATABASE)


# ──────────────────────────────────────────────
#  AUTH HELPERS  (simple token = user_id:hash)
# ──────────────────────────────────────────────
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
        row = query("SELECT * FROM users WHERE id = ?", (int(uid),), one=True)
        return row_to_dict(row)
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
        if user["role"] != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return f(*args, **kwargs, current_user=user)
    return decorated


# ──────────────────────────────────────────────
#  UTILITY
# ──────────────────────────────────────────────
def book_row(row) -> dict:
    d = row_to_dict(row)
    d["sale"] = bool(d["sale"])
    return d


def effective_price(book: dict) -> float:
    return book["sale_price"] if book["sale"] and book["sale_price"] else book["price"]


# ══════════════════════════════════════════════
#  ROUTES — AUTH
# ══════════════════════════════════════════════
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json()
    name  = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password") or ""

    if not name or not email or not pw:
        return jsonify({"error": "All fields required"}), 400
    if len(pw) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
    if query("SELECT id FROM users WHERE email = ?", (email,), one=True):
        return jsonify({"error": "Email already registered"}), 409

    uid = execute(
        "INSERT INTO users (name, email, password, role, joined) VALUES (?,?,?,?,?)",
        (name, email, hash_pw(pw), "customer", date.today().isoformat()),
    )
    user = row_to_dict(query("SELECT * FROM users WHERE id = ?", (uid,), one=True))
    return jsonify({"token": make_token(uid), "user": _safe_user(user)}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data  = request.get_json()
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password") or ""
    user  = row_to_dict(query(
        "SELECT * FROM users WHERE email = ? AND password = ?",
        (email, hash_pw(pw)), one=True,
    ))
    if not user:
        return jsonify({"error": "Invalid email or password"}), 401
    return jsonify({"token": make_token(user["id"]), "user": _safe_user(user)})


@app.route("/api/auth/me", methods=["GET"])
@login_required
def me(current_user):
    return jsonify({"user": _safe_user(current_user)})


def _safe_user(u: dict) -> dict:
    return {k: v for k, v in u.items() if k != "password"}


# ══════════════════════════════════════════════
#  ROUTES — BOOKS  (public read, admin write)
# ══════════════════════════════════════════════
@app.route("/api/books", methods=["GET"])
def get_books():
    q         = request.args.get("q", "").lower()
    genre     = request.args.get("genre", "")
    sort      = request.args.get("sort", "")

    rows  = query("SELECT * FROM books")
    books = [book_row(r) for r in rows]

    if q:
        books = [b for b in books if q in b["title"].lower() or q in b["author"].lower() or q in b["genre"].lower()]
    if genre and genre != "all":
        books = [b for b in books if b["genre"] == genre]

    if sort == "price_asc":
        books.sort(key=lambda b: effective_price(b))
    elif sort == "price_desc":
        books.sort(key=lambda b: effective_price(b), reverse=True)
    elif sort == "title":
        books.sort(key=lambda b: b["title"].lower())
    elif sort == "availability":
        books.sort(key=lambda b: b["qty"], reverse=True)

    return jsonify(books)


@app.route("/api/books/genres", methods=["GET"])
def get_genres():
    rows   = query("SELECT DISTINCT genre FROM books ORDER BY genre")
    genres = [r["genre"] for r in rows]
    return jsonify(genres)


@app.route("/api/books/<int:book_id>", methods=["GET"])
def get_book(book_id):
    row = query("SELECT * FROM books WHERE id = ?", (book_id,), one=True)
    if not row:
        return jsonify({"error": "Book not found"}), 404
    return jsonify(book_row(row))


@app.route("/api/books", methods=["POST"])
@admin_required
def create_book(current_user):
    d = request.get_json()
    if not d.get("title") or not d.get("author"):
        return jsonify({"error": "Title and author required"}), 400
    bid = execute(
        "INSERT INTO books (title, author, genre, price, qty, emoji, color, sale, sale_price) VALUES (?,?,?,?,?,?,?,?,?)",
        (d["title"], d["author"], d.get("genre",""), float(d.get("price",0)),
         int(d.get("qty",0)), d.get("emoji","📖"), d.get("color","#2d4a3e"),
         1 if d.get("sale") else 0, d.get("sale_price")),
    )
    return jsonify(book_row(query("SELECT * FROM books WHERE id=?", (bid,), one=True))), 201


@app.route("/api/books/<int:book_id>", methods=["PUT"])
@admin_required
def update_book(book_id, current_user):
    row = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not row:
        return jsonify({"error": "Book not found"}), 404
    d = request.get_json()
    execute(
        """UPDATE books SET title=?, author=?, genre=?, price=?, qty=?,
           emoji=?, color=?, sale=?, sale_price=? WHERE id=?""",
        (d.get("title", row["title"]), d.get("author", row["author"]),
         d.get("genre", row["genre"]), float(d.get("price", row["price"])),
         int(d.get("qty", row["qty"])), d.get("emoji", row["emoji"]),
         d.get("color", row["color"]), 1 if d.get("sale") else 0,
         d.get("sale_price"), book_id),
    )
    return jsonify(book_row(query("SELECT * FROM books WHERE id=?", (book_id,), one=True)))


@app.route("/api/books/<int:book_id>", methods=["DELETE"])
@admin_required
def delete_book(book_id, current_user):
    if not query("SELECT id FROM books WHERE id=?", (book_id,), one=True):
        return jsonify({"error": "Book not found"}), 404
    execute("DELETE FROM books WHERE id=?", (book_id,))
    return jsonify({"message": "Book deleted"})


# ══════════════════════════════════════════════
#  ROUTES — DISCOUNTS
# ══════════════════════════════════════════════
@app.route("/api/discounts/validate", methods=["POST"])
def validate_discount():
    code = (request.get_json().get("code") or "").strip().upper()
    row  = query("SELECT * FROM discounts WHERE code=? AND active=1", (code,), one=True)
    if not row:
        return jsonify({"error": "Invalid or inactive code"}), 404
    return jsonify(row_to_dict(row))


@app.route("/api/discounts", methods=["GET"])
@admin_required
def get_discounts(current_user):
    return jsonify([row_to_dict(r) for r in query("SELECT * FROM discounts")])


@app.route("/api/discounts", methods=["POST"])
@admin_required
def create_discount(current_user):
    d    = request.get_json()
    code = (d.get("code") or "").strip().upper()
    if not code:
        return jsonify({"error": "Code required"}), 400
    if query("SELECT id FROM discounts WHERE code=?", (code,), one=True):
        return jsonify({"error": "Code already exists"}), 409
    did = execute(
        "INSERT INTO discounts (code, type, value, active) VALUES (?,?,?,?)",
        (code, d.get("type","percent"), float(d.get("value",0)), 1 if d.get("active", True) else 0),
    )
    return jsonify(row_to_dict(query("SELECT * FROM discounts WHERE id=?", (did,), one=True))), 201


@app.route("/api/discounts/<int:did>", methods=["PUT"])
@admin_required
def update_discount(did, current_user):
    row = query("SELECT * FROM discounts WHERE id=?", (did,), one=True)
    if not row:
        return jsonify({"error": "Not found"}), 404
    d = request.get_json()
    execute(
        "UPDATE discounts SET code=?, type=?, value=?, active=? WHERE id=?",
        ((d.get("code") or row["code"]).upper(), d.get("type", row["type"]),
         float(d.get("value", row["value"])), 1 if d.get("active") else 0, did),
    )
    return jsonify(row_to_dict(query("SELECT * FROM discounts WHERE id=?", (did,), one=True)))


@app.route("/api/discounts/<int:did>", methods=["DELETE"])
@admin_required
def delete_discount(did, current_user):
    if not query("SELECT id FROM discounts WHERE id=?", (did,), one=True):
        return jsonify({"error": "Not found"}), 404
    execute("DELETE FROM discounts WHERE id=?", (did,))
    return jsonify({"message": "Deleted"})


# ══════════════════════════════════════════════
#  ROUTES — ORDERS
# ══════════════════════════════════════════════
@app.route("/api/orders", methods=["POST"])
@login_required
def place_order(current_user):
    data  = request.get_json()
    items = data.get("items", [])   # [{book_id, qty}, ...]
    discount_code = (data.get("discount_code") or "").strip().upper()

    if not items:
        return jsonify({"error": "Cart is empty"}), 400

    # Validate stock & build line items
    line_items = []
    subtotal   = 0.0
    db         = get_db()

    for item in items:
        book = row_to_dict(query("SELECT * FROM books WHERE id=?", (item["book_id"],), one=True))
        if not book:
            return jsonify({"error": f"Book id {item['book_id']} not found"}), 404
        book["sale"] = bool(book["sale"])
        qty = int(item["qty"])
        if qty > book["qty"]:
            return jsonify({"error": f"Not enough stock for '{book['title']}'"}), 400
        ep = effective_price(book)
        line_items.append({"title": book["title"], "qty": qty, "price": ep, "book_id": book["id"]})
        subtotal += ep * qty

    # Apply discount
    discount_amt = 0.0
    if discount_code:
        disc = row_to_dict(query("SELECT * FROM discounts WHERE code=? AND active=1", (discount_code,), one=True))
        if disc:
            if disc["type"] == "percent":
                discount_amt = subtotal * (disc["value"] / 100)
            else:
                discount_amt = min(disc["value"], subtotal)

    taxable = max(0, subtotal - discount_amt)
    tax     = round(taxable * TAX_RATE, 2)
    total   = round(taxable + tax, 2)

    # Persist order
    oid = execute(
        "INSERT INTO orders (user_id, customer_name, date, total, status) VALUES (?,?,?,?,?)",
        (current_user["id"], current_user["name"], date.today().isoformat(), total, "Processing"),
    )
    for li in line_items:
        execute(
            "INSERT INTO order_items (order_id, title, qty, price) VALUES (?,?,?,?)",
            (oid, li["title"], li["qty"], li["price"]),
        )
        # Decrement stock
        execute("UPDATE books SET qty = qty - ? WHERE id=?", (li["qty"], li["book_id"]))

    order = _full_order(oid)
    return jsonify(order), 201


@app.route("/api/orders", methods=["GET"])
@admin_required
def get_orders(current_user):
    sort  = request.args.get("sort", "date_desc")
    rows  = query("SELECT * FROM orders")
    orders = [_full_order(r["id"]) for r in rows]

    if sort == "date_desc":  orders.sort(key=lambda o: o["date"], reverse=True)
    elif sort == "date_asc": orders.sort(key=lambda o: o["date"])
    elif sort == "customer": orders.sort(key=lambda o: o["customer_name"].lower())
    elif sort == "amount_desc": orders.sort(key=lambda o: o["total"], reverse=True)
    elif sort == "amount_asc":  orders.sort(key=lambda o: o["total"])

    return jsonify(orders)


@app.route("/api/orders/mine", methods=["GET"])
@login_required
def my_orders(current_user):
    rows = query("SELECT * FROM orders WHERE user_id=? ORDER BY date DESC", (current_user["id"],))
    return jsonify([_full_order(r["id"]) for r in rows])


def _full_order(order_id: int) -> dict:
    order = row_to_dict(query("SELECT * FROM orders WHERE id=?", (order_id,), one=True))
    items = [row_to_dict(r) for r in query("SELECT * FROM order_items WHERE order_id=?", (order_id,))]
    order["items"] = items
    return order


# ══════════════════════════════════════════════
#  ROUTES — USERS (admin)
# ══════════════════════════════════════════════
@app.route("/api/users", methods=["GET"])
@admin_required
def get_users(current_user):
    return jsonify([_safe_user(row_to_dict(r)) for r in query("SELECT * FROM users")])


@app.route("/api/users/<int:uid>", methods=["DELETE"])
@admin_required
def delete_user(uid, current_user):
    row = query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not row:
        return jsonify({"error": "User not found"}), 404
    if row["role"] == "admin":
        return jsonify({"error": "Cannot delete admin"}), 403
    execute("DELETE FROM users WHERE id=?", (uid,))
    return jsonify({"message": "User deleted"})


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
    init_db()
    print("\n🔖  Folio & Co. Bookstore")
    print("   API  →  http://localhost:5000/api")
    print("   App  →  http://localhost:5000\n")
    app.run(debug=True, port=5000)
