"""Payment and receipt checks: totals with tax/service, cash and card, receipts, customer cancel and refunds."""
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import cart, check, checkout_answers, drive, finish, fresh_customer, has_pair
from restaurant import admin, customer, receipts, storage

admin.current_admin_username = "Dom"
orders_file = proj / "data" / "orders.txt"


def order_count():
    return len(storage.load_grouped_orders())


# ================================================================ totals
storage.save_settings({"tax_percent": 10.0, "service_percent": 5.0})
summary = storage.build_checkout_summary("Ana", cart(("Pizza", 5.0, 2), ("Burger", 4.0, 1)))
check(
    "totals: subtotal, service on net, tax on net+service",
    (summary["gross_total"], summary["discount_amount"], summary["service_amount"], summary["tax_amount"], summary["grand_total"])
    == (14.0, 0.0, 0.7, 1.47, 16.17),
    repr(summary),
)

# ================================================================ cash payment, dine-in
fresh_customer([("Pizza", 5.0, 2), ("Burger", 4.0, 1, "no onions")])
out = drive(
    customer.checkout,
    checkout_answers("Ana", ["1111", "1111"], order_type=("1", "5"), payment=("1", "10", "abc", "20")),
)
check("checkout shows service and tax", has_pair(out, "Service 5%", "$0.70") and has_pair(out, "Tax 10%", "$1.47"), out)
check("checkout shows final total", has_pair(out, "Final total", "$16.17"), out)
check("too little cash refused", "Not enough. The total is $16.17." in out, out)
check("bad cash amount refused", "Invalid amount." in out, out)
check("change shown", "Change: $3.83" in out, out)

ana_cash = storage.find_orders_for_customer("Ana")[0]
check(
    "order saved with payment details",
    (ana_cash["payment_method"], ana_cash["amount_paid"], ana_cash["order_type"], ana_cash["table"], ana_cash["grand_total"])
    == ("Cash", 20.0, "Dine-in", "5", 16.17),
    repr(ana_cash),
)
check("service and tax saved", (ana_cash["service_amount"], ana_cash["tax_amount"]) == (0.7, 1.47), repr(ana_cash))
check("kitchen note saved", ana_cash["items"][1]["note"] == "no onions", repr(ana_cash["items"]))
check("cart cleared after payment", customer.current_order == [] and not (proj / "data" / "cart.txt").exists())

text = receipts.receipt_text(ana_cash)
for expected in ["Order:    " + ana_cash["order_id"], "Customer: Ana", "Type:     Dine-in, table 5", "Note: no onions",
                 "Service charge", "Tax", "Paid by cash", "Status: Pending"]:
    check("receipt has '" + expected + "'", expected in text, text)
check("receipt totals line up", "TOTAL" in text and "$16.17" in text and "$20.00" in text and "$3.83" in text, text)
check("receipt printed at checkout", "Thank you for your order!" in out and "Receipt saved to output" in out, out)
receipt_file = proj / "output" / "receipts" / (ana_cash["order_id"] + ".txt")
check("receipt file saved", receipt_file.exists() and receipt_file.read_text(encoding="utf-8").strip() == text.strip())

# ================================================================ card payment (still signed in: no name/PIN asked)
customer.current_order = cart(("Tacco", 3.0, 1))
out = drive(customer.checkout, checkout_answers(payment=("2",)))
ana_card = storage.find_orders_for_customer("Ana")[0]
check("card payment approved", "Card payment of $3.47 approved." in out, out)
check("card order saved", (ana_card["payment_method"], ana_card["amount_paid"], ana_card["order_type"]) == ("Card", 3.47, "Takeaway"), repr(ana_card))
check("card receipt has no change line", "Change" not in receipts.receipt_text(ana_card) and "Paid by card" in receipts.receipt_text(ana_card))

# ================================================================ cancelling at each step keeps the cart
before = order_count()
customer.current_order = cart(("Pizza", 5.0, 1))
out = drive(customer.checkout, checkout_answers(confirm="n"))
check("declining the summary keeps cart", "Checkout cancelled" in out and len(customer.current_order) == 1 and order_count() == before, out)
out = drive(customer.checkout, checkout_answers(payment=("0",)))
check("cancelling payment keeps cart", "Payment cancelled" in out and len(customer.current_order) == 1 and order_count() == before, out)
out = drive(customer.checkout, checkout_answers(payment=("1", "")))
check("Enter at cash prompt cancels", "Payment cancelled" in out and order_count() == before, out)
out = drive(customer.checkout, checkout_answers(payment=("7",)))
check("invalid payment choice cancels", "Invalid choice." in out and order_count() == before, out)

# ================================================================ customer cancels a pending order
fresh_customer()
out = drive(customer.my_orders, ["Ana", "1111", "2", "1", "n", "0"])
check("cancel needs confirmation", "Order not changed." in out and storage.find_order(ana_card["order_id"])["status"] == "Pending", out)
fresh_customer()
out = drive(customer.my_orders, ["Ana", "1111", "2", "1", "y", "0"])
check("customer cancels pending order", storage.find_order(ana_card["order_id"])["status"] == "Cancelled", out)
check("refund shown", "Refund due: $3.47 (card)" in out, out)
cancelled_receipt = receipts.receipt_text(storage.find_order(ana_card["order_id"]))
check("receipt of cancelled order shows refund", "REFUND DUE (card)" in cancelled_receipt and "$3.47" in cancelled_receipt, cancelled_receipt)
# Once in the cancel message, once more on the redrawn order card.
check("cancelled order card shows refund", out.count("Refund due: $3.47 (card)") >= 2, out)

# Orders past Pending can't be cancelled by the customer
storage.update_order_status(ana_cash["order_id"], "Preparing")
fresh_customer()
out = drive(customer.my_orders, ["Ana", "1111", "2", "0"])
check("no pending orders message", "You have no pending orders" in out, out)
customer.current_order = cart(("Pizza", 5.0, 1))
drive(customer.checkout, checkout_answers(payment=("2",)))  # new pending order (#1)
out = drive(customer.my_orders, ["2", "3", "0"])            # #3 is the Preparing cash order
check("can't cancel a preparing order", "Only pending orders can be cancelled" in out
      and storage.find_order(ana_cash["order_id"])["status"] == "Preparing", out)

# ================================================================ old orders and analytics
dom = storage.find_orders_for_customer("Dom")[0]
check("old order receipt says payment not recorded", "Payment: not recorded" in receipts.receipt_text(dom))
check("old order total unchanged", dom["grand_total"] == 12.0 and dom["service_amount"] == 0.0, repr(dom))

storage.update_order_status(ana_cash["order_id"], "Served")
storage.update_order_status(ana_cash["order_id"], "Completed")
analytics = storage.calculate_order_analytics()
check(
    "analytics splits sales, service and tax",
    (analytics["total_revenue"], analytics["total_service"], analytics["total_tax"], analytics["total_collected"])
    == (26.0, 0.7, 1.47, 28.17),
    repr(analytics),
)
out = drive(admin.view_analytics, ["1"])
check("analytics screen shows totals", has_pair(out, "Tax collected", "$1.47") and has_pair(out, "Total collected", "$28.17"), out)

# Staff cancelling a paid order also shows the refund
out = drive(admin.kitchen_queue, ["1", "2", "y"])  # oldest open order -> Cancelled
check("staff cancel shows refund", "Refund due:" in out, out)

check("change_given helper", storage.change_given(ana_cash) == 3.83)
finish()
