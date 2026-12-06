"""Shared helpers for the scripted tests. Import after putting the project on sys.path."""
import builtins
import contextlib
import io
import re
import sys

results = []


def drive(func, answers, *args, **kwargs):
    """Run func with input()/getpass() answered from the list; return printed output."""
    from restaurant import admin, customer
    it = iter(answers)
    fake = lambda prompt="": next(it)
    old = builtins.input
    builtins.input = fake
    admin.getpass = fake
    customer.getpass = fake
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            func(*args, **kwargs)
    finally:
        builtins.input = old
    leftover = list(it)
    assert not leftover, "unused answers: %r\n%s" % (leftover, out.getvalue())
    return out.getvalue()


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> " + str(detail)))


def has_pair(out, label, value):
    """True if a 'label   value' line (pairs or table row) is in the output."""
    return re.search(re.escape(label) + r"\s+" + re.escape(value), out) is not None


def finish():
    print("\n%d passed, %d failed" % (results.count(True), results.count(False)))
    sys.exit(0 if all(results) else 1)


# ---------------------------------------------------------------- shortcuts

def menu_pairs():
    """The saved menu as [name, price] pairs."""
    from restaurant import storage
    return [[item["name"], item["price"]] for item in storage.load_menu_items()]


def menu_names():
    from restaurant import storage
    return [item["name"] for item in storage.load_menu_items()]


def cart_list(cart):
    """Cart lines as [name, price, quantity] (notes left out)."""
    return [[line["name"], line["price"], line["quantity"]] for line in cart]


def cart(*lines):
    """Build a cart: cart(("Pizza", 5.0, 2), ("Burger", 4.0, 1, "no onions"))"""
    from restaurant import storage
    return [storage.make_cart_line(*line) for line in lines]


def fresh_customer(items=None):
    """Start a new customer visit: signed out, with the given cart (or empty)."""
    from restaurant import customer
    customer.signed_in_customer = None
    customer.current_order = cart(*items) if items else []


def order(item_number, quantity, note=""):
    """Answers for one Browse & Order visit adding one item, then finishing."""
    return [str(item_number), str(quantity), note, ""]


def checkout_answers(name=None, pins=(), confirm="y", payment=("2",), order_type=("2",)):
    """Answers for Checkout & Pay.

    order_type: ("2",) takeaway or ("1", "<table>") dine-in
    name/pins: sign-in answers (leave name None if already signed in)
    payment: ("2",) card or ("1", "<cash given>") cash
    """
    answers = list(order_type)
    if name is not None:
        answers += [name] + list(pins)
    answers.append(confirm)
    if confirm == "y":
        answers += list(payment)
    return answers
