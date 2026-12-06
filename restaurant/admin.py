import sys
from datetime import date
from datetime import timedelta
from getpass import getpass
from pathlib import Path

if __package__ in (None, ""):
    # Run directly (e.g. an IDE's Run button): make the project folder importable.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from restaurant import receipts
from restaurant import reports
from restaurant import security
from restaurant import storage
from restaurant import ui
from restaurant.storage import normalize_text


admin_account = {}
menu_items = []
current_admin_username = ""

MAX_CATEGORY_LENGTH = 30


# ================================================================ login

def main(standalone=True):
    """Admin login screen.

    standalone=False when opened from main.py: the exit option then reads
    "Back" and returns to the role menu without saying goodbye.
    """
    global admin_account
    global menu_items

    admin_account = security.load_admin_accounts()
    menu_items = storage.load_menu_items()
    exit_label = "Exit" if standalone else "Back"

    while True:
        ui.title("ADMIN SYSTEM")

        if len(admin_account) == 0:
            # First run only: no admins exist yet, so allow creating the first one.
            ui.warning("No admin accounts exist yet.")
            ui.menu([("1", "Create First Admin Account"), ("0", exit_label)])

            choice = ui.ask("Choose: ").strip()

            if choice == "1":
                signup()
            elif choice == "0":
                break
            else:
                ui.error("Invalid choice.")
            continue

        ui.menu([("1", "Login"), ("0", exit_label)])

        choice = ui.ask("Choose: ").strip()

        if choice == "1":
            if login():
                admin_menu()
        elif choice == "0":
            break
        else:
            ui.error("Invalid choice.")

    if standalone:
        print("Goodbye!")


def login():
    global current_admin_username
    global admin_account

    username = ui.ask("Username: ").strip()

    minutes = security.lock_minutes_left(security.KIND_ADMIN, username)
    if minutes > 0:
        ui.error(security.lockout_message(minutes))
        return False

    password = getpass("Password: ").strip()

    if username == "" or password == "":
        ui.error("Username and password cannot be blank.")
        return False

    admin_account = security.load_admin_accounts()
    record = admin_account.get(username)

    if record is not None and security.verify_secret(password, record):
        if "plain" in record:
            # Upgrade an old plain-text password to a salted hash.
            admin_account[username] = security.make_secret_record(password)
            security.save_admin_accounts(admin_account)
        security.record_successful_login(security.KIND_ADMIN, username)
        current_admin_username = username
        ui.success("Login successful.")
        return True

    now_locked, tries_left = security.record_failed_attempt(security.KIND_ADMIN, username)
    if now_locked:
        ui.error(security.lockout_message(security.LOCK_MINUTES))
    else:
        ui.error("Invalid login. " + str(tries_left) + " tr" + ("y" if tries_left == 1 else "ies") + " left.")
    return False


def ask_new_password(prompt="Create password: "):
    """Ask for a new password twice. Returns it, or None if invalid."""
    password_text = getpass(prompt)
    confirm_text = getpass("Confirm password: ")

    try:
        password = storage.require_text_value(password_text, "Password", "|:")
    except ValueError as error:
        ui.error(str(error))
        return None

    if password != confirm_text.strip():
        ui.error("Passwords do not match.")
        return None

    return password


def signup():
    global admin_account

    admin_account = security.load_admin_accounts()
    username_text = ui.ask("Create username: ")

    try:
        username = storage.require_text_value(username_text, "Username", "|:")
    except ValueError as error:
        ui.error(str(error))
        return

    if username in admin_account:
        ui.error("Username already exists.")
        return

    password = ask_new_password()
    if password is None:
        return

    admin_account[username] = security.make_secret_record(password)
    security.save_admin_accounts(admin_account)
    ui.success("Account created.")


# ================================================================ menus

def run_submenu(title, options, before=None):
    """Show a sub-menu until 0 (Back). options: [(key, label, function)]."""
    actions = {key: function for key, _, function in options}

    while True:
        ui.title(title)
        if before is not None:
            before()
        ui.menu([(key, label) for key, label, _ in options] + [("0", "Back")])

        choice = ui.ask("Enter choice: ").strip()

        if choice == "0":
            return
        if choice in actions:
            actions[choice]()
        else:
            ui.error("Invalid choice.")


