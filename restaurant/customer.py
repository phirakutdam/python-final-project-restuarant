import sys
from getpass import getpass
from pathlib import Path

if __package__ in (None, ""):
    # Run directly (e.g. an IDE's Run button): make the project folder importable.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from restaurant import receipts
from restaurant import security
from restaurant import storage
from restaurant import ui
from restaurant.storage import normalize_text


menu_items = []
current_order = []  # cart lines: {"name", "price", "quantity", "note"}
signed_in_customer = None  # name typed at sign-in; kept until the customer leaves

MAX_QUANTITY = 100  # most of one item per order


# ================================================================ signing in

def verify_customer_pin(customer_name, allow_create):
    """Ask for the customer's PIN. Returns True if the customer is verified.

    If the name has no PIN yet and allow_create is True, the customer sets one.
    Too many wrong PINs lock the account for a few minutes.
    """
    minutes = security.lock_minutes_left(security.KIND_CUSTOMER, customer_name)
    if minutes > 0:
        ui.error(security.lockout_message(minutes))
        ui.info("A staff member can unlock it sooner.")
        return False

    accounts = security.load_customer_accounts()
    key = normalize_text(customer_name)
    record = accounts.get(key)

    if record is None:
        if not allow_create:
            ui.error("No account found for " + customer_name + ".")
            ui.info("An account (name + PIN) is created at your first checkout.")
            return False

        ui.info("First order under this name. Create a PIN to protect your history and discount.")
        pin_text = getpass("Create a " + str(security.PIN_MIN_LENGTH) + "+ digit PIN: ")

        try:
            pin = security.validate_pin(pin_text)
        except ValueError as error:
            ui.error(str(error))
            return False

        if getpass("Confirm PIN: ").strip() != pin:
            ui.error("PINs do not match.")
            return False

        accounts[key] = security.make_secret_record(pin)
        security.save_customer_accounts(accounts)
        ui.success("PIN created.")
        return True

    pin = getpass("Enter your PIN: ").strip()
    if security.verify_secret(pin, record):
        security.record_successful_login(security.KIND_CUSTOMER, customer_name)
        return True

    now_locked, tries_left = security.record_failed_attempt(security.KIND_CUSTOMER, customer_name)
    if now_locked:
        ui.error(security.lockout_message(security.LOCK_MINUTES))
    else:
        ui.error("Incorrect PIN. " + str(tries_left) + " tr" + ("y" if tries_left == 1 else "ies") + " left.")
    ui.info("Forgot your PIN? Ask a staff member to reset it.")
    return False


def sign_in(allow_create):
    """Return the signed-in customer's name, asking for name + PIN only once per visit."""
    global signed_in_customer

    if signed_in_customer is not None:
        return signed_in_customer

    name_text = ui.ask("Your name: ")
    try:
        customer_name = storage.require_text_value(name_text, "Customer name", "|:")
    except ValueError as error:
        ui.error(str(error))
        return None

    if not verify_customer_pin(customer_name, allow_create):
        return None

    signed_in_customer = customer_name
    ui.success("Signed in as " + customer_name + ".")
    return customer_name


# ================================================================ cart storage

def remember_cart():
    """Save the cart to disk so it survives closing the program."""
    try:
        storage.save_cart(current_order)
    except OSError:
        ui.warning("Could not save your cart to disk. It is kept until you close the program.")


def same_line(line, name, note):
    return normalize_text(line["name"]) == normalize_text(name) and line["note"] == note


def add_to_lines(lines, name, price, quantity, note, announce_cap=True):
    """Add to a matching line (same food and note) or make a new one, never above the limit."""
    for line in lines:
        if same_line(line, name, note):
            if line["quantity"] + quantity > MAX_QUANTITY and announce_cap:
                ui.warning(name + " quantity limited to " + str(MAX_QUANTITY) + ", the most of one item.")
            line["quantity"] = min(line["quantity"] + quantity, MAX_QUANTITY)
            line["price"] = price
            return line
    line = storage.make_cart_line(name, price, quantity, note)
    lines.append(line)
    return line


