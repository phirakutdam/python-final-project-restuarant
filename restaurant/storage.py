"""Reading and saving the data files in data/, plus the restaurant's business rules.

Accounts, passwords and login lockout live in security.py.
"""
import math
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path


# Project layout: <project>/restaurant/storage.py and <project>/data/*.txt
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR = PROJECT_DIR / "output"  # receipts and reports for people to open

MENU_TXT_FILE = DATA_DIR / "menu_items.txt"
ORDER_TXT_FILE = DATA_DIR / "orders.txt"
MENU_HISTORY_TXT_FILE = DATA_DIR / "menu_history.txt"
MENU_RENAMES_TXT_FILE = DATA_DIR / "menu_renames.txt"
CART_TXT_FILE = DATA_DIR / "cart.txt"
SETTINGS_TXT_FILE = DATA_DIR / "settings.txt"

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"

MAX_PRICE = 100000
MAX_PERCENT = 50
MAX_TABLE = 200
MAX_NOTE_LENGTH = 60
MAX_DESCRIPTION_LENGTH = 80
DEFAULT_CATEGORY = "Other"

ORDER_TYPE_DINE_IN = "Dine-in"
ORDER_TYPE_TAKEAWAY = "Takeaway"
PAYMENT_CASH = "Cash"
PAYMENT_CARD = "Card"
NOT_RECORDED = "-"  # payment/type of orders saved before these were recorded

STATUS_PENDING = "Pending"
STATUS_PREPARING = "Preparing"
STATUS_SERVED = "Served"
STATUS_COMPLETED = "Completed"
STATUS_CANCELLED = "Cancelled"

# Which statuses an order may move to next. Completed and Cancelled are final.
NEXT_ORDER_STATUSES = {
    STATUS_PENDING: [STATUS_PREPARING, STATUS_CANCELLED],
    STATUS_PREPARING: [STATUS_SERVED, STATUS_CANCELLED],
    STATUS_SERVED: [STATUS_COMPLETED],
    STATUS_COMPLETED: [],
    STATUS_CANCELLED: [],
}
ORDER_STATUSES = list(NEXT_ORDER_STATUSES)

DEFAULT_SETTINGS = {"tax_percent": 0.0, "service_percent": 0.0}


# ================================================================ helpers

def _write_lines_atomically(path, lines):
    """Write lines to a temporary file, then swap it in, so a crash can't leave half a file."""
    temp_file = path.with_suffix(".tmp")
    with open(temp_file, "w", encoding="utf-8") as file:
        for line in lines:
            file.write(line + "\n")
    os.replace(temp_file, path)


def get_now_timestamp():
    return datetime.now().strftime(TIMESTAMP_FORMAT)


def normalize_text(value):
    """Lowercase and collapse spaces, so 'Dom  Smith ' matches 'dom smith'."""
    return " ".join(value.split()).lower()


def require_text_value(value, field_name, forbidden_chars="|"):
    text = value.strip()

    if text == "":
        raise ValueError(field_name + " cannot be blank.")

    for forbidden_char in forbidden_chars:
        if forbidden_char in text:
            raise ValueError(field_name + " cannot contain '" + forbidden_char + "'.")

    return text


def optional_text(value, field_name, max_length):
    """Optional free text (notes, descriptions). Returns '' when left empty."""
    text = " ".join(value.split())

    if "|" in text:
        raise ValueError(field_name + " cannot contain '|'.")
    if len(text) > max_length:
        raise ValueError(field_name + " can be at most " + str(max_length) + " characters.")

    return text


def _parse_number(text, error_message):
    try:
        number = float(text)
    except ValueError:
        raise ValueError(error_message)
    if not math.isfinite(number):
        raise ValueError(error_message)
    return number


def parse_price(text):
    """Turn typed text into a price rounded to cents, or raise ValueError.

    Rejects words, negative numbers, 'nan'/'inf' and absurdly large values.
    """
    price = _parse_number(text, "Invalid price.")

    if price < 0:
        raise ValueError("Price cannot be negative.")
    if price > MAX_PRICE:
        raise ValueError("Price cannot be more than $" + format(MAX_PRICE, ",") + ".")

    return round(price, 2)


def parse_percent(text):
    percent = _parse_number(text, "Enter a number, for example 10 or 7.5.")

    if percent < 0 or percent > MAX_PERCENT:
        raise ValueError("The percentage must be between 0 and " + str(MAX_PERCENT) + ".")

    return round(percent, 2)


