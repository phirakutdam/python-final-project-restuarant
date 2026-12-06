"""Receipts: build the text for an order and save it to output/receipts/."""
from restaurant import storage

RECEIPTS_DIR = storage.OUTPUT_DIR / "receipts"
RESTAURANT_NAME = "RESTAURANT"
WIDTH = 42


def _money(amount):
    return "$" + format(amount, ".2f")


def _line(label, value=""):
    """Label on the left, value on the right, padded to the receipt width."""
    space = WIDTH - len(label) - len(value)
    if space < 1:
        return label + " " + value
    return label + " " * space + value


def receipt_text(order):
    """The receipt for an order record from storage.load_grouped_orders()."""
    lines = [
        "=" * WIDTH,
        RESTAURANT_NAME.center(WIDTH).rstrip(),
        "Receipt".center(WIDTH).rstrip(),
        "=" * WIDTH,
        "Order:    " + order["order_id"],
        "Date:     " + order["timestamp"],
        "Customer: " + order["customer_name"],
    ]

    if order["order_type"] == storage.ORDER_TYPE_DINE_IN:
        lines.append("Type:     Dine-in, table " + str(order["table"]))
    elif order["order_type"] == storage.ORDER_TYPE_TAKEAWAY:
        lines.append("Type:     Takeaway")

    lines.append("-" * WIDTH)

    for item in order["items"]:
        lines.append(_line(item["item_name"] + " x" + str(item["quantity"]), _money(item["subtotal"])))
        if item["note"]:
            lines.append("  Note: " + item["note"])

    lines.append("-" * WIDTH)
    lines.append(_line("Subtotal", _money(order["gross_total"])))

    if order["discount_amount"] > 0:
        lines.append(
            _line("Loyalty discount " + str(order["discount_percent"]) + "%", "-" + _money(order["discount_amount"]))
        )
    if order["service_amount"] > 0:
        lines.append(_line("Service charge", _money(order["service_amount"])))
    if order["tax_amount"] > 0:
        lines.append(_line("Tax", _money(order["tax_amount"])))

    lines.append(_line("TOTAL", _money(order["grand_total"])))

    if order["payment_method"] == storage.PAYMENT_CASH:
        lines.append(_line("Paid by cash", _money(order["amount_paid"])))
        lines.append(_line("Change", _money(storage.change_given(order))))
    elif order["payment_method"] == storage.PAYMENT_CARD:
        lines.append(_line("Paid by card", _money(order["amount_paid"])))
    else:
        lines.append("Payment: not recorded")

    lines.append("-" * WIDTH)
    lines.append("Status: " + storage.canonical_status(order["status"]))

    refund = storage.refund_due(order)
    if refund > 0:
        lines.append(_line("REFUND DUE (" + order["payment_method"].lower() + ")", _money(refund)))

    lines.append("")
    lines.append("Thank you for your order!".center(WIDTH).rstrip())
    lines.append("=" * WIDTH)

    return "\n".join(lines)


def save_receipt(order):
    """Write the receipt to output/receipts/<order_id>.txt and return the path."""
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RECEIPTS_DIR / (order["order_id"] + ".txt")
    with open(path, "w", encoding="utf-8") as file:
        file.write(receipt_text(order) + "\n")
    return path