def refresh_cart_against_menu():
    """Bring the cart up to date with the menu.

    Renamed foods follow their new name, changed prices are updated, and
    foods that were deleted or are sold out are removed. Returns True if
    anything changed.
    """
    global current_order

    menu = storage.load_menu_items()
    by_name = {normalize_text(item["name"]): item for item in menu}
    menu_names = [item["name"] for item in menu]
    renames = storage.load_menu_renames()

    refreshed = []
    changed = False

    for line in current_order:
        current_name = storage.resolve_menu_name(line["name"], menu_names, renames)

        if current_name is None:
            ui.warning("Removed " + line["name"] + ": it is no longer on the menu.")
            changed = True
            continue

        item = by_name[normalize_text(current_name)]

        if not item["available"]:
            ui.warning("Removed " + current_name + ": it is sold out right now.")
            changed = True
            continue

        if normalize_text(current_name) != normalize_text(line["name"]):
            ui.info(line["name"] + " is now called " + current_name + ".")
            changed = True

        if item["price"] != line["price"]:
            ui.warning(
                current_name + " price changed from " + ui.money(line["price"]) + " to " + ui.money(item["price"]) + "."
            )
            changed = True

        # A rename can make two cart lines the same food: add_to_lines merges them.
        add_to_lines(refreshed, current_name, item["price"], line["quantity"], line["note"])

    if refreshed != current_order:
        changed = True

    current_order = refreshed
    if changed:
        remember_cart()
    return changed


def offer_saved_cart():
    """If a cart was saved last time, ask whether to keep it."""
    global current_order

    if len(current_order) > 0:
        return

    saved = storage.load_cart()
    if len(saved) == 0:
        return

    count = sum(line["quantity"] for line in saved)
    total = sum(line["price"] * line["quantity"] for line in saved)

    print()
    ui.info("A saved cart from last time was found: " + str(count) + " item(s), " + ui.money(total) + ".")

    if ui.confirm("Continue with this cart? (y/n): "):
        current_order = saved
        refresh_cart_against_menu()
        ui.success("Cart restored.")
    else:
        try:
            storage.clear_saved_cart()
        except OSError:
            pass
        ui.warning("Saved cart discarded.")


def cart_total():
    return sum(line["price"] * line["quantity"] for line in current_order)


def cart_item_count():
    return sum(line["quantity"] for line in current_order)


# ================================================================ main menu

def main():
    customer_menu()
    print("Goodbye!")


def customer_menu():
    global current_order
    global signed_in_customer

    offer_saved_cart()

    while True:
        ui.title("CUSTOMER MENU")

        status_parts = []
        if signed_in_customer is not None:
            status_parts.append("Signed in: " + signed_in_customer)
        if len(current_order) > 0:
            status_parts.append("Cart: " + str(cart_item_count()) + " item(s), " + ui.money(cart_total()))
        if status_parts:
            ui.info(ui.sym("mid").join(status_parts))

        ui.menu(
            [
                ("1", "Browse Menu & Order", "by category"),
                ("2", "My Cart", "change quantity, notes, remove"),
                ("3", "Checkout & Pay", "dine-in or takeaway, cash or card"),
                ("4", "My Orders", "status, receipts, cancel"),
                ("0", "Back" if signed_in_customer is None else "Back & Sign out"),
            ]
        )

        choice = ui.ask("Enter choice: ").strip()

        if choice == "1":
            browse_and_order()
        elif choice == "2":
            my_cart()
        elif choice == "3":
            checkout()
        elif choice == "4":
            my_orders()
        elif choice == "0":
            if len(current_order) > 0:
                # Keep the cart on disk but off the screen, so the next person
                # at this terminal is asked before seeing it.
                remember_cart()
                ui.info("Your cart is saved and will be offered next time.")
                current_order = []
            if signed_in_customer is not None:
                ui.info("Signed out " + signed_in_customer + ".")
                signed_in_customer = None
            return
        else:
            ui.error("Invalid choice.")


# ================================================================ browsing and ordering

def show_menu():
    """Print the menu by category. Returns the items in the order they are numbered."""
    global menu_items
    menu_items = storage.load_menu_items()

    ui.section("Menu")
    if len(menu_items) == 0:
        ui.warning("No menu items available.")
        return []

    display = storage.items_in_display_order(menu_items)
    ui.menu_table(display)
    return display