def admin_menu():
    global current_admin_username

    while True:
        ui.title("ADMIN MENU")

        open_count = sum(1 for order in storage.load_grouped_orders() if not storage.is_final_status(order["status"]))
        ui.info(
            "Logged in as " + current_admin_username + ui.sym("mid") + str(open_count)
            + " open order" + ("" if open_count == 1 else "s") + " in the kitchen queue"
        )

        ui.menu(
            [
                ("1", "Menu Management", "view, add, edit, sold out, delete"),
                ("2", "Kitchen & Orders", "queue, status, history, receipts"),
                ("3", "Reports", "analytics by date, export CSV"),
                ("4", "Accounts", "admins, customer PINs, unlock"),
                ("5", "Settings", "tax and service charge"),
                "",
                ("0", "Logout"),
            ]
        )

        choice = ui.ask("Enter choice: ").strip()

        if choice == "1":
            menu_management_menu()
        elif choice == "2":
            kitchen_menu()
        elif choice == "3":
            reports_menu()
        elif choice == "4":
            accounts_menu()
        elif choice == "5":
            settings_menu()
        elif choice == "0":
            current_admin_username = ""
            ui.success("Logged out.")
            return
        else:
            ui.error("Invalid choice.")


def menu_management_menu():
    run_submenu(
        "MENU MANAGEMENT",
        [
            ("1", "View Menu", view_menu),
            ("2", "Add Food", add_food),
            ("3", "Edit Food", edit_food),
            ("4", "Mark Sold Out / Available", toggle_sold_out),
            ("5", "Delete Food", delete_food),
            ("6", "Create New Menu", create_new_menu),
            ("7", "Remove Menu", remove_menu),
            ("8", "Menu History", view_menu_history),
        ],
    )


def kitchen_menu():
    run_submenu(
        "KITCHEN & ORDERS",
        [
            ("1", "Kitchen Queue (update status)", kitchen_queue),
            ("2", "Order History", view_order_history),
            ("3", "View Receipt", view_receipt),
        ],
    )


def reports_menu():
    run_submenu(
        "REPORTS",
        [
            ("1", "Analytics", view_analytics),
            ("2", "Export Sales CSV", export_sales),
        ],
    )


def accounts_menu():
    run_submenu(
        "ACCOUNTS",
        [
            ("1", "Create Admin Account", signup),
            ("2", "Change My Password", change_my_password),
            ("3", "Remove Admin", remove_admin),
            ("4", "Reset Customer PIN", reset_customer_pin),
            ("5", "Unlock Account", unlock_account),
        ],
    )


def settings_menu():
    def show_settings():
        settings = storage.load_settings()
        ui.pairs(
            [
                ("Tax", format(settings["tax_percent"], "g") + "%"),
                ("Service charge", format(settings["service_percent"], "g") + "%"),
            ]
        )
        print()

    run_submenu(
        "SETTINGS",
        [
            ("1", "Set Tax %", lambda: set_percent("tax_percent", "Tax")),
            ("2", "Set Service Charge %", lambda: set_percent("service_percent", "Service charge")),
        ],
        before=show_settings,
    )


# ================================================================ menu management

def view_menu():
    """Show the menu by category. Returns the items in the order they are numbered."""
    global menu_items
    menu_items = storage.load_menu_items()

    ui.section("Menu")
    if len(menu_items) == 0:
        ui.warning("No menu items available.")
        return []

    display = storage.items_in_display_order(menu_items)
    ui.menu_table(display)
    return display


def ask_price(prompt):
    """Ask for a price. Returns it rounded to cents, or None if invalid."""
    try:
        return storage.parse_price(ui.ask(prompt))
    except ValueError as error:
        ui.error(str(error))
        return None


