"""Delivery assignment and tracking. All writes share the order transaction."""
import math
import time

def assign(db, order_id):
    driver = db.execute("""
        SELECT u.id FROM users u WHERE u.active=1 AND u.role='delivery'
        ORDER BY (SELECT count(*) FROM deliveries d JOIN orders o ON o.id=d.order_id
                  WHERE d.driver_id=u.id AND o.status IN ('Preparing','Out for delivery')), u.id LIMIT 1
    """).fetchone()
    if driver is None:
        raise ValueError("An active driver is required to complete the ticket.")
    db.execute("UPDATE deliveries SET driver_id=?, eta=? WHERE order_id=?",
               (driver["id"], int(time.time()) + 1200, order_id))

def location(db, order_id, latitude, longitude):
    lat, lon = float(latitude), float(longitude)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Enter valid GPS coordinates.")
    # Street addresses are not geocoded in this build. Use the demo service-area
    # reference point and an approximate speed to refresh the estimate.
    distance = math.hypot((lat-33.895)*111, (lon-35.482)*92)
    now = int(time.time())
    db.execute("UPDATE deliveries SET latitude=?,longitude=?,updated=?,eta=? WHERE order_id=?",
               (lat,lon,now,now + max(180, round(distance/20*3600)),order_id))
