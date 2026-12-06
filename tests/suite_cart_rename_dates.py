"""Checks for the saved cart, renamed foods in carts, and analytics by date."""
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import cart, cart_list, check, checkout_answers, drive, finish, fresh_customer, has_pair, order
from restaurant import admin, customer, storage

admin.current_admin_username = "Dom"
cart_file = proj / "data" / "cart.txt"
today = date.today()

# ================================================================ saved cart
fresh_customer()
drive(customer.browse_and_order, order(1, 2))  # Pizza x2
check("cart saved to disk after ordering", cart_list(storage.load_cart()) == [["Pizza", 5.0, 2]], repr(storage.load_cart()))

drive(customer.change_quantity, ["1", "3"])
check("cart file follows quantity change", cart_list(storage.load_cart()) == [["Pizza", 5.0, 3]], repr(storage.load_cart()))

# Pressing Back keeps the cart on disk but clears it from the screen
out = drive(customer.customer_menu, ["0"])
check("Back saves cart and clears screen", customer.current_order == [] and cart_file.exists() and "cart is saved" in out, out)

# Next visit: offered, and restored on yes
out = drive(customer.customer_menu, ["y", "0"])
check("saved cart offered on next visit", "saved cart from last time was found: 3 item(s), $15.00" in out, out)
check("saved cart restored on yes", "Cart restored." in out, out)

# Discarded on no
out = drive(customer.customer_menu, ["n", "0"])
check("saved cart discarded on no", "Saved cart discarded." in out and not cart_file.exists() and customer.current_order == [], out)

out = drive(customer.customer_menu, ["0"])
check("no offer when nothing saved", "saved cart" not in out, out)

# Removing the last item deletes the saved copy
customer.current_order = []
drive(customer.browse_and_order, order(2, 1))
drive(customer.remove_item, ["1"])
check("empty cart removes the file", not cart_file.exists())

# Checkout clears the saved cart
fresh_customer()
drive(customer.browse_and_order, order(1, 1))
drive(customer.checkout, checkout_answers("Kai", ["2468", "2468"]))
check("checkout clears saved cart", not cart_file.exists() and customer.current_order == [])

# Damaged lines in the cart file are ignored
cart_file.write_text("Pizza|5.0|2\nBroken|nan|1\nNoQty|3.0|x\nZero|1.0|0\n|2.0|1\n", encoding="utf-8")
check("damaged cart lines ignored", cart_list(storage.load_cart()) == [["Pizza", 5.0, 2]], repr(storage.load_cart()))
storage.clear_saved_cart()

