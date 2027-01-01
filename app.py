import os
import re
from contextlib import contextmanager
from decimal import Decimal
from functools import wraps

import mysql.connector
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from mysql.connector import Error as MySQLError, pooling
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

IS_VERCEL = os.getenv("VERCEL") == "1"

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or os.urandom(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(os.getenv("SESSION_COOKIE_SECURE") == "1") or IS_VERCEL,
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "foodiehub"),
    "charset": "utf8mb4",
}

if os.getenv("DB_SSL_CA"):
    DB_CONFIG["ssl_ca"] = os.getenv("DB_SSL_CA")
    DB_CONFIG["ssl_verify_cert"] = True
elif os.getenv("DB_SSL") == "1":
    DB_CONFIG["ssl_disabled"] = False
    DB_CONFIG["ssl_verify_cert"] = False

_pool = None
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_PAYMENTS = {"Cash", "UPI (demo)"}
VALID_STATUSES = {"Placed", "Preparing", "Out for delivery", "Delivered", "Cancelled"}
SORT_CLAUSES = {
    "distance": "km ASC",
    "rating": "COALESCE(rating, 0) DESC, rating_count DESC, km ASC",
    "time": "h.delivery_mins ASC, km ASC",
}


def get_pool():
    global _pool
    if _pool is None:
        default_size = "1" if IS_VERCEL else "5"
        _pool = pooling.MySQLConnectionPool(
            pool_name="foodiehub_pool",
            pool_size=int(os.getenv("DB_POOL_SIZE", default_size)),
            pool_reset_session=True,
            **DB_CONFIG,
        )
    return _pool


@contextmanager
def get_conn():
    conn = get_pool().get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query(sql, args=(), fetch_one=False):
    with get_conn() as conn:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, args)
            if cur.with_rows:
                return cur.fetchone() if fetch_one else cur.fetchall()
            return cur.lastrowid
        finally:
            cur.close()


def fail(msg, code=400):
    return jsonify(error=msg), code


def get_json():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def parse_int(val, default=None, min_val=None, max_val=None):
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    if min_val is not None and n < min_val:
        return default
    if max_val is not None and n > max_val:
        return default
    return n


def parse_float(val, default=None, min_val=None, max_val=None):
    try:
        n = float(val)
    except (TypeError, ValueError):
        return default
    if min_val is not None and n < min_val:
        return default
    if max_val is not None and n > max_val:
        return default
    return n


def to_float(val):
    if isinstance(val, Decimal):
        return float(val)
    return float(val) if val is not None else None


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            return fail("Please log in first.", 401)
        return f(*args, **kwargs)

    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            return fail("Please log in first.", 401)
        if session.get("role") != "admin":
            return fail("Admin access required.", 403)
        return f(*args, **kwargs)

    return wrapper


@app.after_request
def add_security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


@app.errorhandler(404)
def not_found(err):
    if request.path.startswith("/api/"):
        return fail("Endpoint not found.", 404)
    return render_template("index.html"), 404


@app.errorhandler(405)
def method_not_allowed(err):
    if request.path.startswith("/api/"):
        return fail("Method not allowed.", 405)
    return err


@app.errorhandler(MySQLError)
def db_error(err):
    app.logger.error("Database error: %s", err)
    return fail("Database connection failed. Check MySQL and .env settings.", 503)


@app.errorhandler(Exception)
def unexpected_error(err):
    app.logger.exception("Unhandled error: %s", err)
    if request.path.startswith("/api/"):
        return fail("Something went wrong on the server.", 500)
    return "Internal server error", 500


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        query("SELECT 1 AS ok", fetch_one=True)
        return jsonify(ok=True, database="connected")
    except MySQLError as err:
        return jsonify(ok=False, database="error", error=str(err)), 503


@app.get("/api/me")
def me():
    if "uid" not in session:
        return jsonify(user=None)
    return jsonify(
        user={
            "id": session["uid"],
            "name": session.get("name"),
            "email": session.get("email"),
            "role": session.get("role", "customer"),
        }
    )