def parse_table(text):
    try:
        table = int(text.strip())
    except ValueError:
        raise ValueError("Table number must be a whole number.")

    if table < 1 or table > MAX_TABLE:
        raise ValueError("Table number must be between 1 and " + str(MAX_TABLE) + ".")

    return table


def parse_date(text):
    """Turn 'YYYY-MM-DD' into a date, or raise ValueError."""
    try:
        return datetime.strptime(text.strip(), DATE_FORMAT).date()
    except ValueError:
        raise ValueError("Dates must look like 2026-12-31.")


def _parse_timestamp(timestamp_text):
    try:
        return datetime.strptime(timestamp_text, TIMESTAMP_FORMAT)
    except ValueError:
        return None


# ================================================================ settings

def load_settings():
    settings = dict(DEFAULT_SETTINGS)

    if SETTINGS_TXT_FILE.exists():
        with open(SETTINGS_TXT_FILE, "r", encoding="utf-8") as file:
            for line in file:
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key not in settings:
                    continue
                try:
                    settings[key] = parse_percent(value)
                except ValueError:
                    pass  # damaged value: keep the default

    return settings


def save_settings(settings):
    _write_lines_atomically(
        SETTINGS_TXT_FILE,
        [key + "=" + str(settings[key]) for key in DEFAULT_SETTINGS],
    )


# ================================================================ menu

def make_menu_item(name, price, category=DEFAULT_CATEGORY, available=True, description=""):
    return {
        "name": name,
        "price": price,
        "category": category.strip() or DEFAULT_CATEGORY,
        "available": available,
        "description": description,
    }


def load_menu_items():
    """Menu items as dicts, in file order.

    Line format: name|price|category|available(1/0)|description
    Old lines with just name|price still load (category 'Other', available).
    """
    items = []

    if not MENU_TXT_FILE.exists():
        return items

    with open(MENU_TXT_FILE, "r", encoding="utf-8") as file:
        for line in file:
            parts = line.strip().split("|")

            if len(parts) == 2:
                parts += [DEFAULT_CATEGORY, "1", ""]
            elif len(parts) != 5:
                continue

            name, price_text, category, available_text, description = [part.strip() for part in parts]

            try:
                price = float(price_text)
            except ValueError:
                continue

            # Skip damaged lines rather than showing a broken item.
            if name == "" or not math.isfinite(price) or price < 0:
                continue

            items.append(
                make_menu_item(
                    name,
                    price,
                    category,
                    available_text.lower() not in ("0", "no", "false"),
                    description,
                )
            )

    return items


def save_menu_items(items):
    _write_lines_atomically(
        MENU_TXT_FILE,
        [
            "|".join(
                [
                    item["name"],
                    str(item["price"]),
                    item["category"],
                    "1" if item["available"] else "0",
                    item["description"],
                ]
            )
            for item in items
        ],
    )


def menu_has_item_named(items, name, skip_index=None):
    """True if another menu item already uses this name (ignoring case/spaces).

    skip_index leaves one item out, so renaming an item to a different
    capitalisation of its own name is allowed.
    """
    target = normalize_text(name)
    return any(
        normalize_text(item["name"]) == target
        for index, item in enumerate(items)
        if index != skip_index
    )


def menu_categories(items):
    """Category names in the order they first appear (matching ignores case)."""
    categories = []
    seen = set()
    for item in items:
        key = normalize_text(item["category"])
        if key not in seen:
            seen.add(key)
            categories.append(item["category"])
    return categories


def items_in_display_order(items):
    """Items grouped by category (categories in first-appearance order)."""
    ordered = []
    for category in menu_categories(items):
        ordered.extend(item for item in items if normalize_text(item["category"]) == normalize_text(category))
    return ordered


def match_category(items, typed):
    """Reuse an existing category's spelling if the typed one matches it."""
    for category in menu_categories(items):
        if normalize_text(category) == normalize_text(typed):
            return category
    return typed.strip()


# ================================================================ renames

def record_menu_rename(old_name, new_name):
    with open(MENU_RENAMES_TXT_FILE, "a", encoding="utf-8") as file:
        file.write(old_name + "|" + new_name + "\n")


def load_menu_renames():
    """Map normalized old name -> new name. Later renames override earlier ones."""
    renames = {}

    if not MENU_RENAMES_TXT_FILE.exists():
        return renames

    with open(MENU_RENAMES_TXT_FILE, "r", encoding="utf-8") as file:
        for line in file:
            parts = line.strip().split("|")
            if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                renames[normalize_text(parts[0])] = parts[1].strip()

    return renames