def ask_category(items, default):
    """Pick an existing category by number or type a new one. Returns it, or None if invalid."""
    categories = storage.menu_categories(items)

    if categories:
        ui.menu([(str(number), category) for number, category in enumerate(categories, start=1)])

    text = ui.ask("Category number or new name (Enter = " + default + "): ").strip()

    if text == "":
        return default
    if text.isdigit():
        number = int(text)
        if 1 <= number <= len(categories):
            return categories[number - 1]
        ui.error("Invalid category number.")
        return None

    try:
        category = storage.require_text_value(text, "Category")
    except ValueError as error:
        ui.error(str(error))
        return None
    if len(category) > MAX_CATEGORY_LENGTH:
        ui.error("Category can be at most " + str(MAX_CATEGORY_LENGTH) + " characters.")
        return None

    return storage.match_category(items, category)


def ask_description(prompt):
    try:
        return storage.optional_text(ui.ask(prompt), "Description", storage.MAX_DESCRIPTION_LENGTH)
    except ValueError as error:
        ui.error(str(error))
        return None


def pick_menu_item(prompt):
    """Show the menu and ask for an item number. Returns its index in menu_items, or None."""
    display = view_menu()
    if len(display) == 0:
        return None

    try:
        choice = int(ui.ask(prompt))
        if choice < 1 or choice > len(display):
            ui.error("Invalid item number.")
            return None
    except ValueError:
        ui.error("Invalid input.")
        return None

    return menu_items.index(display[choice - 1])


def add_food():
    global menu_items

    ui.section("Add Food")
    name_text = ui.ask("Food name: ")

    try:
        name = storage.require_text_value(name_text, "Food name")
    except ValueError as error:
        ui.error(str(error))
        return

    menu_items = storage.load_menu_items()
    if storage.menu_has_item_named(menu_items, name):
        ui.error("A menu item named '" + name + "' already exists.")
        return

    price = ask_price("Price: ")
    if price is None:
        return

    category = ask_category(menu_items, storage.DEFAULT_CATEGORY)
    if category is None:
        return

    description = ask_description("Short description (optional, Enter to skip): ")
    if description is None:
        return

    menu_items.append(storage.make_menu_item(name, price, category, True, description))
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "ADD", name, "-", format(price, ".2f"), "Added to " + category + "."
    )
    ui.success("Food added.")


def edit_food():
    index = pick_menu_item("Item number to edit: ")
    if index is None:
        return

    item = menu_items[index]
    print()
    ui.pairs(
        [
            ("Name", item["name"]),
            ("Price", ui.money(item["price"])),
            ("Category", item["category"]),
            ("Description", item["description"] or "-"),
        ]
    )
    print()
    ui.menu([("1", "Name"), ("2", "Price"), ("3", "Category"), ("4", "Description"), ("0", "Back")])
    choice = ui.ask("What do you want to change? ").strip()

    if choice == "1":
        rename_food(index)
    elif choice == "2":
        change_price(index)
    elif choice == "3":
        change_category(index)
    elif choice == "4":
        change_description(index)
    elif choice != "0":
        ui.error("Invalid choice.")


def rename_food(index):
    old_name = menu_items[index]["name"]
    name_text = ui.ask("New name for " + old_name + ": ")

    try:
        new_name = storage.require_text_value(name_text, "Food name")
    except ValueError as error:
        ui.error(str(error))
        return

    if new_name == old_name:
        ui.warning("Name unchanged.")
        return

    if storage.menu_has_item_named(menu_items, new_name, skip_index=index):
        ui.error("A menu item named '" + new_name + "' already exists.")
        return

    menu_items[index]["name"] = new_name
    storage.save_menu_items(menu_items)
    # Lets saved carts that still use the old name find the food.
    storage.record_menu_rename(old_name, new_name)
    storage.append_menu_history(
        current_admin_username, "RENAME", new_name, "-", "-",
        "Renamed from '" + old_name + "' to '" + new_name + "'.",
    )
    ui.success("Renamed " + old_name + " to " + new_name + ".")


def change_price(index):
    item = menu_items[index]
    new_price = ask_price("New price for " + item["name"] + ": ")
    if new_price is None:
        return

    old_price = item["price"]
    item["price"] = new_price
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "EDIT_PRICE", item["name"],
        format(old_price, ".2f"), format(new_price, ".2f"), "Updated item price.",
    )
    ui.success("Price updated.")


def change_category(index):
    item = menu_items[index]
    category = ask_category(menu_items, item["category"])
    if category is None:
        return

    if category == item["category"]:
        ui.warning("Category unchanged.")
        return

    old_category = item["category"]
    item["category"] = category
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "EDIT_CATEGORY", item["name"], old_category, category, "Moved to " + category + "."
    )
    ui.success(item["name"] + " moved to " + category + ".")


