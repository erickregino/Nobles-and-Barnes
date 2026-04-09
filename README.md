# 📚 Nobles & Barnes — Bookstore

A full-stack bookstore web app with a Python/Flask REST API backend and SQLite database.

---

## Project Structure

```
bookstore/
├── app.py              ← Flask backend (edit this!)
├── requirements.txt    ← Python dependencies
├── bookstore.db        ← SQLite DB (auto-created on first run)
└── static/
    └── index.html      ← Frontend (served by Flask)
```

---

## Setup & Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the server
python app.py

# 3. Open your browser
#    http://localhost:5000
```

The database is created automatically on first run with seed data.

---

## Demo Accounts

| Role     | Email               | Password   |
|----------|---------------------|------------|
| Admin    | admin@folio.com     | admin123   |
| Customer | jane@example.com    | pass123    |
| Customer | bob@example.com     | pass123    |

---

## REST API Reference

All endpoints return JSON. Protected endpoints require:
```
Authorization: Bearer <token>
```
Tokens are returned by `/api/auth/login` and `/api/auth/register`.

---

### Auth

| Method | Endpoint              | Auth     | Description        |
|--------|-----------------------|----------|--------------------|
| POST   | `/api/auth/register`  | None     | Create account     |
| POST   | `/api/auth/login`     | None     | Sign in            |
| GET    | `/api/auth/me`        | Required | Get current user   |

**POST /api/auth/register**
```json
{ "name": "Jane", "email": "jane@example.com", "password": "secret123" }
```

**POST /api/auth/login**
```json
{ "email": "jane@example.com", "password": "secret123" }
```

---

### Books

| Method | Endpoint            | Auth  | Description               |
|--------|---------------------|-------|---------------------------|
| GET    | `/api/books`        | None  | List all books (filterable)|
| GET    | `/api/books/genres` | None  | List all genres            |
| GET    | `/api/books/<id>`   | None  | Get single book            |
| POST   | `/api/books`        | Admin | Create book                |
| PUT    | `/api/books/<id>`   | Admin | Update book                |
| DELETE | `/api/books/<id>`   | Admin | Delete book                |

**GET /api/books** — Query params:
- `q` — search string (title, author, genre)
- `genre` — filter by genre
- `sort` — `price_asc`, `price_desc`, `title`, `availability`

**POST/PUT /api/books** body:
```json
{
  "title": "Dune",
  "author": "Frank Herbert",
  "genre": "Sci-Fi",
  "price": 14.99,
  "qty": 20,
  "emoji": "🏜️",
  "color": "#8b6914",
  "sale": true,
  "sale_price": 10.99
}
```

---

### Discounts

| Method | Endpoint                      | Auth  | Description         |
|--------|-------------------------------|-------|---------------------|
| POST   | `/api/discounts/validate`     | None  | Check a code        |
| GET    | `/api/discounts`              | Admin | List all codes      |
| POST   | `/api/discounts`              | Admin | Create code         |
| PUT    | `/api/discounts/<id>`         | Admin | Update code         |
| DELETE | `/api/discounts/<id>`         | Admin | Delete code         |

**POST /api/discounts/validate**
```json
{ "code": "WELCOME10" }
```

**POST /api/discounts** body:
```json
{ "code": "FLASH30", "type": "percent", "value": 30, "active": true }
```
Types: `"percent"` or `"fixed"`

---

### Orders

| Method | Endpoint           | Auth     | Description              |
|--------|--------------------|----------|--------------------------|
| POST   | `/api/orders`      | Required | Place an order           |
| GET    | `/api/orders`      | Admin    | List all orders          |
| GET    | `/api/orders/mine` | Required | Current user's orders    |

**POST /api/orders** body:
```json
{
  "items": [
    { "book_id": 3, "qty": 1 },
    { "book_id": 7, "qty": 2 }
  ],
  "discount_code": "WELCOME10"
}
```

**GET /api/orders** — Query params:
- `sort` — `date_desc`, `date_asc`, `customer`, `amount_desc`, `amount_asc`

---

### Users (Admin only)

| Method | Endpoint          | Auth  | Description     |
|--------|-------------------|-------|-----------------|
| GET    | `/api/users`      | Admin | List all users  |
| DELETE | `/api/users/<id>` | Admin | Delete user     |

---

## Customizing

The backend is plain Python — easy to extend. Common things you might want to change:

**Change the tax rate** (line ~15 in app.py):
```python
TAX_RATE = 0.0825   # ← change this
```

**Change the secret key** (line ~18):
```python
SECRET = "my-super-secret-key"
```

**Add a new field to books** — update the `SCHEMA`, add it to the `INSERT`/`UPDATE` queries
in `create_book()` and `update_book()`, and re-create your DB.

**Use a different database** — swap `sqlite3` for `psycopg2` (PostgreSQL) or `pymysql` (MySQL).
The query/execute helper functions at the top of `app.py` are your abstraction layer.

**Reset the database** — just delete `bookstore.db` and restart. It will be re-seeded.
