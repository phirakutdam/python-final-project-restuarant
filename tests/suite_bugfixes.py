"""Checks for mistakes found during review (bad prices, quantities, confirmations, names, exits)."""
import os
import subprocess
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import cart_list, check, checkout_answers, drive, finish, fresh_customer, menu_names, menu_pairs, order
from restaurant import admin, customer, storage, ui

admin.current_admin_username = "Dom"
menu_file = proj / "data" / "menu_items.txt"


# --- Prices
for bad, message in [("nan", "Invalid price."), ("inf", "Invalid price."), ("-1", "cannot be negative"),
                     ("abc", "Invalid price."), ("1e9", "cannot be more than")]:
    out = drive(admin.add_food, ["Soup", bad])
    check("price '" + bad + "' refused", message in out and "Soup" not in menu_names(), out)

drive(admin.add_food, ["Tea", "4.999", "", ""])
check("price rounded to cents", ["Tea", 5.0] in menu_pairs(), repr(menu_pairs()))
out = drive(admin.edit_food, ["4", "2", "nan"])
check("edit price refuses nan", "Invalid price." in out and ["Tea", 5.0] in menu_pairs(), out)

# Damaged lines in the menu file are skipped, not shown
with open(menu_file, "a", encoding="utf-8") as file:
    file.write("Broken|nan\n|3.0\nNegative|-2\n  Spaced  |2.5\n")
check("damaged menu lines skipped", menu_names() == ["Pizza", "Burger", "Tacco", "Tea", "Spaced"], repr(menu_names()))

# --- Delete needs confirmation
out = drive(admin.delete_food, ["5", "n"])
check("delete cancelled on 'n'", "Spaced" in menu_names() and "Cancelled." in out, out)
out = drive(admin.delete_food, ["5", " YES "])
check("delete accepts ' YES '", "Spaced" not in menu_names(), out)

# --- Remove menu when already empty
storage.save_menu_items([])
history_before = len(storage.load_menu_history())
out = drive(admin.remove_menu, [])
check("removing empty menu is refused", "already empty" in out and len(storage.load_menu_history()) == history_before, out)
storage.save_menu_items([storage.make_menu_item("Pizza", 5.0), storage.make_menu_item("Burger", 4.0)])

# --- Quantity limits
fresh_customer()
out = drive(customer.browse_and_order, ["1", "1000000000000", ""])
check("huge quantity refused", "at most 100" in out and customer.current_order == [], out)
drive(customer.browse_and_order, order(1, 60))
out = drive(customer.browse_and_order, ["1", "50", "", ""])
check("merge can't pass 100", cart_list(customer.current_order) == [["Pizza", 5.0, 60]] and "most you can order" in out, out)
out = drive(customer.change_quantity, ["1", "101"])
check("change quantity can't pass 100", customer.current_order[0]["quantity"] == 60 and "at most 100" in out, out)
out = drive(customer.browse_and_order, order(1, 40))
check("exactly 100 allowed", customer.current_order[0]["quantity"] == 100, repr(customer.current_order))

# --- Names with extra spaces are the same customer
fresh_customer([("Pizza", 5.0, 1)])
drive(customer.checkout, checkout_answers("Dom  Smith", ["1234", "1234"]))
fresh_customer()
out = drive(customer.my_orders, ["  dom smith ", "1234", "0"])
check("extra spaces still find the account", "ORD-" in out, out)
check("normalize collapses spaces", storage.normalize_text("  Dom   Smith ") == "dom smith")

# --- Yes/no answers
for answer, expected in [("y", True), ("yes", True), (" Y ", True), ("YES", True), ("n", False), ("", False), ("yeah", False)]:
    result = {}
    drive(lambda: result.setdefault("value", ui.confirm("? ")), [answer])
    check("confirm(" + repr(answer) + ") is " + str(expected), result["value"] is expected, result)

# --- Ctrl+Z / end of input exits cleanly (real processes)
env = dict(os.environ, PYTHONIOENCODING="utf-8")
for label, command in [("main.py", [sys.executable, "main.py"]),
                       ("restaurant.customer", [sys.executable, "-m", "restaurant.customer"]),
                       ("restaurant.admin", [sys.executable, "-m", "restaurant.admin"]),
                       ("restaurant/customer.py run directly", [sys.executable, str(Path("restaurant") / "customer.py")]),
                       ("restaurant/admin.py run directly", [sys.executable, str(Path("restaurant") / "admin.py")])]:
    done = subprocess.run(command, cwd=proj, input="1\n", capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=30)
    check(label + " exits cleanly when input ends",
          done.returncode == 0 and "Traceback" not in done.stdout + done.stderr and done.stdout.rstrip().endswith("Goodbye!"),
          done.stdout[-300:] + done.stderr)

finish()
