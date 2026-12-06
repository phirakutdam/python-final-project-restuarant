"""Order status flow checks: kitchen queue, status steps, cancelling, analytics counts."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import check, checkout_answers, drive, finish, fresh_customer, has_pair
from restaurant import admin, customer, storage

orders_file = proj / "data" / "orders.txt"
# Add a blank line and an old 3-field record that is still Pending, to test line numbering.
with open(orders_file, "a", encoding="utf-8") as f:
    f.write("\nSoup|3.0|Pending\n")
admin.current_admin_username = "Dom"

def status_of(oid):
    return storage.find_order(oid)["status"]

# New checkout starts Pending
fresh_customer([("Pizza", 5.0, 2)])
out = drive(customer.checkout, checkout_answers("Lee", ["1111", "1111"]))
check("checkout says Pending", "Order status: Pending" in out, out)
lee = storage.find_orders_for_customer("Lee")[0]
check("new order saved as Pending", lee["status"] == "Pending", lee["status"])

# Open list: oldest first, excludes Completed legacy Dom order
out = drive(admin.kitchen_queue, [""])
check("Dom's completed order not listed", "Burger x3" not in out and "Soup x1" in out, out)
check("queue shows where the order goes", "Takeaway" in out, out)
soup_pos, lee_pos = out.find("Soup"), out.find("Lee")
check("open orders oldest first", 0 <= soup_pos < lee_pos, out)

# Skipping a step is refused by storage
try:
    storage.update_order_status(lee["order_id"], "Completed"); ok = False
except ValueError:
    ok = True
check("Pending -> Completed refused", ok and status_of(lee["order_id"]) == "Pending")

# Walk Lee's order through the steps (Lee is item 2; Soup is item 1)
drive(admin.kitchen_queue, ["2", "1"])
check("Pending -> Preparing", status_of(lee["order_id"]) == "Preparing")
drive(admin.kitchen_queue, ["2", "1"])
check("Preparing -> Served", status_of(lee["order_id"]) == "Served")
a = storage.calculate_order_analytics()
check("Served not yet counted as revenue", a["total_revenue"] == 12.0, repr(a["total_revenue"]))
out = drive(admin.kitchen_queue, ["2", "1"])
check("Served -> Completed", status_of(lee["order_id"]) == "Completed", out)
a = storage.calculate_order_analytics()
check("Completed counted as revenue", a["total_revenue"] == 22.0, repr(a["total_revenue"]))

# Every item line of the order was updated, nothing else changed
lines = orders_file.read_text(encoding="utf-8").splitlines()
check("Dom's line untouched", lines[0].endswith("|Burger|4.0|3|12.0|Completed|0|0.0|12.0|12.0"), lines[0])
check("blank line kept (legacy numbering)", lines[1] == "" and lines[2] == "Soup|3.0|Pending", repr(lines[:3]))

# Legacy 3-field order: cancel, first say no, then yes
out = drive(admin.kitchen_queue, ["1", "2", "n"])
check("cancel needs confirmation", "Order not changed." in out and "Soup|3.0|Pending" in orders_file.read_text(encoding="utf-8"), out)
out = drive(admin.kitchen_queue, ["1", "2", "y"])
check("legacy order cancelled", "Soup|3.0|Cancelled" in orders_file.read_text(encoding="utf-8"), out)
out = drive(admin.kitchen_queue, [])
check("no open orders message", "No open orders" in out, out)

# Final statuses can't move
try:
    storage.update_order_status(lee["order_id"], "Pending"); ok = False
except ValueError:
    ok = True
check("Completed is final", ok)

# Customer sees the new status
fresh_customer()
out = drive(customer.my_orders, ["Lee", "1111", "0"])
check("customer history shows Completed", "Completed" in out and "Pizza" in out, out)

# Cancelled orders don't count toward loyalty; Pending ones do
fresh_customer([("Pizza", 5.0, 1)])
drive(customer.checkout, checkout_answers("Lee", ["1111"]))   # Lee order 2, Pending
lee_pending = storage.find_orders_for_customer("Lee")[0]
check("pending order counts for loyalty", storage.count_loyalty_orders_for_customer("Lee") == 2)
drive(admin.kitchen_queue, ["1", "2", "y"])  # cancel it
check("cancelled order doesn't count", storage.count_loyalty_orders_for_customer("Lee") == 1)
check("cancelled status saved", status_of(lee_pending["order_id"]) == "Cancelled")

# Analytics status counts
out = drive(admin.view_analytics, ["1"])
check(
    "analytics shows status counts",
    all(has_pair(out, st, n) for st, n in [("Pending", "0"), ("Preparing", "0"), ("Served", "0"), ("Completed", "2"), ("Cancelled", "2")]),
    out,
)
check("no temp file left", not (proj / "data" / "orders.tmp").exists())

finish()