# Real proof: two separate runs of the program
env = dict(os.environ, PYTHONIOENCODING="utf-8")
# Run 1: Customer > Browse > Burger x4 (no note) > finish > Back > Exit
first = subprocess.run([sys.executable, "main.py"], cwd=proj, input="1\n1\n2\n4\n\n\n0\n0\n",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
# Run 2: Customer > keep saved cart > My Cart > Back > Back > Exit
second = subprocess.run([sys.executable, "main.py"], cwd=proj, input="1\ny\n2\n0\n0\n0\n",
                        capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
check("cart survives closing the program",
      first.returncode == 0 and second.returncode == 0
      and "4 item(s), $16.00" in second.stdout and "Cart restored." in second.stdout
      and has_pair(second.stdout, "Burger", "4"),
      first.stdout[-400:] + second.stdout[-800:] + second.stderr)
storage.clear_saved_cart()

# ================================================================ renames
fresh_customer()
drive(customer.browse_and_order, order(3, 2))  # Tacco x2
drive(admin.edit_food, ["3", "1", "Taco"])
out = drive(customer.view_cart, [])
check("renamed food stays in cart", cart_list(customer.current_order) == [["Taco", 3.0, 2]], repr(customer.current_order))
check("customer told about rename", "Tacco is now called Taco." in out, out)
check("saved cart uses new name", cart_list(storage.load_cart()) == [["Taco", 3.0, 2]], repr(storage.load_cart()))

# Rename chain: a cart saved under the oldest name still finds the food
drive(admin.edit_food, ["3", "1", "Tako"])
storage.save_cart(cart(("Tacco", 3.0, 1)))
customer.current_order = []
out = drive(customer.customer_menu, ["y", "0"])
check("rename chain followed (Tacco -> Taco -> Tako)", "Tacco is now called Tako." in out and cart_list(storage.load_cart()) == [["Tako", 3.0, 1]], out)

# Ordering the new name merges with the renamed line
fresh_customer([("Tacco", 3.0, 1)])
drive(customer.browse_and_order, order(3, 2))
check("renamed line merges with new order", cart_list(customer.current_order) == [["Tako", 3.0, 3]], repr(customer.current_order))

# Two old lines that become the same food merge (and never pass 100)
fresh_customer([("Tacco", 3.0, 60), ("Taco", 3.0, 70)])
drive(customer.view_cart, [])
check("lines merged after rename, capped at 100", cart_list(customer.current_order) == [["Tako", 3.0, 100]], repr(customer.current_order))

# Renamed + repriced, then checkout
drive(admin.edit_food, ["3", "2", "3.5"])
fresh_customer([("Taco", 3.0, 2)])
out = drive(customer.checkout, checkout_answers("Kai", ["2468"]))
latest = storage.find_orders_for_customer("Kai")[0]
check("checkout after rename + price change", latest["items"][0]["item_name"] == "Tako" and latest["net_total"] == 7.0, repr(latest["items"]))
check("checkout shows the new price", "price changed from $3.00 to $3.50" in out, out)

# Deleted food is still removed
fresh_customer([("Burger", 4.0, 1), ("Pizza", 5.0, 1)])
drive(admin.delete_food, ["2", "y"])
out = drive(customer.view_cart, [])
check("deleted food still removed", cart_list(customer.current_order) == [["Pizza", 5.0, 1]] and "no longer on the menu" in out, out)

# Rename loops never hang
storage.record_menu_rename("Alpha", "Beta")
storage.record_menu_rename("Beta", "Alpha")
check("rename loop returns None", storage.resolve_menu_name("Alpha", ["Pizza"]) is None)
check("unknown food returns None", storage.resolve_menu_name("Ghost", ["Pizza"]) is None)
check("current name returned as-is", storage.resolve_menu_name("pizza", ["Pizza"]) == "Pizza")
customer.current_order = []
storage.clear_saved_cart()

# ================================================================ analytics by date
# Fixture order: Dom, 2026-04-28, Completed, $12.00. Complete one order placed today.
kai_order = storage.find_orders_for_customer("Kai")[0]
for step in ("Preparing", "Served", "Completed"):
    storage.update_order_status(kai_order["order_id"], step)

out = drive(admin.view_analytics, ["5", "2026-04-01", "2026-04-30"])
check("custom range: only April order", has_pair(out, "Completed orders", "1") and has_pair(out, "Total collected", "$12.00"), out)
check("custom range shown in heading", "Analytics: 2026-04-01 to 2026-04-30" in out, out)

out = drive(admin.view_analytics, ["2"])
check("today: only today's completed order", has_pair(out, "Completed orders", "1") and has_pair(out, "Total collected", "$7.00"), out)
check("today: status counts filtered", has_pair(out, "Completed", "1"), out)

out = drive(admin.view_analytics, [""])
check("Enter means all time", "Analytics: All time" in out and has_pair(out, "Completed orders", "2") and has_pair(out, "Total collected", "$19.00"), out)

for choice, label in [("3", "Last 7 days"), ("4", "This month")]:
    out = drive(admin.view_analytics, [choice])
    check(label + " includes today's order", label in out and has_pair(out, "Total collected", "$7.00"), out)

out = drive(admin.view_analytics, ["5", str(today - timedelta(days=1)), ""])
check("custom range, Enter = today", has_pair(out, "Total collected", "$7.00"), out)

out = drive(admin.view_analytics, ["5", "2025-01-01", "2025-01-31"])
check("empty period handled", has_pair(out, "Completed orders", "0") and "No completed orders in this period." in out, out)

out = drive(admin.view_analytics, ["5", "2026-13-01"])
check("bad date refused", "Dates must look like 2026-12-31." in out, out)
out = drive(admin.view_analytics, ["5", "2026-05-01", "2026-04-01"])
check("start after end refused", "start date must be on or before the end date" in out, out)
out = drive(admin.view_analytics, ["9"])
check("invalid period refused", "Invalid choice." in out, out)

finish()
