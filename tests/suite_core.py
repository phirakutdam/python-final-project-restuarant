"""Core checks: data path, admin login, menu editing, stale carts, PINs, loyalty, analytics."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import check, checkout_answers, drive, finish, fresh_customer, has_pair, menu_names, order
from restaurant import admin, customer, security, storage

# 1. Data path points at the data folder and reads the sample menu (old file format)
check("data path is the data folder", storage.DATA_DIR == proj / "data", str(storage.DATA_DIR))
check("menu loads Pizza/Burger/Tacco", menu_names() == ["Pizza", "Burger", "Tacco"], repr(menu_names()))

# 2. Legacy plain-text admin logs in and gets upgraded to a hash
admin.admin_account = security.load_admin_accounts()
check("legacy admin record detected", "plain" in admin.admin_account["Dom"])
out = drive(admin.login, ["Dom", "Dom007"])
check("legacy admin login works", "Login successful." in out, out)
raw = (proj / "data" / "admin_accounts.txt").read_text(encoding="utf-8")
check("password no longer plain text on disk", "Dom007" not in raw and raw.count(":") == 2, raw)
out = drive(admin.login, ["Dom", "Dom007"])
check("hashed admin login works", "Login successful." in out, out)
out = drive(admin.login, ["Dom", "wrong"])
check("wrong password rejected", "Invalid login." in out, out)
drive(admin.login, ["Dom", "Dom007"])  # clears the failed-try count

# 3. Signup is not reachable before login when admins exist
out = drive(admin.main, ["0"])
check("no Sign Up on login screen", "Sign Up" not in out and "Create First Admin" not in out, out)
# Login -> 4 Accounts -> 1 Create Admin -> back -> logout -> exit
out = drive(admin.main, ["1", "Dom", "Dom007", "4", "1", "Ann", "pw1", "pw1", "0", "0", "0"])
check("logged-in admin can create admin", "Account created." in out and "Ann" in security.load_admin_accounts(), out)

# 4. Duplicate menu names rejected (checked right after the name)
admin.current_admin_username = "Dom"
out = drive(admin.add_food, ["  pizza "])
check("duplicate food rejected", "already exists" in out and len(storage.load_menu_items()) == 3, out)

# 5. Create New Menu: quitting midway keeps the old menu
before = storage.load_menu_items()
out = drive(admin.create_new_menu, ["Soup", "2", "", "done", "n"])
check("cancelled new menu keeps old menu", storage.load_menu_items() == before, out)
out = drive(admin.create_new_menu, ["done"])
check("empty new menu keeps old menu", storage.load_menu_items() == before, out)

# 6. Stale cart: item deleted and repriced by admin before checkout
fresh_customer()
drive(customer.browse_and_order, ["2", "1", "", "1", "2", "", ""])  # Burger x1, Pizza x2
drive(admin.delete_food, ["2", "y"])                                # admin deletes Burger
drive(admin.edit_food, ["1", "2", "6"])                             # Pizza price 5 -> 6
out = drive(customer.checkout, checkout_answers("Sam", ["1234", "1234"]))
check("deleted item dropped at checkout", "Burger: it is no longer on the menu" in out, out)
check("price change shown at checkout", "price changed from $5.00 to $6.00" in out, out)
check("checkout charges new price", has_pair(out, "Final total", "$12.00"), out)

# 7. Customer PIN protects history and discount
fresh_customer()
out = drive(customer.my_orders, ["Sam", "1234", "0"])
check("owner sees history", "ORD-" in out, out)
fresh_customer()
out = drive(customer.my_orders, ["Sam", "9999"])
check("wrong PIN blocks history", "Incorrect PIN." in out and "ORD-" not in out, out)
fresh_customer([("Pizza", 6.0, 1)])
out = drive(customer.checkout, ["2", "sam", "0000"])
check("wrong PIN blocks checkout", "Incorrect PIN." in out and len(customer.current_order) == 1, out)
fresh_customer()
out = drive(customer.my_orders, ["Nobody"])
check("unknown name has no history access", "No account found" in out, out)
fresh_customer([("Pizza", 6.0, 1)])
out = drive(customer.checkout, ["2", "Kim", "12"])
check("short PIN rejected", "at least 4 digits" in out, out)

# 8. Loyalty: 5th order gets 5% (two wrong PINs above don't lock: limit is 5)
security.unlock_account(security.KIND_CUSTOMER, "Sam")
for _ in range(3):
    fresh_customer([("Pizza", 6.0, 1)])
    drive(customer.checkout, checkout_answers("Sam", ["1234"]))
fresh_customer([("Pizza", 6.0, 1)])
out = drive(customer.checkout, checkout_answers("Sam", ["1234"]))
check("5th order gets 5%", has_pair(out, "Loyalty discount", "5% (-$0.30)") and has_pair(out, "Final total", "$5.70"), out)

# 9. Analytics still add up
analytics = storage.calculate_order_analytics()
completed = [o for o in storage.load_grouped_orders() if o["status"].lower() == "completed"]
check(
    "analytics revenue matches orders",
    abs(analytics["total_revenue"] - round(sum(o["net_total"] for o in completed), 2)) < 1e-9,
    repr(analytics),
)

finish()