@app.post("/api/register")
def register():
    d = get_json()
    name = str(d.get("name", "")).strip()
    email = str(d.get("email", "")).strip().lower()
    pw = str(d.get("password", ""))

    if not name or len(name) > 80:
        return fail("Enter your name (up to 80 characters).")
    if not EMAIL_RE.match(email) or len(email) > 120:
        return fail("Enter a valid email address.")
    if len(pw) < 8 or len(pw) > 128:
        return fail("Password must be between 8 and 128 characters.")

    try:
        uid = query(
            "INSERT INTO users(name, email, password_hash, role) VALUES(%s, %s, %s, 'customer')",
            (name, email, generate_password_hash(pw)),
        )
    except mysql.connector.IntegrityError:
        return fail("That email already has an account. Log in instead.", 409)

    session.clear()
    session.update(uid=uid, name=name, email=email, role="customer")
    return jsonify(user={"id": uid, "name": name, "email": email, "role": "customer"}), 201


@app.post("/api/login")
def login():
    d = get_json()
    email = str(d.get("email", "")).strip().lower()
    pw = str(d.get("password", ""))
    if not email or not pw:
        return fail("Enter both email and password.")

    u = query("SELECT id, name, email, password_hash, role FROM users WHERE email=%s", (email,), fetch_one=True)
    if not u or not check_password_hash(u["password_hash"], pw):
        return fail("Wrong email or password.", 401)

    session.clear()
    session.update(uid=u["id"], name=u["name"], email=u["email"], role=u["role"])
    return jsonify(user={"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/hotels")
def hotels():
    lat = parse_float(request.args.get("lat"), 13.0604, -90, 90)
    lng = parse_float(request.args.get("lng"), 80.2496, -180, 180)
    radius = parse_float(request.args.get("radius"), 15.0, 1, 100)
    q = request.args.get("q", "").strip().lower()
    cuisine = request.args.get("cuisine", "").strip()
    sort_key = request.args.get("sort", "distance")
    veg_only = request.args.get("veg_only") in ("1", "true", "yes")
    order_sql = SORT_CLAUSES.get(sort_key, SORT_CLAUSES["distance"])

    sql = f"""
        SELECT
            h.id, h.name, h.area, h.cuisine, h.description,
            h.delivery_mins, h.delivery_fee, h.is_open, h.lat, h.lng,
            6371 * ACOS(
                GREATEST(-1, LEAST(1,
                    COS(RADIANS(%s)) * COS(RADIANS(h.lat)) * COS(RADIANS(h.lng) - RADIANS(%s))
                    + SIN(RADIANS(%s)) * SIN(RADIANS(h.lat))
                ))
            ) AS km,
            (SELECT ROUND(AVG(r.stars), 1) FROM ratings r WHERE r.hotel_id = h.id) AS rating,
            (SELECT COUNT(*) FROM ratings r WHERE r.hotel_id = h.id) AS rating_count,
            (SELECT MIN(m.price) FROM menu m WHERE m.hotel_id = h.id AND m.is_available = 1) AS min_price,
            (SELECT COUNT(*) FROM menu m WHERE m.hotel_id = h.id AND m.is_available = 1 AND m.is_veg = 1) AS veg_count
        FROM hotels h
        WHERE 1=1
    """
    args = [lat, lng, lat]

    if cuisine and cuisine.lower() != "all":
        sql += " AND LOWER(h.cuisine) = LOWER(%s)"
        args.append(cuisine)

    if q:
        like = f"%{q}%"
        sql += """ AND (
            LOWER(h.name) LIKE %s
            OR LOWER(h.area) LIKE %s
            OR LOWER(h.cuisine) LIKE %s
            OR EXISTS (
                SELECT 1 FROM menu m
                WHERE m.hotel_id = h.id AND m.is_available = 1 AND LOWER(m.item) LIKE %s
            )
        )"""
        args.extend([like, like, like, like])

    if veg_only:
        sql += " AND EXISTS (SELECT 1 FROM menu m WHERE m.hotel_id = h.id AND m.is_available = 1 AND m.is_veg = 1)"

    sql += f" HAVING km <= %s ORDER BY {order_sql}"
    args.append(radius)

    rows = query(sql, tuple(args))
    cuisines_rows = query("SELECT DISTINCT cuisine FROM hotels ORDER BY cuisine ASC")
    cuisines = [r["cuisine"] for r in cuisines_rows]

    for r in rows:
        r["km"] = round(float(r["km"]), 2)
        r["rating"] = to_float(r["rating"])
        r["rating_count"] = int(r["rating_count"] or 0)
        r["delivery_fee"] = to_float(r["delivery_fee"])
        r["min_price"] = to_float(r["min_price"])
        r["is_open"] = bool(r["is_open"])
        r["veg_count"] = int(r["veg_count"] or 0)

    return jsonify(hotels=rows, cuisines=cuisines, center={"lat": lat, "lng": lng, "radius": radius})


@app.get("/api/menu/<int:hid>")
def menu(hid):
    hotel = query(
        """SELECT h.id, h.name, h.area, h.cuisine, h.description, h.delivery_mins, h.delivery_fee, h.is_open,
                  (SELECT ROUND(AVG(r.stars), 1) FROM ratings r WHERE r.hotel_id = h.id) AS rating,
                  (SELECT COUNT(*) FROM ratings r WHERE r.hotel_id = h.id) AS rating_count
           FROM hotels h WHERE h.id = %s""",
        (hid,),
        fetch_one=True,
    )
    if not hotel:
        return fail("Kitchen not found.", 404)

    hotel["delivery_fee"] = to_float(hotel["delivery_fee"])
    hotel["rating"] = to_float(hotel["rating"])
    hotel["rating_count"] = int(hotel["rating_count"] or 0)
    hotel["is_open"] = bool(hotel["is_open"])

    items = query(
        """SELECT id, category, item, description, price, is_veg, is_available
           FROM menu WHERE hotel_id = %s AND is_available = 1
           ORDER BY category ASC, item ASC""",
        (hid,),
    )
    for i in items:
        i["price"] = to_float(i["price"])
        i["is_veg"] = bool(i["is_veg"])
        i["is_available"] = bool(i["is_available"])

    reviews = query(
        """SELECT u.name, r.stars, r.review, r.created
           FROM ratings r
           JOIN users u ON u.id = r.user_id
           WHERE r.hotel_id = %s
           ORDER BY r.created DESC
           LIMIT 5""",
        (hid,),
    )
    for rev in reviews:
        if rev["created"]:
            rev["created"] = rev["created"].isoformat()

    can_rate = False
    if "uid" in session:
        ord_row = query(
            "SELECT id FROM orders WHERE user_id = %s AND hotel_id = %s AND status != 'Cancelled' LIMIT 1",
            (session["uid"], hid),
            fetch_one=True,
        )
        can_rate = ord_row is not None

    return jsonify(hotel=hotel, items=items, reviews=reviews, can_rate=can_rate)


@app.post("/api/order")
@login_required
def order():
    d = get_json()
    hid = parse_int(d.get("hotel_id"), min_val=1)
    address = str(d.get("address", "")).strip()
    notes = str(d.get("notes", "")).strip()[:255]
    payment = str(d.get("payment", "")).strip()
    raw_items = d.get("items")

    if not hid:
        return fail("Choose a kitchen first.")
    if not address or len(address) > 255:
        return fail("Enter a delivery address (up to 255 characters).")
    if payment not in VALID_PAYMENTS:
        return fail("Choose a valid payment method.")
    if not isinstance(raw_items, dict) or not raw_items:
        return fail("Add at least one item to your cart.")

    # Parse quantities safely
    requested = {}
    for raw_id, raw_qty in raw_items.items():
        mid = parse_int(raw_id, min_val=1)
        qty = parse_int(raw_qty, min_val=1, max_val=20)
        if mid is not None and qty is not None:
            requested[mid] = qty

    if not requested:
        return fail("Add at least one valid item (quantity 1–20).")

    with get_conn() as conn:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, name, delivery_fee, is_open FROM hotels WHERE id = %s", (hid,))
            hotel = cur.fetchone()
            if not hotel:
                return fail("Kitchen not found.", 404)
            if not hotel["is_open"]:
                return fail("This kitchen is currently closed.")

            placeholders = ",".join(["%s"] * len(requested))
            cur.execute(
                f"SELECT id, item, price FROM menu WHERE hotel_id = %s AND is_available = 1 AND id IN ({placeholders})",
                (hid, *requested.keys()),
            )
            menu_rows = {r["id"]: r for r in cur.fetchall()}

            line_items = []
            subtotal = Decimal("0.00")
            for mid, qty in requested.items():
                row = menu_rows.get(mid)
                if not row:
                    continue
                price = Decimal(str(row["price"]))
                subtotal += price * qty
                line_items.append((mid, row["item"], qty, price))

            if not line_items:
                return fail("None of the selected items are available from this kitchen.")

            delivery_fee = Decimal(str(hotel["delivery_fee"]))
            total = subtotal + delivery_fee

            cur.execute(
                """INSERT INTO orders(user_id, hotel_id, subtotal, delivery_fee, total, address, notes, payment, status)
                   VALUES(%s, %s, %s, %s, %s, %s, %s, %s, 'Placed')""",
                (session["uid"], hid, subtotal, delivery_fee, total, address, notes, payment),
            )
            oid = cur.lastrowid

            cur.executemany(
                "INSERT INTO order_items(order_id, menu_id, item_name, qty, price) VALUES(%s, %s, %s, %s, %s)",
                [(oid, mid, name, qty, price) for mid, name, qty, price in line_items],
            )
        finally:
            cur.close()

    return jsonify(
        order_id=oid,
        hotel_name=hotel["name"],
        subtotal=float(subtotal),
        delivery_fee=float(delivery_fee),
        total=float(total),
        status="Placed",
    ), 201


@app.get("/api/orders")
@login_required
def my_orders():
    rows = query(
        """SELECT o.id, o.hotel_id, h.name AS hotel_name, h.area AS hotel_area,
                  o.subtotal, o.delivery_fee, o.total, o.address, o.notes, o.payment, o.status, o.created,
                  r.stars AS my_rating
           FROM orders o
           JOIN hotels h ON h.id = o.hotel_id
           LEFT JOIN ratings r ON r.user_id = o.user_id AND r.hotel_id = o.hotel_id
           WHERE o.user_id = %s
           ORDER BY o.created DESC
           LIMIT 50""",
        (session["uid"],),
    )

    if not rows:
        return jsonify(orders=[])

    order_ids = [r["id"] for r in rows]
    placeholders = ",".join(["%s"] * len(order_ids))
    item_rows = query(
        f"SELECT order_id, item_name, qty, price FROM order_items WHERE order_id IN ({placeholders})",
        tuple(order_ids),
    )
    items_by_order = {}
    for ir in item_rows:
        items_by_order.setdefault(ir["order_id"], []).append(
            {"item_name": ir["item_name"], "qty": int(ir["qty"]), "price": to_float(ir["price"])}
        )

    for r in rows:
        r["subtotal"] = to_float(r["subtotal"])
        r["delivery_fee"] = to_float(r["delivery_fee"])
        r["total"] = to_float(r["total"])
        r["my_rating"] = int(r["my_rating"]) if r["my_rating"] is not None else None
        r["created"] = r["created"].isoformat() if r["created"] else None
        r["items"] = items_by_order.get(r["id"], [])

    return jsonify(orders=rows)


@app.post("/api/orders/<int:oid>/cancel")
@login_required
def cancel_order(oid):
    row = query(
        "SELECT id, status FROM orders WHERE id = %s AND user_id = %s",
        (oid, session["uid"]),
        fetch_one=True,
    )
    if not row:
        return fail("Order not found.", 404)
    if row["status"] != "Placed":
        return fail("Only orders in 'Placed' status can be cancelled.")

    query("UPDATE orders SET status = 'Cancelled' WHERE id = %s AND user_id = %s", (oid, session["uid"]))
    return jsonify(ok=True, status="Cancelled")


@app.post("/api/rate")
@login_required
def rate():
    d = get_json()
    hid = parse_int(d.get("hotel_id"), min_val=1)
    stars = parse_int(d.get("stars"), min_val=1, max_val=5)
    review = str(d.get("review", "")).strip()[:255]

    if not hid or not stars:
        return fail("Select a kitchen and a rating between 1 and 5 stars.")

    ordered = query(
        "SELECT id FROM orders WHERE user_id = %s AND hotel_id = %s AND status != 'Cancelled' LIMIT 1",
        (session["uid"], hid),
        fetch_one=True,
    )
    if not ordered:
        return fail("Place an order from this kitchen before rating it.")

    query(
        """INSERT INTO ratings(user_id, hotel_id, stars, review)
           VALUES(%s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE stars = VALUES(stars), review = VALUES(review)""",
        (session["uid"], hid, stars, review),
    )
    return jsonify(ok=True)


# --- Admin Management Endpoints ---
@app.get("/api/admin/orders")
@admin_required
def admin_orders():
    rows = query(
        """SELECT o.id, o.total, o.status, o.payment, o.address, o.created,
                  u.name AS customer_name, u.email AS customer_email, h.name AS hotel_name
           FROM orders o
           JOIN users u ON u.id = o.user_id
           JOIN hotels h ON h.id = o.hotel_id
           ORDER BY o.created DESC
           LIMIT 50"""
    )
    for r in rows:
        r["total"] = to_float(r["total"])
        r["created"] = r["created"].isoformat() if r["created"] else None
    return jsonify(orders=rows, statuses=sorted(VALID_STATUSES))


@app.patch("/api/admin/orders/<int:oid>/status")
@admin_required
def admin_update_order(oid):
    d = get_json()
    status = str(d.get("status", "")).strip()
    if status not in VALID_STATUSES:
        return fail("Invalid order status.")
    existing = query("SELECT id FROM orders WHERE id = %s", (oid,), fetch_one=True)
    if not existing:
        return fail("Order not found.", 404)
    query("UPDATE orders SET status = %s WHERE id = %s", (status, oid))
    return jsonify(ok=True, status=status)


@app.post("/api/admin/hotels")
@admin_required
def admin_add_hotel():
    d = get_json()
    name = str(d.get("name", "")).strip()[:100]
    area = str(d.get("area", "")).strip()[:80]
    cuisine = str(d.get("cuisine", "South Indian")).strip()[:60] or "South Indian"
    description = str(d.get("description", "")).strip()[:255]
    delivery_mins = parse_int(d.get("delivery_mins"), 30, 5, 180)
    delivery_fee = parse_float(d.get("delivery_fee"), 25.0, 0, 500)
    lat = parse_float(d.get("lat"), None, -90, 90)
    lng = parse_float(d.get("lng"), None, -180, 180)

    if not name or not area or lat is None or lng is None:
        return fail("Provide name, area, and valid latitude/longitude.")

    hid = query(
        """INSERT INTO hotels(name, area, cuisine, description, delivery_mins, delivery_fee, lat, lng)
           VALUES(%s, %s, %s, %s, %s, %s, %s, %s)""",
        (name, area, cuisine, description, delivery_mins, delivery_fee, lat, lng),
    )
    return jsonify(id=hid, name=name), 201


@app.post("/api/admin/hotels/<int:hid>/menu")
@admin_required
def admin_add_menu_item(hid):
    d = get_json()
    hotel = query("SELECT id FROM hotels WHERE id = %s", (hid,), fetch_one=True)
    if not hotel:
        return fail("Kitchen not found.", 404)

    category = str(d.get("category", "Main")).strip()[:60] or "Main"
    item = str(d.get("item", "")).strip()[:100]
    description = str(d.get("description", "")).strip()[:200]
    price = parse_float(d.get("price"), None, 1, 10000)
    is_veg = 1 if d.get("is_veg", True) else 0

    if not item or price is None:
        return fail("Provide item name and a positive price.")

    mid = query(
        "INSERT INTO menu(hotel_id, category, item, description, price, is_veg) VALUES(%s, %s, %s, %s, %s, %s)",
        (hid, category, item, description, price, is_veg),
    )
    return jsonify(id=mid, item=item), 201


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=int(os.getenv("PORT", "5000")))