def resolve_menu_name(name, menu_names, renames=None):
    """Find what a food is called on the menu now, following any renames.

    Returns the current menu name, or None if the food is no longer on the menu.
    """
    if renames is None:
        renames = load_menu_renames()

    current = {normalize_text(menu_name): menu_name for menu_name in menu_names}
    key = normalize_text(name)
    seen = set()

    while key not in current:
        if key in seen or key not in renames:
            return None
        seen.add(key)
        key = normalize_text(renames[key])

    return current[key]


# ================================================================ saved cart

def make_cart_line(name, price, quantity, note=""):
    return {"name": name, "price": price, "quantity": quantity, "note": note}


def load_cart():
    """The saved cart as cart-line dicts (empty if none). Format: name|price|quantity|note"""
    cart = []

    if not CART_TXT_FILE.exists():
        return cart

    with open(CART_TXT_FILE, "r", encoding="utf-8") as file:
        for line in file:
            parts = line.strip().split("|")
            if len(parts) == 3:
                parts.append("")  # carts saved before notes existed
            if len(parts) != 4:
                continue

            name = parts[0].strip()
            try:
                price = float(parts[1])
                quantity = int(parts[2])
            except ValueError:
                continue

            if name == "" or not math.isfinite(price) or price < 0 or quantity < 1:
                continue

            cart.append(make_cart_line(name, price, quantity, parts[3].strip()))

    return cart


def save_cart(cart):
    """Save the cart so it survives closing the program. An empty cart removes the file."""
    if len(cart) == 0:
        clear_saved_cart()
        return

    _write_lines_atomically(
        CART_TXT_FILE,
        [
            line["name"] + "|" + str(line["price"]) + "|" + str(line["quantity"]) + "|" + line["note"]
            for line in cart
        ],
    )


def clear_saved_cart():
    if CART_TXT_FILE.exists():
        CART_TXT_FILE.unlink()


# ================================================================ checkout maths

def generate_order_id():
    return "ORD-" + datetime.now().strftime("%Y%m%d%H%M%S%f")


def calculate_order_gross_total(cart):
    return round(sum(line["price"] * line["quantity"] for line in cart), 2)


def get_discount_percent_for_order_count(order_count):
    if order_count >= 15:
        return 15
    if order_count >= 10:
        return 10
    if order_count >= 5:
        return 5
    return 0


def count_loyalty_orders_for_customer(customer_name):
    """Count the customer's orders that were not cancelled.

    Pending/Preparing/Served orders count too: the discount is locked in at
    checkout, so two orders placed back to back must get different numbers.
    """
    normalized_name = normalize_text(customer_name)
    return sum(
        1
        for order in load_grouped_orders()
        if canonical_status(order["status"]) != STATUS_CANCELLED
        and normalize_text(order["customer_name"]) == normalized_name
    )


def build_checkout_summary(customer_name, cart, settings=None):
    """All the money figures for a checkout, each rounded to cents.

    subtotal -> minus loyalty discount = net
    service charge is a percentage of net
    tax is a percentage of (net + service)
    grand total = net + service + tax
    """
    if settings is None:
        settings = load_settings()

    prior_orders = count_loyalty_orders_for_customer(customer_name)
    order_number = prior_orders + 1
    discount_percent = get_discount_percent_for_order_count(order_number)

    gross_total = calculate_order_gross_total(cart)
    discount_amount = round(gross_total * discount_percent / 100.0, 2)
    net_total = round(gross_total - discount_amount, 2)
    service_amount = round(net_total * settings["service_percent"] / 100.0, 2)
    tax_amount = round((net_total + service_amount) * settings["tax_percent"] / 100.0, 2)
    grand_total = round(net_total + service_amount + tax_amount, 2)

    return {
        "prior_orders": prior_orders,
        "order_number": order_number,
        "discount_percent": discount_percent,
        "gross_total": gross_total,
        "discount_amount": discount_amount,
        "net_total": net_total,
        "service_percent": settings["service_percent"],
        "service_amount": service_amount,
        "tax_percent": settings["tax_percent"],
        "tax_amount": tax_amount,
        "grand_total": grand_total,
    }


# ================================================================ orders

