# wismo.py: "Where is my order?" logic for the support team.
# Plain functions over data/orders.csv and data/tickets.csv; app.py is the web page.

import csv
import os
from collections import Counter
from datetime import date, datetime, timedelta

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
ORDERS_CSV = os.path.join(DATA_DIR, "orders.csv")
TICKETS_CSV = os.path.join(DATA_DIR, "tickets.csv")
REPLIES_CSV = os.path.join(DATA_DIR, "replies.csv")

DELAY_DAYS = 7


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_orders(path=ORDERS_CSV):
    return _read(path)


def load_tickets(path=TICKETS_CSV):
    return _read(path)


def _newest_first(orders):
    return sorted(orders, key=lambda o: o["created_at"], reverse=True)


def search(query, orders):
    """Phone, order ID or AWB -> all orders of that customer, newest first."""
    q = "".join(query.split()).upper()
    if not q:
        return []
    phone = None
    for o in orders:
        if q in (o["order_id"].upper(), o["awb"].upper(), o["customer_phone"]):
            phone = o["customer_phone"]
            break
    if phone is None:
        return []
    return _newest_first([o for o in orders if o["customer_phone"] == phone])


def latest_order(phone, orders):
    matches = search(phone, orders)
    return matches[0] if matches else None


def _day(ts):
    return datetime.fromisoformat(ts).strftime("%d %b %Y") if ts else ""


def suggest_reply(ticket, order):
    """Template reply by order status. The agent edits it before sending."""
    if order is None:
        return (
            "Hi, thanks for reaching out to Daily Brew! We couldn't find an order linked "
            "to this number. Could you please share your order ID so we can check it for you?"
        )

    first = order["customer_name"].split()[0]
    oid = order["order_id"]
    status = order["status"]

    if status == "packed":
        return (
            f"Hi {first}, your order {oid} has been packed and will ship within 1–2 "
            "business days. We'll share the courier tracking details once it's dispatched."
        )
    if status == "shipped":
        return (
            f"Hi {first}, your order {oid} was shipped on {_day(order['shipped_at'])} via "
            f"{order['courier']} (AWB {order['awb']}). Delivery takes 3–7 business days "
            "depending on your pin code; you can track it with the AWB number."
        )
    if status == "delivered":
        return (
            f"Hi {first}, our records show order {oid} ({order['courier']}, AWB "
            f"{order['awb']}) as delivered. If anything is missing or damaged, please reply "
            "within 48 hours of delivery with your order number and photos, and we'll sort it out."
        )
    if status == "returned":
        return (
            f"Hi {first}, your order {oid} was returned to us by {order['courier']} "
            f"(AWB {order['awb']}). Our support team will review a reshipment or refund "
            "and get back to you shortly."
        )
    return f"Hi {first}, we're checking on your order {oid} and will update you shortly."


def is_delayed(order, today=None):
    """Shipped more than DELAY_DAYS days ago and still not delivered."""
    if order["status"] != "shipped" or not order["shipped_at"]:
        return False
    today = today or date.today()
    shipped = datetime.fromisoformat(order["shipped_at"]).date()
    return today - shipped > timedelta(days=DELAY_DAYS)


def multi_ticket_phones(tickets):
    """{phone: open ticket count} for customers with more than 1 open ticket."""
    counts = Counter(t["customer_phone"] for t in tickets if t["status"] == "open")
    return {phone: n for phone, n in counts.items() if n > 1}


def send_reply(ticket_id, text, tickets_path=TICKETS_CSV, replies_path=REPLIES_CSV):
    """Save the final reply to replies.csv and mark the ticket closed."""
    new_file = not os.path.exists(replies_path)
    with open(replies_path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["ticket_id", "reply", "sent_at"])
        w.writerow([ticket_id, text, datetime.now().strftime("%Y-%m-%dT%H:%M:%S")])

    tickets = _read(tickets_path)
    for t in tickets:
        if t["ticket_id"] == ticket_id:
            t["status"] = "closed"
    with open(tickets_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(tickets[0].keys()))
        w.writeheader()
        w.writerows(tickets)
