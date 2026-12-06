"""Sales reports: export orders to a CSV file that opens in Excel."""
import csv

from restaurant import storage

REPORTS_DIR = storage.OUTPUT_DIR / "reports"

COLUMNS = [
    "Order ID",
    "Date",
    "Time",
    "Customer",
    "Type",
    "Table",
    "Items",
    "Subtotal",
    "Discount",
    "Service",
    "Tax",
    "Total",
    "Payment",
    "Amount Paid",
    "Status",
]


def _items_text(order):
    parts = []
    for item in order["items"]:
        text = item["item_name"] + " x" + str(item["quantity"])
        if item["note"]:
            text += " (" + item["note"] + ")"
        parts.append(text)
    return "; ".join(parts)


def order_row(order):
    timestamp = order["parsed_timestamp"]
    return [
        order["order_id"],
        timestamp.strftime("%Y-%m-%d") if timestamp else "",
        timestamp.strftime("%H:%M:%S") if timestamp else "",
        order["customer_name"],
        order["order_type"] if order["order_type"] != storage.NOT_RECORDED else "",
        order["table"],
        _items_text(order),
        format(order["gross_total"], ".2f"),
        format(order["discount_amount"], ".2f"),
        format(order["service_amount"], ".2f"),
        format(order["tax_amount"], ".2f"),
        format(order["grand_total"], ".2f"),
        order["payment_method"] if order["payment_method"] != storage.NOT_RECORDED else "",
        format(order["amount_paid"], ".2f") if storage.was_paid(order) else "",
        storage.canonical_status(order["status"]),
    ]


def export_sales_csv(start_date=None, end_date=None):
    """Write every order in the period (oldest first). Returns (path, number_of_orders)."""
    orders = list(reversed(storage.orders_in_period(start_date, end_date)))

    if start_date is None and end_date is None:
        name = "sales_all-time.csv"
    else:
        name = "sales_" + str(start_date) + "_to_" + str(end_date) + ".csv"

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / name

    # utf-8-sig adds a marker so Excel reads the file as UTF-8.
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for order in orders:
            writer.writerow(order_row(order))

    return path, len(orders)
