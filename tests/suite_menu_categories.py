"""Menu checks: categories, descriptions, sold out, Edit Food, and the old menu file format."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import cart, cart_list, check, drive, finish, fresh_customer, menu_names, order
from restaurant import admin, customer, storage

admin.current_admin_username = "Dom"
menu_file = proj / "data" / "menu_items.txt"


def item(name):
    return next(i for i in storage.load_menu_items() if i["name"] == name)


def number_of(name):
    """The number a food is shown with (menus are numbered in category order)."""
    display = storage.items_in_display_order(storage.load_menu_items())
    return str([i["name"] for i in display].index(name) + 1)


# ================================================================ old file format
check("old 'name|price' lines still load", menu_names() == ["Pizza", "Burger", "Tacco"], repr(menu_names()))
check("old lines get category Other", all(i["category"] == "Other" and i["available"] for i in storage.load_menu_items()))

# ================================================================ categories and descriptions
out = drive(admin.add_food, ["Cola", "1.5", "Drinks", "Cold can"])
check("new category typed in", item("Cola")["category"] == "Drinks" and item("Cola")["description"] == "Cold can", out)
check("file rewritten in the new format", all(line.count("|") == 4 for line in menu_file.read_text(encoding="utf-8").splitlines()),
      menu_file.read_text(encoding="utf-8"))

drive(admin.add_food, ["Tea", "2", "2", ""])            # pick category 2 = Drinks
check("existing category picked by number", item("Tea")["category"] == "Drinks")
drive(admin.add_food, ["Juice", "3", "  drinks ", ""])  # typed in another case
check("typed category matches existing spelling", item("Juice")["category"] == "Drinks")
out = drive(admin.add_food, ["Soup", "2", "9"])
check("bad category number refused", "Invalid category number." in out and "Soup" not in menu_names(), out)
out = drive(admin.add_food, ["Soup", "2", "X" * 31])
check("long category refused", "at most 30" in out and "Soup" not in menu_names(), out)
out = drive(admin.add_food, ["Soup", "2", "", "hot | spicy"])
check("description with '|' refused", "cannot contain '|'" in out and "Soup" not in menu_names(), out)

check("categories in first-appearance order", storage.menu_categories(storage.load_menu_items()) == ["Other", "Drinks"])

# ================================================================ customer view
fresh_customer()
out = drive(customer.browse_and_order, [""])
check("menu shows category headings", "OTHER" in out and "DRINKS" in out and out.index("OTHER") < out.index("DRINKS"), out)
check("menu shows descriptions", "Cold can" in out, out)

drive(customer.browse_and_order, order(number_of("Cola"), 2))
check("numbers follow category order", cart_list(customer.current_order) == [["Cola", 1.5, 2]], repr(customer.current_order))

# ================================================================ sold out
out = drive(admin.toggle_sold_out, [number_of("Cola")])
check("mark sold out", item("Cola")["available"] is False and "marked sold out" in out, out)
out = drive(customer.browse_and_order, [number_of("Cola"), ""])
check("sold-out item shown and refused", "Cola (Sold out)" in out and "Cola is sold out right now." in out, out)
check("browsing removes sold-out item from cart", "Removed Cola: it is sold out right now." in out and customer.current_order == [], out)
customer.current_order = cart(("Cola", 1.5, 2))
out = drive(customer.checkout, [])  # cart becomes empty, so checkout stops before asking anything
check("sold-out item removed at checkout", "Removed Cola: it is sold out right now." in out and "Your order is now empty." in out, out)
check("sold-out logged", storage.load_menu_history()[0]["action"] == "SOLD_OUT")
out = drive(admin.toggle_sold_out, [number_of("Cola")])
check("mark available again", item("Cola")["available"] is True and "available again" in out, out)

# ================================================================ Edit Food: each field
drive(admin.edit_food, [number_of("Pizza"), "2", "6.5"])
check("edit price", item("Pizza")["price"] == 6.5)
drive(admin.edit_food, [number_of("Pizza"), "3", "Mains"])
check("edit category (new)", item("Pizza")["category"] == "Mains")
check("category change logged", storage.load_menu_history()[0]["action"] == "EDIT_CATEGORY")
out = drive(admin.edit_food, [number_of("Pizza"), "3", ""])
check("Enter keeps the category", "Category unchanged." in out and item("Pizza")["category"] == "Mains", out)
drive(admin.edit_food, [number_of("Pizza"), "4", "Hot and cheesy"])
check("edit description", item("Pizza")["description"] == "Hot and cheesy")
out = drive(admin.edit_food, [number_of("Pizza"), "4", ""])
check("clear description", item("Pizza")["description"] == "" and "Description cleared." in out, out)
drive(admin.edit_food, [number_of("Pizza"), "1", "Pizza Margherita"])
check("edit name", "Pizza Margherita" in menu_names() and "Pizza" not in menu_names())
out = drive(admin.edit_food, [number_of("Burger"), "9"])
check("invalid edit choice", "Invalid choice." in out, out)

# ================================================================ Create New Menu with categories
out = drive(admin.create_new_menu, ["Soup", "3", "Starters", "Steak", "12", "", "Wine", "6", "1", "done", "y"])
new_menu = storage.load_menu_items()
check(
    "new menu keeps categories",
    [(i["name"], i["category"]) for i in new_menu] == [("Soup", "Starters"), ("Steak", "Other"), ("Wine", "Starters")],
    repr(new_menu),
)

finish()
