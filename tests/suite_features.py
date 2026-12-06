"""Checks for cart quantity, rename, PIN reset and admin account management."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import cart_list, check, checkout_answers, drive, finish, fresh_customer, has_pair, menu_names, order
from restaurant import admin, customer, security, storage

admin.admin_account = security.load_admin_accounts()
admin.current_admin_username = "Dom"

# --- Cart: same food twice merges; change quantity; 0 removes after confirming
fresh_customer()
drive(customer.browse_and_order, order(1, 2))           # Pizza x2
out = drive(customer.browse_and_order, order(1, 3))     # Pizza x3 more
check("same food merges into one line", cart_list(customer.current_order) == [["Pizza", 5.0, 5]], repr(customer.current_order))
check("merge message", "You now have 5" in out, out)
drive(customer.browse_and_order, order(2, 1))           # Burger x1
out = drive(customer.change_quantity, ["1", "2"])
check("quantity changed", customer.current_order[0]["quantity"] == 2 and "changed from 5 to 2" in out, out)
out = drive(customer.change_quantity, ["1", "-1"])
check("negative quantity refused", customer.current_order[0]["quantity"] == 2 and "cannot be negative" in out, out)
out = drive(customer.change_quantity, ["2", "0", "n"])
check("quantity 0 needs confirmation", len(customer.current_order) == 2 and "Cart not changed." in out, out)
out = drive(customer.change_quantity, ["2", "0", "y"])
check("quantity 0 removes item", cart_list(customer.current_order) == [["Pizza", 5.0, 2]], repr(customer.current_order))
out = drive(customer.view_cart, [])
check("cart table shows total", has_pair(out, "Total", "$10.00"), out)
out = drive(customer.customer_menu, ["0"])
check("menu shows cart summary", "Cart: 2 item(s), $10.00" in out, out)

# --- Rename food
out = drive(admin.edit_food, ["3", "1", "burger"])
check("rename to existing name refused", "already exists" in out and menu_names()[2] == "Tacco", out)
out = drive(admin.edit_food, ["3", "1", "Taco"])
check("rename works", menu_names() == ["Pizza", "Burger", "Taco"], out)
out = drive(admin.edit_food, ["3", "1", "TACO"])
check("capital-letters-only rename allowed", menu_names()[2] == "TACO", out)
out = drive(admin.edit_food, ["3", "1", "TACO"])
check("same name reports unchanged", "Name unchanged." in out, out)
hist = storage.load_menu_history()[0]
check("rename logged", hist["action"] == "RENAME" and "Renamed from 'Taco' to 'TACO'" in hist["details"], repr(hist))
check("rename keeps price", storage.load_menu_items()[2]["price"] == 3.0)

# --- Reset customer PIN
fresh_customer([("Pizza", 5.0, 1)])
drive(customer.checkout, checkout_answers("Mia", ["4321", "4321"]))
out = drive(admin.reset_customer_pin, ["Nobody"])
check("reset for unknown customer refused", "No customer account named Nobody." in out, out)
out = drive(admin.reset_customer_pin, ["mia", "12", ])
check("reset enforces PIN rule", "at least 4 digits" in out, out)
out = drive(admin.reset_customer_pin, ["mia", "5555", "5556"])
check("reset needs matching PIN", "PINs do not match." in out, out)
out = drive(admin.reset_customer_pin, ["MIA", "5555", "5555"])
check("reset succeeds", "PIN reset for MIA." in out, out)
fresh_customer()
out = drive(customer.my_orders, ["Mia", "4321"])
check("old PIN no longer works", "Incorrect PIN." in out and "staff member" in out, out)
out = drive(customer.my_orders, ["Mia", "5555", "0"])
check("new PIN works", "ORD-" in out, out)

# --- Change my password
out = drive(admin.change_my_password, ["wrong"])
check("wrong current password refused", "Current password is incorrect." in out, out)
out = drive(admin.change_my_password, ["Dom007", "newpw", "nope"])
check("new password must match", "Passwords do not match." in out, out)
out = drive(admin.change_my_password, ["Dom007", "newpw", "newpw"])
check("password changed", "Password changed." in out, out)
check("old password fails", "Invalid login." in drive(admin.login, ["Dom", "Dom007"]))
check("new password logs in", "Login successful." in drive(admin.login, ["Dom", "newpw"]))

# --- Remove admin
out = drive(admin.remove_admin, [])
check("can't remove yourself (only admin)", "no other admins" in out, out)
drive(admin.signup, ["Ann", "a1", "a1"])
drive(admin.signup, ["Ben", "b1", "b1"])
out = drive(admin.remove_admin, ["1", "n"])
check("remove needs confirmation", "Ann" in security.load_admin_accounts(), out)
check("own account not listed", "Dom" not in out.split("Remove Admin")[1], out)
out = drive(admin.remove_admin, ["1", "y"])
accounts = security.load_admin_accounts()
check("other admin removed", "Ann" not in accounts and "Ben" in accounts and "Dom" in accounts, out)

# --- Admin menu routes the new options
# 1 Menu Management -> 3 Edit Food -> bad item number -> back -> bad choice -> logout
out = drive(admin.admin_menu, ["1", "3", "", "0", "99", "0"])
check("Menu Management > Edit Food opens", "MENU MANAGEMENT" in out and "Invalid input." in out, out)
check("invalid admin choice handled", "Invalid choice." in out and "Logged out." in out, out)
finish()