def ask_quantity(prompt, allow_zero=False):
    """Ask for a quantity. Returns an int, or None if invalid."""
    try:
        quantity = int(ui.ask(prompt))
    except ValueError:
        ui.error("Invalid quantity.")
        return None

    if quantity < (0 if allow_zero else 1):
        ui.error("Quantity cannot be negative." if allow_zero else "Quantity must be at least 1.")
        return None
    if quantity > MAX_QUANTITY:
        ui.error("You can order at most " + str(MAX_QUANTITY) + " of one item.")
        return None
    return quantity


def ask_note(prompt):
    """Ask for an optional kitchen note. Returns the note ('' for none) or None if invalid."""
    try:
        return storage.optional_text(ui.ask(prompt), "Note", storage.MAX_NOTE_LENGTH)
    except ValueError as error:
        ui.error(str(error))
        return None


def browse_and_order():
    display = show_menu()
    if len(display) == 0:
        return

    # Bring the cart up to date first (renames, prices), so lines merge correctly.
    refresh_cart_against_menu()

    while True:
        choice_text = ui.ask("Item number to add (Enter to finish): ").strip()
        if choice_text == "":
            return

        try:
            choice = int(choice_text)
            if choice < 1 or choice > len(display):
                ui.error("Invalid item number.")
                continue
        except ValueError:
            ui.error("Invalid input.")
            continue

        item = display[choice - 1]
        if not item["available"]:
            ui.error(item["name"] + " is sold out right now.")
            continue

        quantity = ask_quantity("Quantity: ")
        if quantity is None:
            continue

        note = ask_note("Note for the kitchen (optional, Enter to skip): ")
        if note is None:
            continue

        existing = next((line for line in current_order if same_line(line, item["name"], note)), None)
        if existing is not None and existing["quantity"] + quantity > MAX_QUANTITY:
            ui.error(
                "You already have " + str(existing["quantity"]) + " " + item["name"]
                + ". The most you can order of one item is " + str(MAX_QUANTITY) + "."
            )
            continue

        line = add_to_lines(current_order, item["name"], item["price"], quantity, note)
        remember_cart()

        if existing is not None:
            ui.success(str(quantity) + " more " + item["name"] + " added. You now have " + str(line["quantity"]) + " in your cart.")
        else:
            ui.success(str(quantity) + " " + item["name"] + "(s) added to your order.")


# ================================================================ cart

def show_cart_table():
    rows = []
    for number, line in enumerate(current_order, start=1):
        rows.append(
            [
                str(number),
                line["name"],
                str(line["quantity"]),
                ui.money(line["price"]),
                ui.money(line["price"] * line["quantity"]),
            ]
        )
        if line["note"]:
            rows.append(["", ui.cell("  note: " + line["note"], ui.DIM), "", "", ""])

    ui.table(
        ["#", "Item", "Qty", "Price", "Subtotal"],
        rows,
        align="rlrrr",
        footer=[["", "Total", "", "", ui.money(cart_total())]],
    )


def view_cart():
    ui.section("Your Cart")
    refresh_cart_against_menu()
    if len(current_order) == 0:
        ui.warning("No items in your order.")
        return

    show_cart_table()


def pick_cart_line(prompt):
    """Ask for a cart line number (the cart is already on screen). Returns an index or None."""
    try:
        choice = int(ui.ask(prompt))
        if choice < 1 or choice > len(current_order):
            ui.error("Invalid item number.")
            return None
    except ValueError:
        ui.error("Invalid input.")
        return None

    return choice - 1


def my_cart():
    while True:
        view_cart()
        if len(current_order) == 0:
            return

        print()
        ui.menu(
            [
                ("1", "Change Quantity"),
                ("2", "Edit Note"),
                ("3", "Remove Item"),
                ("0", "Back"),
            ]
        )
        choice = ui.ask("Enter choice: ").strip()

        if choice == "1":
            change_quantity()
        elif choice == "2":
            edit_note()
        elif choice == "3":
            remove_item()
        elif choice == "0":
            return
        else:
            ui.error("Invalid choice.")