def append_order_history(customer_name, cart, summary, payment_method, amount_paid, order_type, table=None):
    """Save a paid order (one line per cart line). Returns (order_id, timestamp)."""
    timestamp = get_now_timestamp()
    order_id = generate_order_id()

    with open(ORDER_TXT_FILE, "a", encoding="utf-8") as file:
        for line in cart:
            fields = [
                timestamp,
                order_id,
                customer_name,
                line["name"],
                str(line["price"]),
                str(line["quantity"]),
                str(round(line["price"] * line["quantity"], 2)),
                STATUS_PENDING,
                str(summary["discount_percent"]),
                str(summary["discount_amount"]),
                str(summary["net_total"]),
                str(summary["gross_total"]),
                str(summary["service_amount"]),
                str(summary["tax_amount"]),
                str(summary["grand_total"]),
                payment_method,
                str(amount_paid),
                order_type,
                str(table) if table is not None else "",
                line["note"],
            ]
            file.write("|".join(fields) + "\n")

    return order_id, timestamp


def _old_order_defaults(net_order_total):
    """Values for fields that orders saved by older versions don't have."""
    return {
        "service_amount": 0.0,
        "tax_amount": 0.0,
        "grand_total": net_order_total,
        "payment_method": NOT_RECORDED,
        "amount_paid": 0.0,
        "order_type": NOT_RECORDED,
        "table": "",
        "note": "",
    }


def _parse_order_line(parts, line_number):
    """One orders.txt line -> record dict, or None if damaged.

    Supported formats: 20 fields (current), 12 (with discounts),
    8 (with timestamps) and 3 (oldest: item|subtotal|status).
    """
    try:
        if len(parts) in (12, 20):
            record = {
                "timestamp": parts[0],
                "order_id": parts[1],
                "customer_name": parts[2],
                "item_name": parts[3],
                "unit_price": float(parts[4]),
                "quantity": int(parts[5]),
                "subtotal": float(parts[6]),
                "status": parts[7],
                "discount_percent": int(float(parts[8])),
                "discount_amount": float(parts[9]),
                "net_order_total": float(parts[10]),
                "gross_order_total": float(parts[11]),
            }
            if len(parts) == 20:
                record.update(
                    {
                        "service_amount": float(parts[12]),
                        "tax_amount": float(parts[13]),
                        "grand_total": float(parts[14]),
                        "payment_method": parts[15],
                        "amount_paid": float(parts[16]),
                        "order_type": parts[17],
                        "table": parts[18],
                        "note": parts[19],
                    }
                )
            else:
                record.update(_old_order_defaults(record["net_order_total"]))

        elif len(parts) == 8:
            subtotal = float(parts[6])
            record = {
                "timestamp": parts[0],
                "order_id": parts[1],
                "customer_name": parts[2],
                "item_name": parts[3],
                "unit_price": float(parts[4]),
                "quantity": int(parts[5]),
                "subtotal": subtotal,
                "status": parts[7],
                "discount_percent": 0,
                "discount_amount": 0.0,
                "net_order_total": subtotal,
                "gross_order_total": subtotal,
            }
            record.update(_old_order_defaults(subtotal))

        elif len(parts) == 3:
            subtotal = float(parts[1])
            record = {
                "timestamp": "Legacy record",
                "order_id": "LEGACY-" + str(line_number).zfill(5),
                "customer_name": "Anonymous",
                "item_name": parts[0],
                "unit_price": subtotal,
                "quantity": 1,
                "subtotal": subtotal,
                "status": parts[2],
                "discount_percent": 0,
                "discount_amount": 0.0,
                "net_order_total": subtotal,
                "gross_order_total": subtotal,
            }
            record.update(_old_order_defaults(subtotal))

        else:
            return None

    except ValueError:
        return None

    record["parsed_timestamp"] = _parse_timestamp(record["timestamp"])
    record["line_number"] = line_number
    return record