def change_description(index):
    item = menu_items[index]
    description = ask_description("New description for " + item["name"] + " (Enter to clear): ")
    if description is None:
        return

    item["description"] = description
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "EDIT_DESCRIPTION", item["name"], "-", "-",
        "Description cleared." if description == "" else "Description updated.",
    )
    ui.success("Description cleared." if description == "" else "Description updated.")


def toggle_sold_out():
    index = pick_menu_item("Item number to mark sold out / available: ")
    if index is None:
        return

    item = menu_items[index]
    item["available"] = not item["available"]
    storage.save_menu_items(menu_items)

    if item["available"]:
        storage.append_menu_history(current_admin_username, "AVAILABLE", item["name"], "-", "-", "Back on sale.")
        ui.success(item["name"] + " is available again.")
    else:
        storage.append_menu_history(current_admin_username, "SOLD_OUT", item["name"], "-", "-", "Marked sold out.")
        ui.success(item["name"] + " is marked sold out. Customers can't order it until you mark it available.")


def delete_food():
    index = pick_menu_item("Item number to delete: ")
    if index is None:
        return

    if not ui.confirm("Delete " + menu_items[index]["name"] + " from the menu? (y/n): "):
        ui.warning("Cancelled.")
        return

    removed = menu_items.pop(index)
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "DELETE", removed["name"], format(removed["price"], ".2f"), "-", "Deleted menu item."
    )
    ui.success("Deleted " + removed["name"] + ".")


def create_new_menu():
    global menu_items

    ui.section("Create New Menu")
    ui.info("Enter the new menu. The current menu stays until you confirm at the end.")

    # Build the new menu in memory; the saved menu is untouched until confirmed.
    new_items = []

    while True:
        name_text = ui.ask("Food name (or type 'done'): ")
        if name_text.strip().lower() == "done":
            break

        try:
            name = storage.require_text_value(name_text, "Food name")
        except ValueError as error:
            ui.error(str(error))
            continue

        if storage.menu_has_item_named(new_items, name):
            ui.error("'" + name + "' is already in the new menu.")
            continue

        price = ask_price("Price: ")
        if price is None:
            continue

        category = ask_category(new_items, storage.DEFAULT_CATEGORY)
        if category is None:
            continue

        new_items.append(storage.make_menu_item(name, price, category))
        ui.success("Item added.")

    if len(new_items) == 0:
        ui.warning("No items entered. Current menu kept.")
        return

    ui.section("New Menu")
    ui.menu_table(storage.items_in_display_order(new_items))

    if not ui.confirm("Replace the current menu with these " + str(len(new_items)) + " items? (y/n): "):
        ui.warning("Cancelled. Current menu kept.")
        return

    menu_items = new_items
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "CREATE_MENU", "Menu", "-", "-",
        "Created new menu with " + str(len(menu_items)) + " items.",
    )
    ui.success("New menu saved.")


def remove_menu():
    global menu_items

    menu_items = storage.load_menu_items()

    if len(menu_items) == 0:
        ui.warning("The menu is already empty.")
        return

    if not ui.confirm("Are you sure you want to remove all " + str(len(menu_items)) + " menu items? (y/n): "):
        ui.warning("Cancelled.")
        return

    removed_count = len(menu_items)
    menu_items = []
    storage.save_menu_items(menu_items)
    storage.append_menu_history(
        current_admin_username, "REMOVE_MENU", "Menu", "-", "-",
        "Removed " + str(removed_count) + " items from the menu.",
    )
    ui.success("Menu removed.")


def view_menu_history():
    history = storage.load_menu_history()

    ui.section("Menu History")
    if len(history) == 0:
        ui.warning("No menu history available.")
        return

    ui.table(
        ["Time", "Admin", "Action", "Item", "Old", "New", "Details"],
        [
            [
                entry["timestamp"],
                entry["admin_username"],
                ui.cell(entry["action"], ui.MAGENTA),
                entry["item_name"],
                entry["old_price"],
                entry["new_price"],
                entry["details"],
            ]
            for entry in history
        ],
        align="llllrrl",
    )


