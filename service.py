"""Mutant Munch application rules. Monetary amounts use integer cents."""
import datetime
import hashlib
import hmac
import json
import re
import secrets
import time

import delivery
from store import CATEGORIES, MENU_ASSETS, MENU_IMAGE_PATHS, ROLES, hash_password, transaction


class Problem(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def row(db, sql, args=()):
    result = db.execute(sql, args).fetchone()
    return dict(result) if result else None


def rows(db, sql, args=()):
    return [dict(result) for result in db.execute(sql, args)]


def now():
    return int(time.time())


def require(condition, message, status=400):
    if not condition:
        raise Problem(message, status)


def field(data, key, limit=200, optional=False):
    value = data.get(key, "")
    require(isinstance(value, str), f"{key.capitalize()} must be text.")
    value = value.strip()
    require((value or optional) and len(value) <= limit, f"Enter a valid {key}.")
    return value


def number(value, low, high, label):
    require(type(value) is int and low <= value <= high, f"Enter a valid {label}.")
    return value


def login_id(value):
    return re.sub(r"[ ()+-]", "", value) if re.fullmatch(r"[0-9 ()+-]+", value) else value.lower()


def session_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def audit(db, actor, action, target):
    db.execute("INSERT INTO audit(actor,action,target,occurred) VALUES (?,?,?,?)",
               (actor["login"], action, str(target), now()))


def notify(db, order_id, event):
    db.execute("INSERT INTO notifications(order_id,event,created) VALUES (?,?,?)", (order_id,event,now()))


def password_of(data, optional=False):
    password = field(data, "password", 128, optional)
    require((optional and not password) or len(password) >= 8, "Use at least 8 password characters.")
    return password


def cart_items(db, user_id):
    return rows(db, """SELECT m.id item_id,m.name,m.price,m.available,c.qty FROM cart c
                     JOIN menu m ON m.id=c.item_id WHERE c.user_id=? ORDER BY m.id""", (user_id,))


def quote(db, user, data, existing=None):
    items = cart_items(db, user["id"])
    if existing:
        desired = data.get("items")
        require(isinstance(desired, list) and 0 < len(desired) <= 100, "Choose items for the order.")
        original = {item["item_id"]: item for item in existing["items"]}
        seen = set()
        items = []
        for entry in desired:
            require(isinstance(entry, dict), "Choose valid items.")
            item_id = number(entry.get("item_id"), 1, 10**9, "menu item")
            qty = number(entry.get("qty"), 1, 99, "quantity")
            require(item_id not in seen, "Each menu item can appear once.")
            seen.add(item_id)
            item = row(db, "SELECT id item_id,name,price,available FROM menu WHERE id=?", (item_id,))
            require(item is not None and (item["available"] or
                    (item_id in original and qty <= original[item_id]["qty"])), "An item is unavailable.")
            snapshot = original.get(item_id, item)
            items.append({**item, "name":snapshot["name"], "price":snapshot["price"], "qty":qty})
    require(items, "Your cart is empty.")
    if not existing:
        require(all(item["available"] for item in items), "Remove unavailable items before checking out.")
    code = field(data, "coupon", 32, True).upper()
    coupon = row(db, "SELECT * FROM coupons WHERE code=?", (code,)) if code else None
    require(not code or (coupon and coupon["active"] and coupon["expires"] >= datetime.date.today().isoformat()),
            "This coupon is invalid, expired, or inactive.")
    subtotal = sum(item["qty"] * item["price"] for item in items)
    discount = (subtotal * coupon["percent"] + 50) // 100 if coupon else 0
    method = existing["method"] if existing else data.get("method", "cash")
    require(method in ("cash", "online"), "Choose a payment method.")
    total = subtotal - discount
    cash = data.get("cash")
    if method == "cash" and cash is not None:
        cash = number(cash, 0, 100_000_000, "cash amount")
        require(cash >= total, "The cash amount is below the order total.")
    return {"items": items, "coupon": code or None, "subtotal": subtotal,
            "discount": discount, "total": total, "method":method,
            "cash": cash if method == "cash" else None,
            "change_due": cash-total if method == "cash" and cash is not None else None,
            "address": field(data, "address", 300)}


def order_view(db, order_id):
    order = row(db, """SELECT o.*, p.method,p.status payment_status,p.cash,p.change_due,p.collected,
                     t.accepted,t.completed,d.driver_id,d.eta,d.latitude,d.longitude
                     FROM orders o JOIN payments p ON p.order_id=o.id JOIN tickets t ON t.order_id=o.id
                     JOIN deliveries d ON d.order_id=o.id WHERE o.id=?""", (order_id,))
    if order:
        order.pop("request_key")
        order["items"] = rows(db, """SELECT i.*,r.rating,r.comment FROM order_items i
            LEFT JOIN reviews r ON r.order_id=i.order_id AND r.item_id=i.item_id
            WHERE i.order_id=? ORDER BY i.item_id""", (order_id,))
        order["notifications"] = rows(db, "SELECT event,created FROM notifications WHERE order_id=? ORDER BY id", (order_id,))
    return order


def write_items(db, order_id, items):
    db.executemany("INSERT INTO order_items(order_id,item_id,name,qty,price) VALUES (?,?,?,?,?)",
                   [(order_id,i["item_id"],i["name"],i["qty"],i["price"]) for i in items])


def confirm(db, user_id, key, summary, token=None):
    old = row(db,"SELECT id FROM orders WHERE user_id=? AND request_key=?", (user_id,key))
    if old:
        return old["id"]
    order_id = db.execute("""INSERT INTO orders(user_id,request_key,address,coupon,subtotal,discount,total,created)
        VALUES (?,?,?,?,?,?,?,?)""", (user_id,key,summary["address"],summary["coupon"],summary["subtotal"],
                                     summary["discount"],summary["total"],now())).lastrowid
    write_items(db,order_id,summary["items"])
    db.execute("INSERT INTO payments(order_id,method,status,token,cash,change_due) VALUES (?,?,?,?,?,?)",
               (order_id,summary["method"],"Paid" if token else "Cash due",token,summary["cash"],summary["change_due"]))
    db.execute("INSERT INTO tickets(order_id) VALUES (?)",(order_id,))
    db.execute("INSERT INTO deliveries(order_id,eta) VALUES (?,?)",(order_id,now()+2400))
    for item in summary["items"]:
        db.execute("DELETE FROM cart WHERE user_id=? AND item_id=? AND qty=?",
                   (user_id,item["item_id"],item["qty"]))
    notify(db,order_id,"Order received")
    return order_id


def authenticate(db, token):
    if not token:
        return None
    return row(db,"""SELECT u.id,u.login,u.name,u.address,u.role FROM sessions s JOIN users u ON s.user_id=u.id
                  WHERE s.token=? AND s.expires>? AND u.active=1""",(session_key(token),now()))


def account(db, path, data, token):
    login = login_id(field(data,"login",64))
    if path == "/register":
        require(re.fullmatch(r"[0-9]{7,15}",login), "Enter a valid phone number.")
        require(not row(db,"SELECT id FROM users WHERE login=?",(login,)), "This phone number is already registered.",409)
        db.execute("INSERT INTO users(login,name,address,password,role) VALUES (?,?,?,?,'customer')",
                   (login,field(data,"name",100),field(data,"address",300),hash_password(password_of(data))))
    user = row(db,"SELECT * FROM users WHERE login=? AND active=1",(login,))
    supplied = field(data,"password",128)
    stored = user["password"] if user else "00000000000000000000000000000000:" + "0"*128
    computed = hash_password(supplied,stored.split(":",1)[0])
    require(user and hmac.compare_digest(computed,stored),"Invalid login or password.",401)
    if token:
        db.execute("DELETE FROM sessions WHERE token=?",(session_key(token),))
    new_token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions VALUES (?,?,?)",(session_key(new_token),user["id"],now()+43200))
    return {"role":user["role"],"_session":new_token}


def staff_manage(db, kind, data, user):
    if kind == "menu":
        item_id = number(data.get("id"),0,10**9,"menu item")
        image = field(data,"image",300)
        require(image in MENU_IMAGE_PATHS, "Choose a bundled menu photo.")
        category = field(data,"category",10,optional=True) or ("dish" if not item_id else "")
        if item_id and not category:
            existing = row(db,"SELECT category FROM menu WHERE id=?",(item_id,))
            category = existing["category"] if existing else "dish"
        require(category in CATEGORIES, "Choose Dishes or Drinks.")
        values = (field(data,"name",100),field(data,"description",400),number(data.get("price"),1,1_000_000,"price"),
                  field(data,"ingredients",400),field(data,"allergens",400),image,int(data.get("available") is True),category)
        if item_id:
            require(db.execute("""UPDATE menu SET name=?,description=?,price=?,ingredients=?,allergens=?,image=?,available=?,category=?
                WHERE id=? AND category!='archived'""",(*values,item_id)).rowcount, "Menu item not found.",404)
        else:
            item_id = db.execute("""INSERT INTO menu(name,description,price,ingredients,allergens,image,available,category)
                                  VALUES (?,?,?,?,?,?,?,?)""",values).lastrowid
        audit(db,user,"Saved menu item",item_id)
    elif kind == "coupons":
        code = field(data,"code",32).upper()
        percent = number(data.get("percent"),1,100,"discount percentage")
        expiry = datetime.date.fromisoformat(field(data,"expires",10)).isoformat()
        exists = row(db,"SELECT code FROM coupons WHERE code=?",(code,))
        require(bool(exists)==(data.get("editing") is True),
                "The coupon code already exists." if exists else "Coupon not found.",409)
        db.execute("""INSERT INTO coupons VALUES (?,?,?,?) ON CONFLICT(code)
                      DO UPDATE SET percent=excluded.percent, expires=excluded.expires, active=excluded.active""",
                   (code,percent,expiry,int(data.get("active") is True)))
        audit(db,user,"Saved coupon",code)
    else:
        staff_id = number(data.get("id"),0,10**9,"staff account")
        role = field(data,"role",20)
        require(role in ROLES[1:],"Choose a staff role.")
        login = login_id(field(data,"login",64))
        require(re.fullmatch(r"[a-z0-9._-]{3,64}",login),"Enter a valid staff username.")
        existing = row(db,"SELECT * FROM users WHERE id=? AND role!='customer'",(staff_id,)) if staff_id else None
        require(not staff_id or existing,"Staff account not found.",404)
        active = int(data.get("active") is True)
        require(staff_id != user["id"] or (active and role=="administrator"),
                "Your own administrator account must stay active.")
        conflict = row(db,"SELECT id FROM users WHERE login=? AND id!=?",(login,staff_id))
        require(not conflict,"This login is already in use.",409)
        password = password_of(data, optional=bool(existing))
        stored = hash_password(password) if password else existing["password"]
        name = field(data,"name",100)
        if existing:
            require((active and role=="delivery") or not row(db,"""SELECT d.order_id FROM deliveries d JOIN orders o
                ON o.id=d.order_id WHERE d.driver_id=? AND o.status IN ('Preparing','Out for delivery')""",(staff_id,)),
                "This driver has an active delivery.",409)
            db.execute("UPDATE users SET login=?,name=?,password=?,role=?,active=? WHERE id=?",
                       (login,name,stored,role,active,staff_id))
            if password or not active or existing["role"]!=role:
                db.execute("DELETE FROM sessions WHERE user_id=?",(staff_id,))
        else:
            staff_id = db.execute("INSERT INTO users(login,name,address,password,role,active) VALUES (?,?, '',?,?,?)",
                                  (login,name,stored,role,active)).lastrowid
        audit(db,user,"Saved staff account",staff_id)
    return {"ok":True}


def apply_edit(db, order_id, summary, payment_token=None):
    db.execute("""UPDATE orders SET address=?,coupon=?,subtotal=?,discount=?,total=?,revision=revision+1
                  WHERE id=?""", (summary["address"],summary["coupon"],summary["subtotal"],summary["discount"],
                                 summary["total"],order_id))
    db.execute("DELETE FROM order_items WHERE order_id=?",(order_id,))
    write_items(db,order_id,summary["items"])
    db.execute("UPDATE payments SET cash=?,change_due=?,token=coalesce(?,token) WHERE order_id=?",
               (summary["cash"],summary["change_due"],payment_token,order_id))
    notify(db,order_id,"Order updated")


def view_for(order, role):
    if role=="kitchen":
        fields=("id","status","items","accepted","completed")
    elif role=="delivery":
        fields=("id","status","items","completed","address","eta","method","cash","change_due",
                "payment_status","total")
    else:
        return order
    return {field:order[field] for field in fields}


def order_action(db, order, action, data, user):
    order_id = order["id"]
    status = order["status"]
    if action in ("quote","edit","cancel","review"):
        require(user["role"]=="customer" and order["user_id"]==user["id"],"Order not found.",404)
        if action == "review":
            require(status=="Delivered","You can review items after delivery.",409)
            item = number(data.get("item"),1,10**9,"menu item")
            require(any(i["item_id"]==item for i in order["items"]),"Choose an item from this order.")
            require(not row(db,"SELECT 1 FROM reviews WHERE order_id=? AND item_id=?",(order_id,item)),
                    "You already reviewed this item for this order.",409)
            db.execute("INSERT INTO reviews VALUES (?,?,?,?)",
                       (order_id,item,number(data.get("rating"),1,5,"rating"),field(data,"comment",1000)))
        else:
            require(status=="Received","Changes are unavailable after the kitchen accepts the order.",409)
            if action == "cancel":
                db.execute("UPDATE orders SET status='Cancelled' WHERE id=?",(order_id,))
                db.execute("UPDATE payments SET status=? WHERE order_id=?",
                           ("Refunded (sandbox)" if order["method"]=="online" else "Cancelled",order_id))
                notify(db,order_id,"Order cancelled")
            else:
                summary = quote(db,user,data,order)
                summary["revision"] = order["revision"]
                if action=="quote":
                    return summary
                require(summary==data.get("approved_quote"),"The order changed. Review your changes again.",409)
                if order["method"]=="online" and summary["total"]!=order["total"]:
                    key = field(data,"key",100)
                    old = row(db,"SELECT token FROM checkouts WHERE user_id=? AND request_key=?",(user["id"],key))
                    if old:
                        return {"checkout":old["token"]}
                    token = secrets.token_urlsafe(32)
                    summary["edit_order_id"] = order_id
                    db.execute("INSERT INTO checkouts(token,user_id,request_key,snapshot,expires) VALUES (?,?,?,?,?)",
                               (token,user["id"],key,json.dumps(summary),now()+900))
                    return {"checkout":token}
                if order["method"]=="cash":
                    require(summary["cash"] is not None,"Enter the cash amount.")
                apply_edit(db,order_id,summary)
    elif action in ("accept","complete"):
        require(user["role"]=="kitchen","Kitchen access required.",403)
        if action=="accept":
            require(status=="Received","This ticket is no longer waiting.",409)
            db.execute("UPDATE tickets SET accepted=? WHERE order_id=?",(now(),order_id))
            db.execute("UPDATE orders SET status='Preparing' WHERE id=?",(order_id,))
            notify(db,order_id,"Kitchen started preparing your order")
        else:
            require(status=="Preparing" and order["accepted"] and not order["completed"],
                    "Accept the ticket before marking it complete.",409)
            delivery.assign(db,order_id)
            db.execute("UPDATE tickets SET completed=? WHERE order_id=?",(now(),order_id))
        audit(db,user,action,order_id)
    elif action in ("dispatch","location","deliver"):
        require(user["role"]=="delivery" and order["driver_id"]==user["id"],"This order is assigned to another role or driver.",403)
        if action=="dispatch":
            require(status=="Preparing" and order["completed"],"The order is not ready for delivery.",409)
            db.execute("UPDATE orders SET status='Out for delivery' WHERE id=?",(order_id,))
            db.execute("UPDATE deliveries SET eta=? WHERE order_id=?",(now()+1200,order_id))
            notify(db,order_id,"Your order is out for delivery")
        elif action=="location":
            require(status=="Out for delivery","Dispatch the order before sharing location.",409)
            delivery.location(db,order_id,data.get("latitude"),data.get("longitude"))
        else:
            require(status=="Out for delivery","Dispatch the order before marking it delivered.",409)
            if order["method"]=="cash":
                require(data.get("collected") is True,"Confirm cash collection and change returned.")
                db.execute("UPDATE payments SET status='Collected',collected=? WHERE order_id=?",(order["cash"],order_id))
            db.execute("UPDATE orders SET status='Delivered' WHERE id=?",(order_id,))
            notify(db,order_id,"Order delivered")
        audit(db,user,action,order_id)
    else:
        raise Problem("Unknown order action.",404)
    return view_for(order_view(db,order_id),user["role"])


def api(method, path, data, token):
    with transaction(write=method=="POST") as db:
        user = authenticate(db,token)
        if method=="GET" and path=="/me":
            return user or {}
        if method=="GET" and path=="/menu":
            menu = rows(db,"SELECT * FROM menu WHERE available=1 ORDER BY id")
            reviews = rows(db,"SELECT item_id,rating,comment FROM reviews ORDER BY order_id DESC")
            for item in menu:
                item["reviews"] = [r for r in reviews if r["item_id"]==item["id"]]
            return menu
        if method=="POST" and path in ("/login","/register"):
            return account(db,path,data,token)
        if method=="POST" and path=="/logout":
            db.execute("DELETE FROM sessions WHERE token=?",(session_key(token),))
            return {"_session":""}
        require(user,"Sign in to continue.",401)
        role,uid = user["role"],user["id"]
        if path in ("/cart","/quote","/checkout"):
            require(role=="customer","Customer access required.",403)
            if method=="GET" and path=="/cart":
                return cart_items(db,uid)
            if method=="POST" and path=="/cart":
                item = number(data.get("item"),1,10**9,"menu item")
                if data.get("increment") is True:
                    current = row(db,"SELECT qty FROM cart WHERE user_id=? AND item_id=?",(uid,item))
                    qty = number(1 + (current["qty"] if current else 0),1,99,"quantity")
                else:
                    qty = number(data.get("qty"),0,99,"quantity")
                if qty:
                    require(row(db,"SELECT id FROM menu WHERE id=? AND available=1",(item,)), "This item is unavailable.")
                    db.execute("""INSERT INTO cart VALUES (?,?,?) ON CONFLICT(user_id,item_id)
                                  DO UPDATE SET qty=excluded.qty""",(uid,item,qty))
                else:
                    db.execute("DELETE FROM cart WHERE user_id=? AND item_id=?",(uid,item))
                return cart_items(db,uid)
            if method=="POST" and path=="/quote":
                return quote(db,user,data)
            if method=="POST" and path=="/checkout":
                key = field(data,"key",100)
                previous = row(db,"SELECT id FROM orders WHERE user_id=? AND request_key=?",(uid,key))
                if previous:
                    return {"order_id":previous["id"]}
                pending = row(db,"SELECT token FROM checkouts WHERE user_id=? AND request_key=?",(uid,key))
                if pending:
                    return {"checkout":pending["token"]}
                summary = quote(db,user,data)
                require(summary==data.get("approved_quote"),"Your order changed. Review the updated total before confirming.",409)
                if summary["method"]=="cash":
                    require(summary["cash"] is not None,"Enter the amount you will pay in cash.")
                    return {"order_id":confirm(db,uid,key,summary)}
                checkout = secrets.token_urlsafe(32)
                db.execute("INSERT INTO checkouts(token,user_id,request_key,snapshot,expires) VALUES (?,?,?,?,?)",
                           (checkout,uid,key,json.dumps(summary),now()+900))
                return {"checkout":checkout}
        if path.startswith("/sandbox/"):
            checkout = row(db,"SELECT * FROM checkouts WHERE token=? AND user_id=?",(path[9:],uid))
            require(role=="customer" and checkout,"Checkout not found.",404)
            if method=="GET":
                return {"status":checkout["status"],"order_id":checkout["order_id"],"total":json.loads(checkout["snapshot"])["total"]}
            require(checkout["status"]!="Pending" or checkout["expires"]>now(),"Checkout has expired.",409)
            if checkout["status"]=="Pending":
                require(data.get("decision") in ("approve","decline"),"Choose a sandbox outcome.")
                if data["decision"]=="approve":
                    snapshot=json.loads(checkout["snapshot"])
                    payment_token = "sandbox_"+secrets.token_hex(16)
                    edit_order_id = snapshot.get("edit_order_id")
                    if edit_order_id:
                        order = order_view(db,edit_order_id)
                        require(order["status"]=="Received" and order["revision"]==snapshot["revision"],
                                "The order changed while payment was pending. Return to My orders.",409)
                        apply_edit(db,edit_order_id,snapshot,payment_token)
                        checkout["order_id"] = edit_order_id
                    else:
                        require(all(row(db,"SELECT id FROM menu WHERE id=? AND available=1",(item["item_id"],))
                                    for item in snapshot["items"]),"A menu item is no longer available.",409)
                        checkout["order_id"] = confirm(db,uid,checkout["request_key"],snapshot,payment_token)
                    checkout["status"] = "Paid"
                else:
                    checkout["status"] = "Declined"
                db.execute("UPDATE checkouts SET status=?,order_id=? WHERE token=?",
                           (checkout["status"],checkout["order_id"],checkout["token"]))
            return {"status":checkout["status"],"order_id":checkout["order_id"]}
        if path=="/orders" and method=="GET":
            filters = {"customer":("o.user_id=?",(uid,)),
                       "kitchen":("o.status IN ('Received','Preparing') AND t.completed IS NULL",()),
                       "delivery":("d.driver_id=? AND o.status IN ('Preparing','Out for delivery')",(uid,))}
            require(role in filters,"This order view is unavailable for your role.",403)
            condition,args = filters[role]
            ids = rows(db,f"""SELECT o.id FROM orders o JOIN tickets t ON t.order_id=o.id
                JOIN deliveries d ON d.order_id=o.id WHERE {condition} ORDER BY o.id DESC""",args)
            return [view_for(order_view(db,i["id"]),role) for i in ids]
        match = re.fullmatch(r"/orders/([0-9]{1,12})/([a-z]+)",path)
        if match and method=="POST":
            order = order_view(db,int(match[1]))
            require(order,"Order not found.",404)
            return order_action(db,order,match[2],data,user)
        if path=="/manage/menu-images" and method=="GET":
            require(role=="manager","Manager access required.",403)
            return MENU_ASSETS
        staff_routes={"/manage/menu":("manager","menu","SELECT * FROM menu WHERE category!='archived' ORDER BY id"),
                      "/manage/coupons":("manager","coupons","SELECT * FROM coupons ORDER BY code"),
                      "/admin/staff":("administrator","staff","SELECT id,login,name,role,active FROM users WHERE role!='customer' ORDER BY id"),
                      "/admin/audit":("administrator","audit","SELECT * FROM audit ORDER BY id DESC LIMIT 250")}
        if path in staff_routes:
            required,kind,sql=staff_routes[path]
            require(role==required,"This action is restricted to authorized staff.",403)
            if method=="GET":
                return rows(db,sql)
            if kind!="audit":
                return staff_manage(db,kind,data,user)
        raise Problem("Page not found.",404)