def load_order_records():
    records = []

    if not ORDER_TXT_FILE.exists():
        return records

    with open(ORDER_TXT_FILE, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if line == "":
                continue

            record = _parse_order_line(line.split("|"), line_number)
            if record is not None:
                records.append(record)

    return records


def load_grouped_orders():
    """Orders (one dict per order, with its items), newest first."""
    grouped_orders = {}

    for record in load_order_records():
        order_id = record["order_id"]

        if order_id not in grouped_orders:
            grouped_orders[order_id] = {
                "order_id": order_id,
                "timestamp": record["timestamp"],
                "parsed_timestamp": record["parsed_timestamp"],
                "customer_name": record["customer_name"],
                "status": record["status"],
                "items": [],
                "gross_total": 0.0,
                "discount_percent": record["discount_percent"],
                "discount_amount": record["discount_amount"],
                "net_total": record["net_order_total"],
                "service_amount": record["service_amount"],
                "tax_amount": record["tax_amount"],
                "grand_total": record["grand_total"],
                "payment_method": record["payment_method"],
                "amount_paid": record["amount_paid"],
                "order_type": record["order_type"],
                "table": record["table"],
                "line_number": record["line_number"],
            }

        order = grouped_orders[order_id]
        order["items"].append(
            {
                "item_name": record["item_name"],
                "unit_price": record["unit_price"],
                "quantity": record["quantity"],
                "subtotal": record["subtotal"],
                "note": record["note"],
            }
        )
        order["gross_total"] += record["subtotal"]
        order["line_number"] = max(order["line_number"], record["line_number"])

        if record["parsed_timestamp"] is not None:
            order["parsed_timestamp"] = record["parsed_timestamp"]
            order["timestamp"] = record["timestamp"]

        order["discount_percent"] = max(order["discount_percent"], record["discount_percent"])
        order["discount_amount"] = max(order["discount_amount"], record["discount_amount"])
        if record["net_order_total"] != order["net_total"]:
            order["net_total"] = record["net_order_total"]

    orders = list(grouped_orders.values())

    for order in orders:
        order["gross_total"] = round(order["gross_total"], 2)

        if order["discount_amount"] == 0.0 and order["discount_percent"] == 0:
            order["net_total"] = order["gross_total"]
        else:
            order["discount_amount"] = round(order["discount_amount"], 2)
            order["net_total"] = round(order["net_total"], 2)

        if order["payment_method"] == NOT_RECORDED:
            # Older orders had no service/tax, so the total is the net total.
            order["grand_total"] = order["net_total"]

        order["total"] = order["grand_total"]

    orders.sort(
        key=lambda order: (
            1 if order["parsed_timestamp"] is not None else 0,
            order["parsed_timestamp"] or datetime.min,
            order["line_number"],
        ),
        reverse=True,
    )

    return orders


def find_orders_for_customer(customer_name):
    normalized_name = normalize_text(customer_name)
    return [
        order
        for order in load_grouped_orders()
        if normalize_text(order["customer_name"]) == normalized_name
    ]


def find_order(order_id):
    for order in load_grouped_orders():
        if order["order_id"] == order_id:
            return order
    return None


def orders_in_period(start_date=None, end_date=None):
    """Orders placed between the dates (inclusive), newest first.

    With no dates, every order. With dates, old records without a timestamp
    are left out because their date is unknown.
    """
    orders = load_grouped_orders()

    if start_date is None and end_date is None:
        return orders

    return [
        order
        for order in orders
        if order["parsed_timestamp"] is not None
        and (start_date is None or order["parsed_timestamp"].date() >= start_date)
        and (end_date is None or order["parsed_timestamp"].date() <= end_date)
    ]


def was_paid(order):
    return order["payment_method"] in (PAYMENT_CASH, PAYMENT_CARD)


def refund_due(order):
    """Money to give back for a cancelled paid order (0 otherwise)."""
    if canonical_status(order["status"]) == STATUS_CANCELLED and was_paid(order):
        return order["grand_total"]
    return 0.0


def change_given(order):
    if order["payment_method"] == PAYMENT_CASH:
        return round(max(order["amount_paid"] - order["grand_total"], 0.0), 2)
    return 0.0


# ================================================================ order status

def canonical_status(status):
    """Map any capitalisation of a known status to its standard spelling."""
    for known in ORDER_STATUSES:
        if normalize_text(known) == normalize_text(status):
            return known
    return status


def get_next_statuses(status):
    return list(NEXT_ORDER_STATUSES.get(canonical_status(status), []))


def is_final_status(status):
    return len(get_next_statuses(status)) == 0


def update_order_status(order_id, new_status):
    """Move an order to new_status, rewriting its lines in orders.txt.

    Raises ValueError if the order doesn't exist or the move isn't allowed.
    Returns the old status.
    """
    order = find_order(order_id)
    if order is None:
        raise ValueError("Order " + order_id + " not found.")

    old_status = canonical_status(order["status"])
    new_status = canonical_status(new_status)

    if new_status not in get_next_statuses(old_status):
        raise ValueError("Cannot change an order from " + old_status + " to " + new_status + ".")

    with open(ORDER_TXT_FILE, "r", encoding="utf-8") as file:
        lines = file.read().splitlines()

    # Line numbers must match load_order_records(), which counts blank lines too.
    for index, line in enumerate(lines):
        parts = line.strip().split("|")

        if len(parts) in (8, 12, 20) and parts[1] == order_id:
            parts[7] = new_status
            lines[index] = "|".join(parts)
        elif len(parts) == 3 and "LEGACY-" + str(index + 1).zfill(5) == order_id:
            parts[2] = new_status
            lines[index] = "|".join(parts)

    _write_lines_atomically(ORDER_TXT_FILE, lines)

    return old_status


# ================================================================ menu history

def append_menu_history(admin_username, action, item_name, old_value, new_value, details):
    fields = [
        get_now_timestamp(),
        admin_username,
        action,
        item_name or "-",
        old_value or "-",
        new_value or "-",
        (details or "-").replace("|", "/"),
    ]
    with open(MENU_HISTORY_TXT_FILE, "a", encoding="utf-8") as file:
        file.write("|".join(fields) + "\n")


def load_menu_history():
    history = []

    if not MENU_HISTORY_TXT_FILE.exists():
        return history

    with open(MENU_HISTORY_TXT_FILE, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            parts = line.strip().split("|")
            if len(parts) != 7:
                continue

            timestamp, admin_username, action, item_name, old_value, new_value, details = parts
            history.append(
                {
                    "timestamp": timestamp,
                    "parsed_timestamp": _parse_timestamp(timestamp),
                    "admin_username": admin_username,
                    "action": action,
                    "item_name": item_name,
                    "old_price": old_value,
                    "new_price": new_value,
                    "details": details,
                    "line_number": line_number,
                }
            )

    history.sort(
        key=lambda entry: (
            1 if entry["parsed_timestamp"] is not None else 0,
            entry["parsed_timestamp"] or datetime.min,
            entry["line_number"],
        ),
        reverse=True,
    )

    return history


# ================================================================ analytics

def _allocate_net_item_revenue(order, item):
    if order["gross_total"] <= 0:
        return 0.0

    if order["discount_amount"] <= 0:
        return item["subtotal"]

    return round(item["subtotal"] * (order["net_total"] / order["gross_total"]), 2)


def calculate_order_analytics(start_date=None, end_date=None):
    """Sales figures for orders placed between start_date and end_date (inclusive)."""
    all_orders = orders_in_period(start_date, end_date)

    status_counts = {status: 0 for status in ORDER_STATUSES}
    for order in all_orders:
        status = canonical_status(order["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    # Money figures only count orders that are finished.
    orders = [order for order in all_orders if canonical_status(order["status"]) == STATUS_COMPLETED]

    total_revenue = 0.0  # sales after discounts, before service and tax
    total_service = 0.0
    total_tax = 0.0
    total_collected = 0.0
    total_items_sold = 0
    item_quantities = defaultdict(int)
    item_revenue = defaultdict(float)

    for order in orders:
        total_revenue += order["net_total"]
        total_service += order["service_amount"]
        total_tax += order["tax_amount"]
        total_collected += order["grand_total"]

        for item in order["items"]:
            total_items_sold += item["quantity"]
            item_quantities[item["item_name"]] += item["quantity"]
            item_revenue[item["item_name"]] += _allocate_net_item_revenue(order, item)

    total_orders = len(orders)
    average_order_value = total_collected / total_orders if total_orders > 0 else 0.0

    top_selling_item = None
    top_revenue_item = None

    if item_quantities:
        item_name, quantity = max(item_quantities.items(), key=lambda entry: (entry[1], entry[0]))
        top_selling_item = {"item_name": item_name, "quantity": quantity}

    if item_revenue:
        item_name, revenue = max(item_revenue.items(), key=lambda entry: (entry[1], entry[0]))
        top_revenue_item = {"item_name": item_name, "revenue": round(revenue, 2)}

    return {
        "total_orders": total_orders,
        "total_revenue": round(total_revenue, 2),
        "total_service": round(total_service, 2),
        "total_tax": round(total_tax, 2),
        "total_collected": round(total_collected, 2),
        "total_items_sold": total_items_sold,
        "average_order_value": round(average_order_value, 2),
        "top_selling_item": top_selling_item,
        "top_revenue_item": top_revenue_item,
        "recent_orders": orders[:5],
        "status_counts": status_counts,
    }
