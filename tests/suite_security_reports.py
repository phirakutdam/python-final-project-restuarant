"""Security and reports: lockout after wrong tries, unlocking, settings, CSV export."""
import csv
import os
import sys
from pathlib import Path

proj = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import check, checkout_answers, drive, finish, fresh_customer
from restaurant import admin, customer, reports, security, storage

admin.current_admin_username = "Dom"
real_now = security._now


def wrong_pins(count):
    outputs = []
    for _ in range(count):
        fresh_customer()
        outputs.append(drive(customer.my_orders, ["Lia", "0000"]))
    return outputs


# A customer account with one order
fresh_customer([("Pizza", 5.0, 1, "no onions")])
drive(customer.checkout, checkout_answers("Lia", ["2222", "2222"]))

# ================================================================ customer lockout
outs = wrong_pins(4)
check("tries left counts down", "4 tries left" in outs[0] and "1 try left" in outs[3], outs[3])
out = wrong_pins(1)[0]
check("5th wrong PIN locks", "locked for 5 more minutes" in out, out)

fresh_customer()
out = drive(customer.my_orders, ["Lia"])  # PIN isn't even asked while locked
check("correct PIN refused while locked", "Too many wrong tries" in out and "ORD-" not in out, out)
check("lock listed for staff", security.locked_accounts()[0][:2] == ("customer", "lia"), repr(security.locked_accounts()))

security._now = lambda: real_now() + 4 * 60
check("minutes left counts down", security.lock_minutes_left(security.KIND_CUSTOMER, "Lia") == 1)
security._now = lambda: real_now() + 5 * 60 + 1
fresh_customer()
out = drive(customer.my_orders, ["Lia", "2222", "0"])
check("lock expires after 5 minutes", "ORD-" in out, out)
security._now = real_now
check("successful login clears the count", security.locked_accounts() == [] and not (proj / "data" / "login_attempts.txt").exists())

# Reset PIN also unlocks
wrong_pins(5)
out = drive(admin.reset_customer_pin, ["lia", "7777", "7777"])
check("reset PIN unlocks", "PIN reset" in out and security.lock_minutes_left(security.KIND_CUSTOMER, "Lia") == 0, out)
fresh_customer()
check("new PIN works after reset", "ORD-" in drive(customer.my_orders, ["Lia", "7777", "0"]))

# Unlock Account screen
out = drive(admin.unlock_account, [])
check("unlock screen with nothing locked", "No accounts are locked" in out, out)
for _ in range(5):
    fresh_customer()
    drive(customer.my_orders, ["Lia", "0000"])
out = drive(admin.unlock_account, ["1"])
check("staff unlock works", "Unlocked customer account lia." in out and security.locked_accounts() == [], out)

# ================================================================ admin lockout
for _ in range(2):
    drive(admin.login, ["Dom", "bad"])
drive(admin.login, ["Dom", "Dom007"])
for _ in range(4):
    out = drive(admin.login, ["Dom", "bad"])
check("successful login resets the admin count", "1 try left" in out, out)
out = drive(admin.login, ["Dom", "bad"])
check("admin locked after 5 wrong passwords", "locked for 5 more minutes" in out, out)
out = drive(admin.login, ["Dom"])
check("admin login refused while locked", "Too many wrong tries" in out, out)
security.unlock_account(security.KIND_ADMIN, "Dom")
check("admin can log in after unlock", "Login successful." in drive(admin.login, ["Dom", "Dom007"]))

# ================================================================ settings
out = drive(admin.settings_menu, ["1", "10", "2", "5", "0"])
check("settings saved", storage.load_settings() == {"tax_percent": 10.0, "service_percent": 5.0}, repr(storage.load_settings()))
check("settings screen shows values", "Tax" in out and "10%" in out and "5%" in out, out)
check("setting change logged", storage.load_menu_history()[0]["action"] == "SETTING")
out = drive(admin.settings_menu, ["1", "60", "1", "abc", "1", "", "0"])
check("out-of-range percent refused", "between 0 and 50" in out, out)
check("non-number percent refused", "Enter a number" in out, out)
check("Enter leaves it unchanged", "Not changed." in out and storage.load_settings()["tax_percent"] == 10.0, out)
(proj / "data" / "settings.txt").write_text("tax_percent=oops\nservice_percent=99\nother=1\n", encoding="utf-8")
check("damaged settings fall back to 0", storage.load_settings() == {"tax_percent": 0.0, "service_percent": 0.0})
storage.save_settings({"tax_percent": 10.0, "service_percent": 0.0})

fresh_customer([("Burger", 4.0, 2)])
drive(customer.checkout, checkout_answers("Lia", ["7777"], order_type=("1", "3"), payment=("1", "10")))

# ================================================================ CSV export
out = drive(admin.export_sales, ["1"])
path = proj / "output" / "reports" / "sales_all-time.csv"
check("export reports file and count", path.exists() and "Exported 3 orders (All time)" in out, out)

with open(path, encoding="utf-8-sig", newline="") as file:
    rows = list(csv.reader(file))
check("CSV header", rows[0] == reports.COLUMNS, repr(rows[0]))
check("one row per order, oldest first", len(rows) == 4 and rows[1][3] == "Dom" and rows[3][3] == "Lia", repr(rows))
lia_cash = dict(zip(rows[0], rows[3]))
check(
    "CSV row values",
    (lia_cash["Type"], lia_cash["Table"], lia_cash["Items"], lia_cash["Subtotal"], lia_cash["Tax"], lia_cash["Total"],
     lia_cash["Payment"], lia_cash["Amount Paid"], lia_cash["Status"])
    == ("Dine-in", "3", "Burger x2", "8.00", "0.80", "8.80", "Cash", "10.00", "Pending"),
    repr(lia_cash),
)
check("notes appear in CSV items", dict(zip(rows[0], rows[2]))["Items"] == "Pizza x1 (no onions)", repr(rows[2]))
check("old order has empty payment columns", dict(zip(rows[0], rows[1]))["Payment"] == "" and dict(zip(rows[0], rows[1]))["Type"] == "")

out = drive(admin.export_sales, ["5", "2026-04-01", "2026-04-30"])
april = proj / "output" / "reports" / "sales_2026-04-01_to_2026-04-30.csv"
with open(april, encoding="utf-8-sig", newline="") as file:
    april_rows = list(csv.reader(file))
check("period export only has that period", "Exported 1 order " in out and len(april_rows) == 2 and april_rows[1][3] == "Dom", out)
out = drive(admin.export_sales, ["5", "2026-02-30"])
check("bad export date refused", "Dates must look like" in out, out)

finish()