def change_quantity():
    index = pick_cart_line("Item number to change: ")
    if index is None:
        return

    line = current_order[index]
    quantity = ask_quantity("New quantity for " + line["name"] + " (0 to remove): ", allow_zero=True)
    if quantity is None:
        return

    if quantity == 0:
        if not ui.confirm("Remove " + line["name"] + " from your cart? (y/n): "):
            ui.warning("Cart not changed.")
            return
        current_order.pop(index)
        remember_cart()
        ui.success("Removed " + line["name"] + " from order.")
        return

    if quantity == line["quantity"]:
        ui.warning("Quantity unchanged.")
        return

    old_quantity = line["quantity"]
    line["quantity"] = quantity
    remember_cart()
    ui.success(line["name"] + " quantity changed from " + str(old_quantity) + " to " + str(quantity) + ".")


def edit_note():
    index = pick_cart_line("Item number to add or change a note: ")
    if index is None:
        return

    line = current_order.pop(index)
    note = ask_note("Note for " + line["name"] + " (Enter to clear): ")
    if note is None:
        current_order.insert(index, line)
        return

    if note == line["note"]:
        current_order.insert(index, line)
        ui.warning("Note unchanged.")
        return

    # If another line already has this food with the same note, they merge.
    merged_into = next((other for other in current_order if same_line(other, line["name"], note)), None)
    if merged_into is not None:
        add_to_lines(current_order, line["name"], line["price"], line["quantity"], note)
        ui.info("Merged with the other " + line["name"] + " line that has the same note.")
    else:
        line["note"] = note
        current_order.insert(index, line)

    remember_cart()
    ui.success("Note cleared." if note == "" else "Note saved.")


def remove_item():
    index = pick_cart_line("Item number to remove: ")
    if index is None:
        return

    removed = current_order.pop(index)
    remember_cart()
    ui.success("Removed " + removed["name"] + " from order.")


# ================================================================ checkout and payment

def ask_order_type():
    """Returns (order_type, table) or None if cancelled/invalid."""
    print()
    ui.menu([("1", "Dine-in"), ("2", "Takeaway")])
    choice = ui.ask("Dine-in or takeaway? ").strip()

    if choice == "1":
        try:
            return storage.ORDER_TYPE_DINE_IN, storage.parse_table(ui.ask("Table number: "))
        except ValueError as error:
            ui.error(str(error))
            return None
    if choice == "2":
        return storage.ORDER_TYPE_TAKEAWAY, None

    ui.error("Invalid choice.")
    return None


def take_payment(grand_total):
    """Ask how the customer pays. Returns (method, amount_paid) or None if cancelled."""
    print()
    ui.menu([("1", "Cash"), ("2", "Card"), ("0", "Cancel")])
    choice = ui.ask("Payment method: ").strip()

    if choice == "1":
        while True:
            text = ui.ask("Cash given (total " + ui.money(grand_total) + ", Enter to cancel): ").strip()
            if text == "":
                return None
            try:
                amount = storage.parse_price(text)
            except ValueError as error:
                ui.error(str(error).replace("Price", "Amount").replace("price", "amount"))
                continue
            if amount < grand_total:
                ui.error("Not enough. The total is " + ui.money(grand_total) + ".")
                continue
            ui.success("Change: " + ui.money(round(amount - grand_total, 2)))
            return storage.PAYMENT_CASH, amount

    if choice == "2":
        ui.success("Card payment of " + ui.money(grand_total) + " approved.")
        return storage.PAYMENT_CARD, grand_total

    if choice != "0":
        ui.error("Invalid choice.")
    return None


