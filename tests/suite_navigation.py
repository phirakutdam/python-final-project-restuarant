"""Navigation checks: every menu option opens its screen, sign-in once per visit, notes, tables."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import check, checkout_answers, drive, finish, fresh_customer, order
from restaurant import admin, customer

admin.current_admin_username = "Dom"


def lines():
    return [[line["name"], line["quantity"], line["note"]] for line in customer.current_order]


# ================================================================ customer menu
fresh_customer()
out = drive(customer.customer_menu, ["1", "", "2", "3", "4", "Nobody", "9", "0"])
check("1 opens the menu", "── Menu" in out or "-- Menu" in out, out)
check("2 opens the cart", "Your Cart" in out and "No items in your order." in out, out)
check("3 opens checkout", "Your order is empty." in out, out)
check("4 opens my orders (asks to sign in)", "No account found for Nobody." in out, out)
check("invalid choice handled", "Invalid choice." in out, out)
check("menu has 4 options + back", all(label in out for label in ["Browse Menu & Order", "My Cart", "Checkout & Pay", "My Orders"]), out)

# ================================================================ sign in once per visit
fresh_customer([("Pizza", 5.0, 1)])
drive(customer.checkout, checkout_answers("Zoe", ["5555", "5555"]))
check("signed in after checkout", customer.signed_in_customer == "Zoe")
out = drive(customer.my_orders, ["0"])  # no name or PIN asked
check("my orders doesn't ask again", "ORD-" in out, out)
customer.current_order = []
out = drive(customer.customer_menu, ["0"])
check("header shows signed-in name", "Signed in: Zoe" in out and "Back & Sign out" in out, out)
check("Back signs out", customer.signed_in_customer is None and "Signed out Zoe." in out, out)
out = drive(customer.my_orders, ["Zoe", "5555", "0"])
check("signs in again after Back", "Signed in as Zoe." in out, out)

# ================================================================ kitchen notes
fresh_customer()
drive(customer.browse_and_order, order(1, 1, "no onions"))
drive(customer.browse_and_order, order(1, 2))
check("different notes make separate lines", lines() == [["Pizza", 1, "no onions"], ["Pizza", 2, ""]], repr(lines()))
drive(customer.browse_and_order, order(1, 1, "  no   onions "))
check("same note merges (spaces tidied)", lines() == [["Pizza", 2, "no onions"], ["Pizza", 2, ""]], repr(lines()))

out = drive(customer.edit_note, ["2", "no onions"])
check("editing a note to match merges lines", lines() == [["Pizza", 4, "no onions"]] and "Merged" in out, out)
out = drive(customer.edit_note, ["1", ""])
check("clearing a note", lines() == [["Pizza", 4, ""]] and "Note cleared." in out, out)
out = drive(customer.edit_note, ["1", ""])
check("unchanged note reported", "Note unchanged." in out, out)
out = drive(customer.browse_and_order, ["1", "1", "x" * 61, ""])
check("note longer than 60 refused", "at most 60 characters" in out and lines() == [["Pizza", 4, ""]], out)
out = drive(customer.browse_and_order, ["1", "1", "a|b", ""])
check("note with '|' refused", "cannot contain '|'" in out, out)

# Change qty 4 -> 3, add a note, remove the item; the cart is then empty so My Cart closes itself.
out = drive(customer.my_cart, ["1", "1", "3", "2", "1", "extra cheese", "3", "1"])
check("my cart: change quantity", "quantity changed from 4 to 3" in out, out)
check("my cart: edit note", "Note saved." in out and "note: extra cheese" in out, out)
check("my cart: remove item", "Removed Pizza from order." in out and customer.current_order == [], out)

# ================================================================ table numbers
fresh_customer([("Pizza", 5.0, 1)])
for bad, message in [("0", "between 1 and 200"), ("201", "between 1 and 200"), ("abc", "whole number")]:
    out = drive(customer.checkout, ["1", bad])
    check("table '" + bad + "' refused", message in out and "Checkout cancelled" in out, out)
out = drive(customer.checkout, ["3"])
check("invalid order type refused", "Invalid choice." in out, out)

# ================================================================ admin menus
out = drive(admin.admin_menu, ["1", "0", "2", "0", "3", "0", "4", "0", "5", "0", "0"])
for title in ["MENU MANAGEMENT", "KITCHEN & ORDERS", "REPORTS", "ACCOUNTS", "SETTINGS"]:
    check("admin opens " + title, title in out, out)
check("admin menu shows open orders", "open order" in out and "kitchen queue" in out, out)
check("admin menu shows group descriptions", "analytics by date, export CSV" in out, out)

admin.current_admin_username = "Dom"
out = drive(admin.menu_management_menu, ["1", "2", "", "3", "", "4", "", "5", "", "6", "done", "7", "n", "8", "0"])
check("every Menu Management option opens",
      all(text in out for text in ["Food name cannot be blank.", "Invalid input.", "No items entered", "Cancelled.", "Menu History"]), out)
out = drive(admin.kitchen_menu, ["1", "", "2", "3", "", "0"])
check("every Kitchen & Orders option opens", all(text in out for text in ["Kitchen Queue", "Order History", "Receipts"]), out)
out = drive(admin.reports_menu, ["1", "", "2", "", "0"])
check("every Reports option opens", "Analytics: All time" in out and "Exported" in out, out)
out = drive(admin.accounts_menu, ["1", "", "2", "x", "3", "4", "", "5", "0"])
check("every Accounts option opens",
      all(text in out for text in ["Username cannot be blank.", "Current password is incorrect.",
                                   "no other admins", "Customer name cannot be blank.", "No accounts are locked"]), out)
out = drive(admin.settings_menu, ["1", "", "2", "", "0"])
check("every Settings option opens", out.count("Not changed.") == 2, out)

finish()
