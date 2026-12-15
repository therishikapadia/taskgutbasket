# make_data.py: generate data/orders.csv (1,000 rows) and data/tickets.csv (20 rows).
#
# Keeps the 4 sample orders and 2 sample tickets exactly as given, then adds
# seeded synthetic rows. Re-running produces the same files.
#
# Usage: python data/make_data.py

import csv
import os
import random
from datetime import date, datetime, timedelta

random.seed(42)

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = date(2026, 12, 15)  # fixed "data date" so output is reproducible
START = date(2026, 10, 15)

ORDER_FIELDS = [
    "order_id", "customer_phone", "customer_name", "created_at", "status",
    "courier", "awb", "pincode", "items", "total", "shipped_at",
]
TICKET_FIELDS = ["ticket_id", "customer_phone", "created_at", "channel", "message", "status"]

SAMPLE_ORDERS = [
    ["DB10231", "9876500011", "Asha R", "2026-11-20T10:12:00", "shipped", "Delhivery", "DL883201", "560034", "Cold Brew 6-pack x1", "540"],
    ["DB10232", "9876500022", "Rohit K", "2026-11-21T14:40:00", "delivered", "BlueDart", "BD772110", "400050", "Beans 250g x2", "798"],
    ["DB10233", "9876500011", "Asha R", "2026-11-25T09:05:00", "packed", "", "", "560034", "Instant Coffee x3", "747"],
    ["DB10234", "9876500033", "Meera S", "2026-11-18T18:22:00", "returned", "Delhivery", "DL883355", "110017", "Cold Brew 6-pack x1", "540"],
]
SAMPLE_TICKETS = [
    ["T501", "9876500011", "2026-11-26T11:00:00", "whatsapp", "where is my order??", "open"],
    ["T502", "9876500033", "2026-11-26T12:30:00", "email", "I never got my coffee, refund please", "open"],
]

PRODUCTS = {"Cold Brew 6-pack": 540, "Beans 250g": 399, "Instant Coffee": 249}
COURIERS = {"Delhivery": "DL", "BlueDart": "BD", "DTDC": "DT"}
PINCODES = [
    "560034", "560001", "560066", "400050", "400001", "400076", "110017", "110001",
    "110085", "600040", "600017", "500081", "500032", "411001", "411045", "700091",
    "700019", "380015", "302017", "226010",
]
FIRST = [
    "Aarav", "Vivaan", "Aditya", "Arjun", "Sai", "Reyansh", "Krishna", "Ishaan", "Rohan",
    "Kabir", "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara", "Pooja", "Neha", "Priya",
    "Sneha", "Kavya", "Rahul", "Vikram", "Nikhil", "Amit", "Sanjay", "Divya", "Riya",
    "Tanvi", "Ishita", "Meghna", "Farhan", "Zoya", "Imran", "Simran", "Harpreet",
]
LAST_INITIAL = list("ABCDGJKMNPRSTV")


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def random_time(day):
    return datetime(day.year, day.month, day.day, random.randint(8, 22), random.randint(0, 59))


def make_customers(n=350):
    customers, phones = [], set()
    while len(customers) < n:
        phone = "98765" + f"{random.randint(0, 99999):05d}"
        if phone in phones or phone in {"9876500011", "9876500022", "9876500033"}:
            continue
        phones.add(phone)
        name = f"{random.choice(FIRST)} {random.choice(LAST_INITIAL)}"
        customers.append({"phone": phone, "name": name, "pincode": random.choice(PINCODES)})
    return customers


def make_items():
    lines = random.sample(list(PRODUCTS), k=random.choice([1, 1, 1, 2]))
    items, total = [], 0
    for product in lines:
        qty = random.choice([1, 1, 2, 3])
        items.append(f"{product} x{qty}")
        total += PRODUCTS[product] * qty
    return "; ".join(items), total