def checkout():
    global current_order

    if len(current_order) == 0:
        ui.warning("Your order is empty.")
        return

    ui.section("Checkout")

    if refresh_cart_against_menu():
        ui.info("Your order was updated to match the current menu.")

    if len(current_order) == 0:
        ui.warning("Your order is now empty.")
        return

    show_cart_table()

    order_type = ask_order_type()
    if order_type is None:
        ui.warning("Checkout cancelled. Your cart is still saved.")
        return
    order_type, table = order_type

    customer_name = sign_in(allow_create=True)
    if customer_name is None:
        ui.warning("Checkout cancelled. Your cart is still saved.")
        return

    summary = storage.build_checkout_summary(customer_name, current_order)

    rows = [
        ("Previous orders", str(summary["prior_orders"])),
        ("This order number", str(summary["order_number"])),
        ("Subtotal", ui.money(summary["gross_total"])),
    ]

    discount_text = str(summary["discount_percent"]) + "%"
    if summary["discount_amount"] > 0:
        discount_text += " (-" + ui.money(summary["discount_amount"]) + ")"
        rows.append(("Loyalty discount", ui.cell(discount_text, ui.MAGENTA, ui.BOLD)))
    else:
        rows.append(("Loyalty discount", discount_text))

    if summary["service_amount"] > 0:
        rows.append(("Service " + format(summary["service_percent"], "g") + "%", ui.money(summary["service_amount"])))
    if summary["tax_amount"] > 0:
        rows.append(("Tax " + format(summary["tax_percent"], "g") + "%", ui.money(summary["tax_amount"])))

    rows.append(("Final total", ui.cell(ui.money(summary["grand_total"]), ui.GREEN, ui.BOLD)))
    rows.append(("Order type", order_type + (", table " + str(table) if table is not None else "")))

    print()
    ui.pairs(rows)
    print()

    if not ui.confirm("Place order and pay? (y/n): "):
        ui.warning("Checkout cancelled. Your cart is still saved.")
        return

    payment = take_payment(summary["grand_total"])
    if payment is None:
        ui.warning("Payment cancelled. Your cart is still saved.")
        return
    method, amount_paid = payment

    try:
        order_id, _ = storage.append_order_history(
            customer_name, current_order, summary, method, amount_paid, order_type, table
        )
    except OSError:
        ui.error("Could not save your order. Please ask a staff member.")
        return

    current_order = []
    remember_cart()  # empty cart: removes the saved copy

    order = storage.find_order(order_id)
    ui.success("Thank you! Your order is confirmed.")
    ui.print_receipt(receipts.receipt_text(order))

    try:
        path = receipts.save_receipt(order)
        ui.info("Receipt saved to " + str(path.relative_to(storage.PROJECT_DIR)))
    except OSError:
        ui.warning("Could not save the receipt file.")

    ui.info("Order status: " + ui.status(storage.STATUS_PENDING) + ". Follow it under 'My Orders'.")


# ================================================================ my orders

def my_orders():
    customer_name = sign_in(allow_create=False)
    if customer_name is None:
        return

    while True:
        orders = storage.find_orders_for_customer(customer_name)

        ui.section("My Orders")
        if len(orders) == 0:
            ui.warning("No order history found for " + customer_name + ".")
            return

        for number, order in enumerate(orders, start=1):
            ui.order_card(order, number)

        print()
        ui.menu([("1", "View Receipt"), ("2", "Cancel a Pending Order"), ("0", "Back")])
        choice = ui.ask("Enter choice: ").strip()

        if choice == "1":
            order = pick_order(orders, "Order number for the receipt: ")
            if order is not None:
                ui.print_receipt(receipts.receipt_text(order))
        elif choice == "2":
            cancel_my_order(orders)
        elif choice == "0":
            return
        else:
            ui.error("Invalid choice.")


def pick_order(orders, prompt):
    try:
        choice = int(ui.ask(prompt))
        if choice < 1 or choice > len(orders):
            ui.error("Invalid order number.")
            return None
    except ValueError:
        ui.error("Invalid input.")
        return None
    return orders[choice - 1]


def cancel_my_order(orders):
    if not any(storage.canonical_status(order["status"]) == storage.STATUS_PENDING for order in orders):
        ui.warning("You have no pending orders. Orders being prepared can only be cancelled by staff.")
        return

    order = pick_order(orders, "Order number to cancel: ")
    if order is None:
        return

    if storage.canonical_status(order["status"]) != storage.STATUS_PENDING:
        ui.error("Only pending orders can be cancelled. This one is " + order["status"] + "; please ask a staff member.")
        return

    if not ui.confirm("Cancel order " + order["order_id"] + "? (y/n): "):
        ui.warning("Order not changed.")
        return

    try:
        storage.update_order_status(order["order_id"], storage.STATUS_CANCELLED)
    except (ValueError, OSError) as error:
        ui.error("Could not cancel the order: " + str(error))
        return

    ui.success("Order " + order["order_id"] + " cancelled.")
    if storage.was_paid(order):
        ui.info(
            "Refund due: " + ui.money(order["grand_total"]) + " (" + order["payment_method"].lower()
            + "). Please collect it at the counter."
        )


if __name__ == "__main__":
    # Run from the project folder with: python -m restaurant.customer
    ui.run(main)