# ================================================================ kitchen and orders

def order_type_text(order):
    if order["order_type"] == storage.ORDER_TYPE_DINE_IN:
        return "Table " + str(order["table"])
    if order["order_type"] == storage.ORDER_TYPE_TAKEAWAY:
        return "Takeaway"
    return "-"


def items_text(order):
    parts = []
    for item in order["items"]:
        text = item["item_name"] + " x" + str(item["quantity"])
        if item["note"]:
            text += " (" + item["note"] + ")"
        parts.append(text)
    return ", ".join(parts)


def kitchen_queue():
    # Open orders, oldest first, so the kitchen works through them in order.
    open_orders = [
        order for order in storage.load_grouped_orders() if not storage.is_final_status(order["status"])
    ]
    open_orders.reverse()

    ui.section("Kitchen Queue")
    if len(open_orders) == 0:
        ui.info("No open orders. Everything is Completed or Cancelled.")
        return

    ui.table(
        ["#", "Status", "Time", "Customer", "Where", "Items", "Total"],
        [
            [
                str(number),
                ui.status_cell(order["status"]),
                order["timestamp"],
                order["customer_name"],
                order_type_text(order),
                items_text(order),
                ui.money(order["grand_total"]),
            ]
            for number, order in enumerate(open_orders, start=1)
        ],
        align="rlllllr",
    )

    choice_text = ui.ask("Order number to update (or press Enter to go back): ").strip()
    if choice_text == "":
        return

    try:
        choice = int(choice_text)
        if choice < 1 or choice > len(open_orders):
            ui.error("Invalid order number.")
            return
    except ValueError:
        ui.error("Invalid input.")
        return

    order = open_orders[choice - 1]
    next_statuses = storage.get_next_statuses(order["status"])

    print()
    ui.info("Current status: " + ui.status(order["status"]))
    ui.menu([(str(number), ui.status(status)) for number, status in enumerate(next_statuses, start=1)])

    status_text = ui.ask("Choose new status: ").strip()

    try:
        status_choice = int(status_text)
        if status_choice < 1 or status_choice > len(next_statuses):
            ui.error("Invalid choice.")
            return
    except ValueError:
        ui.error("Invalid input.")
        return

    new_status = next_statuses[status_choice - 1]

    if new_status == storage.STATUS_CANCELLED:
        if not ui.confirm("Cancelling cannot be undone. Cancel this order? (y/n): "):
            ui.warning("Order not changed.")
            return

    try:
        old_status = storage.update_order_status(order["order_id"], new_status)
    except (ValueError, OSError) as error:
        ui.error("Could not update order: " + str(error))
        return

    ui.success("Order " + order["order_id"] + " moved from " + old_status + " to " + new_status + ".")

    if new_status == storage.STATUS_CANCELLED and storage.was_paid(order):
        ui.info("Refund due: " + ui.money(order["grand_total"]) + " (" + order["payment_method"].lower() + ").")


def view_order_history():
    orders = storage.load_grouped_orders()

    ui.section("Order History")
    if len(orders) == 0:
        ui.warning("No order history available.")
        return

    for number, order in enumerate(orders, start=1):
        ui.order_card(order, number, show_customer=True)


def view_receipt():
    orders = storage.load_grouped_orders()

    ui.section("Receipts")
    if len(orders) == 0:
        ui.warning("No orders yet.")
        return

    ui.table(
        ["#", "Time", "Customer", "Total", "Status"],
        [
            [str(number), order["timestamp"], order["customer_name"], ui.money(order["grand_total"]), ui.status_cell(order["status"])]
            for number, order in enumerate(orders, start=1)
        ],
        align="rllrl",
    )

    choice_text = ui.ask("Order number (or press Enter to go back): ").strip()
    if choice_text == "":
        return

    try:
        choice = int(choice_text)
        if choice < 1 or choice > len(orders):
            ui.error("Invalid order number.")
            return
    except ValueError:
        ui.error("Invalid input.")
        return

    ui.print_receipt(receipts.receipt_text(orders[choice - 1]))


# ================================================================ reports