def make_orders(customers):
    # ~30% of customers order 2-4 times, the rest once; top up to exactly 996.
    slots = []
    for c in customers:
        slots += [c] * (random.choice([2, 3, 4]) if random.random() < 0.3 else 1)
    while len(slots) < 996:
        slots.append(random.choice(customers))
    slots = slots[:996]

    span = (TODAY - START).days
    created = sorted(random_time(START + timedelta(days=random.randint(0, span))) for _ in slots)
    random.shuffle(slots)

    rows, used_awbs = [], {"DL883201", "BD772110", "DL883355"}
    for i, (c, created_at) in enumerate(zip(slots, created)):
        items, total = make_items()
        row = {
            "order_id": f"DB{10235 + i}", "customer_phone": c["phone"], "customer_name": c["name"],
            "created_at": iso(created_at), "status": "packed", "courier": "", "awb": "",
            "pincode": c["pincode"], "items": items, "total": total, "shipped_at": "",
        }
        age = (TODAY - created_at.date()).days
        if age > 2:  # older than 2 days: it has shipped
            shipped_at = created_at + timedelta(days=random.choice([1, 1, 2]), hours=random.randint(1, 6))
            courier = random.choice(list(COURIERS))
            awb = COURIERS[courier] + f"{random.randint(100000, 999999)}"
            while awb in used_awbs:
                awb = COURIERS[courier] + f"{random.randint(100000, 999999)}"
            used_awbs.add(awb)
            row.update(courier=courier, awb=awb, shipped_at=iso(shipped_at))

            days_since_ship = (TODAY - shipped_at.date()).days
            delivered_by = random.randint(3, 7)
            if days_since_ship < delivered_by:
                row["status"] = "shipped"  # still in transit, on time
            elif age > 10 and random.random() < 0.04:
                row["status"] = "returned"
            elif days_since_ship > 7 and random.random() < 0.05:
                row["status"] = "shipped"  # stuck: shipped >7 days ago, not delivered
            else:
                row["status"] = "delivered"
        rows.append(row)
    return rows


def sample_order_rows():
    rows = []
    for r in SAMPLE_ORDERS:
        row = dict(zip(ORDER_FIELDS, r + [""]))
        if row["status"] != "packed":
            shipped = datetime.fromisoformat(row["created_at"]) + timedelta(days=1)
            row["shipped_at"] = iso(shipped)
        rows.append(row)
    return rows


MESSAGES = [
    ("whatsapp", "order kab aayega?"),
    ("whatsapp", "mera order abhi tak nahi aaya"),
    ("whatsapp", "AWB not updating since 4 days"),
    ("email", "Where is my coffee? It has been a week."),
    ("whatsapp", "Can you share tracking for my order?"),
    ("email", "My order shows shipped but nothing has arrived."),
    ("whatsapp", "bhai order ka status kya hai?"),
    ("email", "Still waiting for my cold brew, please check."),
    ("whatsapp", "when will my beans be delivered"),
    ("email", "Order status please, need it before the weekend."),
    ("whatsapp", "tracking link kaam nahi kar raha"),
    ("whatsapp", "hello?? any update on my order"),
]


def make_tickets(orders):
    ticket_start = TODAY - timedelta(days=21)

    def when():
        return iso(random_time(ticket_start + timedelta(days=random.randint(0, 21))))

    by_phone = {}
    for o in orders:
        by_phone.setdefault(o["customer_phone"], []).append(o)
    generated = [p for p in by_phone if p not in {"9876500011", "9876500022", "9876500033"}]
    picked = random.sample(generated, 15)

    plan = (
        ["9876500011"]           # Asha: second open ticket (T501 is the first)
        + [picked[0], picked[0]]  # another customer with 2 open tickets
        + picked[1:15]            # 14 single tickets
        + ["9876599999"]          # a phone with no orders
    )
    closed_at = set(random.sample(range(3, 17), 4))  # ~4 already closed (not the repeat ones)

    rows = [dict(zip(TICKET_FIELDS, t)) for t in SAMPLE_TICKETS]
    for i, phone in enumerate(plan):
        channel, message = random.choice(MESSAGES)
        rows.append({
            "ticket_id": f"T{503 + i}", "customer_phone": phone, "created_at": when(),
            "channel": channel, "message": message,
            "status": "closed" if i in closed_at else "open",
        })
    return rows


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    orders = sample_order_rows() + make_orders(make_customers())
    tickets = make_tickets(orders)
    write(os.path.join(HERE, "orders.csv"), ORDER_FIELDS, orders)
    write(os.path.join(HERE, "tickets.csv"), TICKET_FIELDS, tickets)
    print(f"orders: {len(orders)} rows, tickets: {len(tickets)} rows")
