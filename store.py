"""Database schema, transactions, and Phase III demonstration fixtures."""
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATABASE = Path(os.environ.get("MUNCH_DB", Path(__file__).with_name("mutant_munch.sqlite3")))
CATALOG = json.loads(Path(__file__).with_name("menu.json").read_text(encoding="utf-8"))
CATEGORIES = ("dish", "drink")
MENU_ASSETS = [{"image": item["image"], "name": item["name"]} for item in CATALOG]
MENU_ASSETS.append({"image": "/static/logo.jpg", "name": "Mutant Munch logo"})
MENU_IMAGE_PATHS = {asset["image"] for asset in MENU_ASSETS}
ROLES = ("customer", "kitchen", "delivery", "manager", "administrator")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL, name TEXT NOT NULL, address TEXT NOT NULL,
 password TEXT NOT NULL, role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS menu (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL, price INTEGER NOT NULL CHECK(price>0),
 ingredients TEXT NOT NULL, allergens TEXT NOT NULL, image TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1,
 category TEXT NOT NULL DEFAULT 'dish'
);
CREATE TABLE IF NOT EXISTS coupons (
 code TEXT PRIMARY KEY, percent INTEGER NOT NULL CHECK(percent BETWEEN 1 AND 100),
 expires TEXT NOT NULL, active INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cart (
 user_id INTEGER REFERENCES users(id), item_id INTEGER REFERENCES menu(id),
 qty INTEGER NOT NULL CHECK(qty BETWEEN 1 AND 99), PRIMARY KEY(user_id,item_id)
);
CREATE TABLE IF NOT EXISTS orders (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 request_key TEXT NOT NULL, address TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Received',
 coupon TEXT, subtotal INTEGER NOT NULL, discount INTEGER NOT NULL, total INTEGER NOT NULL,
 created INTEGER NOT NULL, revision INTEGER NOT NULL DEFAULT 0, UNIQUE(user_id,request_key)
);
CREATE TABLE IF NOT EXISTS order_items (
 order_id INTEGER REFERENCES orders(id), item_id INTEGER REFERENCES menu(id),
 name TEXT NOT NULL, qty INTEGER NOT NULL, price INTEGER NOT NULL, PRIMARY KEY(order_id,item_id)
);
CREATE TABLE IF NOT EXISTS payments (
 order_id INTEGER PRIMARY KEY REFERENCES orders(id), method TEXT NOT NULL,
 status TEXT NOT NULL, token TEXT, cash INTEGER, change_due INTEGER, collected INTEGER
);
CREATE TABLE IF NOT EXISTS tickets (
 order_id INTEGER PRIMARY KEY REFERENCES orders(id), accepted INTEGER, completed INTEGER
);
CREATE TABLE IF NOT EXISTS deliveries (
 order_id INTEGER PRIMARY KEY REFERENCES orders(id), driver_id INTEGER REFERENCES users(id),
 eta INTEGER NOT NULL, latitude REAL, longitude REAL, updated INTEGER
);
CREATE TABLE IF NOT EXISTS checkouts (
 token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id), request_key TEXT NOT NULL,
 snapshot TEXT NOT NULL, expires INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Pending',
 order_id INTEGER REFERENCES orders(id), UNIQUE(user_id,request_key)
);
CREATE TABLE IF NOT EXISTS reviews (
 order_id INTEGER REFERENCES orders(id), item_id INTEGER REFERENCES menu(id),
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT NOT NULL,
 PRIMARY KEY(order_id,item_id)
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, occurred INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
 event TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY);
CREATE INDEX IF NOT EXISTS orders_customer ON orders(user_id,id);
CREATE INDEX IF NOT EXISTS deliveries_driver ON deliveries(driver_id,order_id);
"""

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"{salt}:{digest}"

@contextmanager
def transaction(write=False):
    db = sqlite3.connect(DATABASE, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()

def initialize(demo):
    with sqlite3.connect(DATABASE) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
    with transaction(write=True) as db:
        if db.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone():
            install_catalog(db)
            return
        if not demo:
            raise RuntimeError("Initialize this coursework build with python app.py --demo.")
        accounts = [
            ("70123456", "Lara Haddad", "Hamra Street, Bldg 12, Beirut", "Munch#2026", "customer"),
            ("71654321", "Omar Khalil", "Sassine Square, Bldg 4, Achrafieh", "Beast!789", "customer"),
            ("chef.rami", "Rami", "", "Kitchen#01", "kitchen"),
            ("driver.sami", "Sami", "", "Deliver#01", "delivery"),
            ("manager.nour", "Nour", "", "Manage#01", "manager"),
            ("admin.hadi", "Hadi", "", "Admin#01", "administrator"),
        ]
        db.executemany("INSERT INTO users(login,name,address,password,role) VALUES (?,?,?,?,?)",
                       [(login,name,address,hash_password(password),role) for login,name,address,password,role in accounts])
        db.executemany("INSERT INTO coupons VALUES (?,?,?,?)", [
            ("MUTANT10",10,"2026-12-31",1),("EXPIRED5",5,"2026-10-01",1),("OLDBEAST",15,"2027-12-31",0)])
        db.execute("INSERT INTO settings VALUES ('initialized')")
        install_catalog(db)


def install_catalog(db):
    if db.execute("SELECT 1 FROM settings WHERE key='original-menu-v1'").fetchone():
        return
    if "category" not in {column["name"] for column in db.execute("PRAGMA table_info(menu)")}:
        db.execute("ALTER TABLE menu ADD COLUMN category TEXT NOT NULL DEFAULT 'dish'")

    # Preserve order references and prices already recorded in order_items.
    retired = ("Kraken Ink Burger", "Lava Claw Wings", "Radioactive Slime Shake", "Cyclops Eye Pizza")
    for item_id, name in enumerate(retired, 3):
        db.execute("""UPDATE menu SET available=0, category='archived' WHERE id=? AND name=?""",
                   (item_id, name))
    db.execute("UPDATE menu SET image='/static/logo.jpg' WHERE image GLOB '/static/dish-?.jpg'")

    original_ids = {"Swamp Beast Spaghetti": 1, "Toxic Elixir": 2}
    for item in CATALOG:
        existing = original_ids.get(item["name"])
        values = tuple(item[key] for key in ("name", "description", "price", "ingredients", "allergens", "image", "category"))
        updated = db.execute("""UPDATE menu SET name=?,description=?,price=?,ingredients=?,allergens=?,image=?,category=?
                                WHERE id=? AND name=?""", (*values, existing, item["name"]))
        if not updated.rowcount:
            db.execute("""INSERT INTO menu(name,description,price,ingredients,allergens,image,category)
                          VALUES (?,?,?,?,?,?,?)""", values)
    db.execute("INSERT INTO settings VALUES ('original-menu-v1')")