def ask_period(title):
    """Ask which dates to report on. Returns (start, end, label) or None if invalid."""
    today = date.today()

    ui.section(title)
    ui.menu(
        [
            ("1", "All time"),
            ("2", "Today"),
            ("3", "Last 7 days"),
            ("4", "This month"),
            ("5", "Custom dates"),
        ]
    )
    choice = ui.ask("Choose period (Enter = all time): ").strip()

    if choice in ("", "1"):
        return None, None, "All time"
    if choice == "2":
        return today, today, "Today (" + str(today) + ")"
    if choice == "3":
        start = today - timedelta(days=6)
        return start, today, "Last 7 days (" + str(start) + " to " + str(today) + ")"
    if choice == "4":
        start = today.replace(day=1)
        return start, today, "This month (" + str(start) + " to " + str(today) + ")"
    if choice == "5":
        try:
            start = storage.parse_date(ui.ask("From date (YYYY-MM-DD): "))
            end_text = ui.ask("To date (YYYY-MM-DD, Enter = today): ").strip()
            end = storage.parse_date(end_text) if end_text else today
        except ValueError as error:
            ui.error(str(error))
            return None
        if start > end:
            ui.error("The start date must be on or before the end date.")
            return None
        return start, end, str(start) + " to " + str(end)

    ui.error("Invalid choice.")
    return None


def view_analytics():
    period = ask_period("Analytics Period")
    if period is None:
        return

    start, end, label = period
    analytics = storage.calculate_order_analytics(start, end)

    ui.section("Analytics: " + label)
    if start is not None:
        ui.info("Only orders placed in this period are counted.")

    top_selling = analytics["top_selling_item"]
    top_revenue = analytics["top_revenue_item"]

    ui.pairs(
        [
            ("Completed orders", str(analytics["total_orders"])),
            ("Sales after discounts", ui.money(analytics["total_revenue"])),
            ("Service charge", ui.money(analytics["total_service"])),
            ("Tax collected", ui.money(analytics["total_tax"])),
            ("Total collected", ui.cell(ui.money(analytics["total_collected"]), ui.GREEN, ui.BOLD)),
            ("Items sold", str(analytics["total_items_sold"])),
            ("Average order value", ui.money(analytics["average_order_value"])),
            (
                "Top-selling item",
                "None" if top_selling is None
                else top_selling["item_name"] + " (" + str(top_selling["quantity"]) + " sold)",
            ),
            (
                "Top revenue item",
                "None" if top_revenue is None
                else top_revenue["item_name"] + " (" + ui.money(top_revenue["revenue"]) + ")",
            ),
        ]
    )

    ui.section("Orders by Status")
    ui.table(
        ["Status", "Orders"],
        [
            [ui.status_cell(status), str(analytics["status_counts"].get(status, 0))]
            for status in storage.ORDER_STATUSES
        ],
        align="lr",
    )

    ui.section("Recent Completed Orders")
    if len(analytics["recent_orders"]) == 0:
        ui.warning("No completed orders in this period.")
        return

    ui.table(
        ["Time", "Customer", "Total", "Discount"],
        [
            [
                order["timestamp"],
                order["customer_name"],
                ui.money(order["grand_total"]),
                str(order["discount_percent"]) + "%" if order["discount_percent"] > 0 else "-",
            ]
            for order in analytics["recent_orders"]
        ],
        align="llrr",
    )


def export_sales():
    period = ask_period("Export Sales CSV")
    if period is None:
        return

    start, end, label = period
    try:
        path, count = reports.export_sales_csv(start, end)
    except OSError as error:
        ui.error("Could not write the report: " + str(error))
        return

    ui.success(
        "Exported " + str(count) + " order" + ("" if count == 1 else "s") + " (" + label + ") to "
        + str(path.relative_to(storage.PROJECT_DIR))
    )
    ui.info("Open it with Excel or any spreadsheet program.")


# ================================================================ accounts

def change_my_password():
    global admin_account

    ui.section("Change My Password")
    admin_account = security.load_admin_accounts()
    record = admin_account.get(current_admin_username)

    current = getpass("Current password: ").strip()
    if record is None or not security.verify_secret(current, record):
        ui.error("Current password is incorrect.")
        return

    password = ask_new_password("New password: ")
    if password is None:
        return

    admin_account[current_admin_username] = security.make_secret_record(password)
    security.save_admin_accounts(admin_account)
    ui.success("Password changed.")


def remove_admin():
    global admin_account

    ui.section("Remove Admin")
    admin_account = security.load_admin_accounts()

    # You can't remove yourself, so at least one admin always remains.
    others = sorted(username for username in admin_account if username != current_admin_username)

    if len(others) == 0:
        ui.warning("There are no other admins to remove. You can't remove your own account.")
        return

    ui.table(
        ["#", "Admin"],
        [[str(number), username] for number, username in enumerate(others, start=1)],
        align="rl",
    )

    choice_text = ui.ask("Admin number to remove (or press Enter to go back): ").strip()
    if choice_text == "":
        return

    try:
        choice = int(choice_text)
        if choice < 1 or choice > len(others):
            ui.error("Invalid admin number.")
            return
    except ValueError:
        ui.error("Invalid input.")
        return

    username = others[choice - 1]
    if not ui.confirm("Remove admin '" + username + "'? (y/n): "):
        ui.warning("Cancelled.")
        return

    del admin_account[username]
    security.save_admin_accounts(admin_account)
    security.unlock_account(security.KIND_ADMIN, username)
    ui.success("Removed admin " + username + ".")


def reset_customer_pin():
    ui.section("Reset Customer PIN")
    ui.info("Only reset a PIN after checking it is really that customer.")

    name_text = ui.ask("Customer name: ")
    try:
        customer_name = storage.require_text_value(name_text, "Customer name", "|:")
    except ValueError as error:
        ui.error(str(error))
        return

    accounts = security.load_customer_accounts()
    key = normalize_text(customer_name)

    if key not in accounts:
        ui.error("No customer account named " + customer_name + ".")
        return

    pin_text = getpass("New " + str(security.PIN_MIN_LENGTH) + "+ digit PIN: ")
    try:
        pin = security.validate_pin(pin_text)
    except ValueError as error:
        ui.error(str(error))
        return

    if getpass("Confirm PIN: ").strip() != pin:
        ui.error("PINs do not match.")
        return

    accounts[key] = security.make_secret_record(pin)
    security.save_customer_accounts(accounts)
    security.unlock_account(security.KIND_CUSTOMER, customer_name)
    ui.success("PIN reset for " + customer_name + ".")


def unlock_account():
    ui.section("Unlock Account")
    locked = security.locked_accounts()

    if len(locked) == 0:
        ui.info("No accounts are locked right now.")
        return

    ui.table(
        ["#", "Type", "Name", "Locked for"],
        [
            [str(number), kind.capitalize(), name, str(minutes) + " min"]
            for number, (kind, name, minutes) in enumerate(locked, start=1)
        ],
        align="rllr",
    )

    choice_text = ui.ask("Number to unlock (or press Enter to go back): ").strip()
    if choice_text == "":
        return

    try:
        choice = int(choice_text)
        if choice < 1 or choice > len(locked):
            ui.error("Invalid number.")
            return
    except ValueError:
        ui.error("Invalid input.")
        return

    kind, name, _ = locked[choice - 1]
    security.unlock_account(kind, name)
    ui.success("Unlocked " + kind + " account " + name + ".")


# ================================================================ settings

def set_percent(key, label):
    settings = storage.load_settings()
    text = ui.ask(
        "New " + label.lower() + " % (now " + format(settings[key], "g") + "%, 0-"
        + str(storage.MAX_PERCENT) + ", Enter to cancel): "
    ).strip()

    if text == "":
        ui.warning("Not changed.")
        return

    try:
        value = storage.parse_percent(text)
    except ValueError as error:
        ui.error(str(error))
        return

    old_value = settings[key]
    settings[key] = value
    storage.save_settings(settings)
    storage.append_menu_history(
        current_admin_username, "SETTING", label, format(old_value, "g") + "%", format(value, "g") + "%",
        label + " changed. Applies to new orders.",
    )
    ui.success(label + " set to " + format(value, "g") + "%. It applies to new orders.")


if __name__ == "__main__":
    # Run from the project folder with: python -m restaurant.admin
    ui.run(main)
