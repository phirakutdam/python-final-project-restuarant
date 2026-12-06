# Restaurant Ordering System (CSA Final Project)

A console-based restaurant ordering system written in Python, with a customer part and an admin part, and a colored, table-based terminal interface. All data is stored in plain text files next to the code.

## Problem

Small restaurants often take orders on paper. This makes it hard to:

- keep the menu and prices up to date,
- know who ordered what, where it goes, and how much was earned,
- take payment and give a receipt,
- reward returning customers.

## Solution

| User | What they can do |
| --- | --- |
| **Customer** | Browse the menu by category, add items with an optional kitchen note, edit the cart, choose dine-in (with a table number) or takeaway, pay by cash or card, get a receipt, follow each order's status, and cancel an order while it is still pending. The cart is saved, so it isn't lost if the program closes. |
| **Admin** | Manage the menu (categories, descriptions, prices, sold out), run the kitchen queue, view orders and receipts, see sales analytics for any date range and export them to CSV, manage admin accounts and customer PINs, unlock locked accounts, and set the tax and service charge. |

## How to run

Requires Python 3.8 or newer. No extra packages are needed.

```bash
python main.py
```

`main.py` asks you to choose **Customer** or **Admin**. Leaving either part brings you back to this role menu.

You can also open one part on its own (from the project folder):

```bash
python -m restaurant.customer   # customer ordering only
python -m restaurant.admin      # admin only
```

Running `restaurant/customer.py` or `restaurant/admin.py` directly (for example with an IDE's Run button) works too. Press Ctrl+C at any time to quit. Password and PIN input is hidden while you type. Some IDE consoles (for example IDLE) can't hide input and will show a warning; a normal terminal works fine.

## Using the menus

Type the number of an option and press Enter. **0** always means Back, Exit or Logout.

### Customer menu

| Option | What it does |
| --- | --- |
| **1 Browse Menu & Order** | Shows the menu grouped by category, with descriptions. Sold-out items are marked and can't be picked. Pick an item number, a quantity and an optional note for the kitchen ("no onions"); keep adding items, and press Enter when done. |
| **2 My Cart** | Shows the cart, then: 1 Change Quantity (0 removes), 2 Edit Note, 3 Remove Item. |
| **3 Checkout & Pay** | Dine-in (asks for a table number) or takeaway, sign in, check the summary, then pay. |
| **4 My Orders** | Your orders with their status, then: 1 View Receipt, 2 Cancel a Pending Order. |
| **0 Back / Sign out** | Signs you out; your cart stays saved. |

You only sign in (name and PIN) **once per visit**: after checkout or My Orders, the menu shows *Signed in: name* until you press Back.

### Admin menu

| Group | Options |
| --- | --- |
| **1 Menu Management** | View Menu · Add Food · Edit Food (name, price, category or description) · Mark Sold Out / Available · Delete Food · Create New Menu · Remove Menu · Menu History |
| **2 Kitchen & Orders** | Kitchen Queue (update status) · Order History · View Receipt |
| **3 Reports** | Analytics · Export Sales CSV |
| **4 Accounts** | Create Admin Account · Change My Password · Remove Admin · Reset Customer PIN · Unlock Account |
| **5 Settings** | Set Tax % · Set Service Charge % |

The admin menu also shows how many orders are waiting in the kitchen queue.

## Features

### Checkout, payment and receipts

1. The cart is brought up to date with the menu (see *Saved cart* below).
2. **Dine-in** (table number 1–200) or **Takeaway**.
3. Sign in, or create a PIN on your first order.
4. The summary shows the subtotal, loyalty discount, service charge, tax and final total.
5. Payment:
   - **Cash:** enter the amount given. It must cover the total, and the change is shown.
   - **Card:** simulated; the payment is approved straight away.
6. The receipt is shown on screen and saved to `output/receipts/<order id>.txt`. It can be shown again from *My Orders* or *Kitchen & Orders → View Receipt*.

**How totals are calculated** (each rounded to cents):

```
subtotal          = sum of price × quantity
net               = subtotal − loyalty discount
service charge    = net × service %
tax               = (net + service charge) × tax %
total             = net + service charge + tax
```

Tax and service charge are set in *Settings*. Both start at 0% and can be 0–50%. A change applies to new orders only.

### Menu categories and sold out

- Every food has a **category** (for example Mains, Drinks) and an optional short **description**. When adding or editing, pick an existing category by number or type a new one; typing an existing name in different capitals reuses it.
- **Mark Sold Out** stops customers ordering a food without deleting it. Sold-out items are shown dimmed and are removed from carts with a message. Mark it available again when it's back.
- Menu files from older versions (`name|price`) still load: those items go into the category **Other**.

### Saved cart

- The cart is saved to `data/cart.txt` every time it changes, so closing the program (or a crash) doesn't lose it. It is cleared after checkout.
- When the customer menu opens and a saved cart exists, it asks *"Continue with this cart?"*. This matters on a shared screen, where the cart may belong to the previous customer. Answering no discards it.
- Pressing **Back** keeps the cart saved but clears it from the screen, so the next person is asked first.
- The same food with a **different note** stays on its own cart line; the same food with the same note is merged.
- Whenever the cart is shown or used, it is brought up to date with the menu:
  - **renamed** foods switch to their new name ("Tacco is now called Taco"), even after several renames,
  - **changed prices** are updated and the customer is told,
  - **deleted** or **sold-out** foods are removed, with a message.

### Order status

Every order starts as **Pending** at checkout. Staff move it forward in *Kitchen & Orders → Kitchen Queue*, which lists open orders oldest first, with the table number (or takeaway) and kitchen notes:

```
Pending ──▶ Preparing ──▶ Served ──▶ Completed
   │            │
   └────────────┴──▶ Cancelled
```

- An order can only move one step forward. Staff can cancel it while Pending or Preparing; **customers can cancel their own order while it is still Pending** (in *My Orders*).
- **Completed** and **Cancelled** are final. Cancelling asks for confirmation. If the order was paid, the **refund due** (amount and cash/card) is shown, and it appears on the receipt.
- Orders saved before order status existed were all marked Completed, so they stay Completed.

### Reports

- *Analytics* first asks for a period: **All time** (or just press Enter), **Today**, **Last 7 days**, **This month**, or **Custom dates** (`YYYY-MM-DD`; leave the end date empty for today). It shows completed orders, sales after discounts, service charge, tax collected, total collected, items sold, average order value, top items, orders by status and recent orders. Money figures count **Completed** orders only.
- *Export Sales CSV* uses the same period choice and writes one row per order to `output/reports/` (for example `sales_all-time.csv`). The file opens directly in Excel.
- Old records without a timestamp are only included in All time.

### Loyalty discount

At checkout, the customer's earlier orders are counted, except cancelled ones. Orders that are still Pending, Preparing or Served count too, because the discount is locked in when the customer pays:

| Order number | Discount |
| --- | --- |
| 5th to 9th | 5% |
| 10th to 14th | 10% |
| 15th and later | 15% |

### Accounts and security

- **Customers** get a name plus a PIN of at least 4 digits, created at their first checkout. The PIN is needed to check out under that name and to view its orders, so nobody else can see someone's history or use their discount.
- **Admins** log in with a username and password. On a fresh install with no admins, the admin part asks you to create the first admin account. After that, only a logged-in admin can create more admins. Admins can change their own password and remove other admins, but not themselves, so there is always at least one admin.
- **Lockout:** after **5 wrong PINs or passwords** in a row, that account is locked for **5 minutes**, and the message shows how long is left. A correct login resets the count. Staff can unlock it early with *Accounts → Unlock Account*; *Reset Customer PIN* also unlocks.
- **Forgotten PIN:** a staff member resets it with *Accounts → Reset Customer PIN*, after checking it is really that customer.
- Passwords and PINs are stored as salted SHA-256 hashes, never as plain text. Old plain-text admin passwords are upgraded automatically at the next login.

## Colors and layout

Screens use boxed titles, aligned tables and colors: green for success, red for errors, yellow for warnings, and a different color for each order status. It is all built in with standard terminal codes, so nothing extra needs installing.

- Colors switch off automatically when the output isn't a real terminal (for example when piped to a file) and inside IDLE, which can't display them.
- Set the environment variable `NO_COLOR=1` to turn colors off, or `FORCE_COLOR=1` to force them on (for example in a PyCharm run console).
- If the console can't print box-drawing characters, plain ASCII (`+==+`, `-`) is used instead.

## Input rules

- **Prices** and cash amounts must be a number from 0 to 100,000 and are rounded to cents (4.999 becomes 5.00).
- **Quantities** are 1 to 100 of one item per order.
- **Table numbers** are 1 to 200.
- **Kitchen notes** and **descriptions** are optional, up to 60 and 80 characters, and can't contain `|`.
- **Names** ignore capital letters and extra spaces, so `Dom  Dom` and `dom dom` are the same customer. The same food name can't be on the menu twice.
- **Yes/no questions** accept `y` or `yes`; anything else counts as no. Deleting a food, removing the menu, cancelling an order and removing an admin all ask first.

## Data files

All data is saved in the `data/` folder, which is created automatically if it's missing. Older file formats are still read; files are rewritten in the current format the next time they are saved.

| File | Contents |
| --- | --- |
| `menu_items.txt` | `name\|price\|category\|available(1/0)\|description` |
| `orders.txt` | one line per ordered item: `timestamp\|order_id\|customer\|item\|unit_price\|qty\|subtotal\|status\|discount_%\|discount_amount\|net_total\|gross_total\|service\|tax\|total\|payment\|amount_paid\|order_type\|table\|note` |
| `menu_history.txt` | `timestamp\|admin\|action\|item\|old\|new\|details` (menu changes and setting changes) |
| `settings.txt` | `tax_percent=` and `service_percent=` |
| `admin_accounts.txt` | `username:salt:hash` |
| `customer_accounts.txt` | `name:salt:hash` (name stored in lowercase) |
| `login_attempts.txt` | `kind\|name\|wrong_tries\|locked_until`, only while someone has wrong tries |
| `menu_renames.txt` | `old_name\|new_name`, one line per rename, so saved carts can find renamed foods |
| `cart.txt` | `name\|price\|quantity\|note`: the saved cart; deleted after checkout |

Receipts and CSV reports are written to the `output/` folder, which is created when first needed.

## Project structure

```
CSA Final Project/
├── main.py              start here: asks for the role (Customer or Admin)
├── README.md
├── restaurant/          the program code
│   ├── customer.py      customer menu: browse, cart, checkout and payment, my orders
│   ├── admin.py         admin login and the five admin sub-menus
│   ├── storage.py       reading/saving data files, totals, discounts, order status, analytics
│   ├── security.py      accounts, password/PIN hashing, lockout
│   ├── receipts.py      receipt text and receipt files
│   ├── reports.py       CSV sales export
│   └── ui.py            colors, boxed titles, menus and tables for every screen
├── data/                the saved menu, orders, history, settings and accounts (.txt files)
├── output/              receipts and CSV reports (created when needed)
└── tests/               automated tests
    ├── run_all.py       runs every test suite
    ├── suite_*.py       one file per area (core, payments, menu, security, navigation, ...)
    └── fixtures/        sample data the tests start from (in the old file formats)
```

## Testing

```bash
python tests/run_all.py
```

Each suite runs on a temporary copy of the project filled with the sample data in `tests/fixtures/`, so your real `data/` folder is never changed. The sample data is kept in the old file formats, so every run also checks that old data still loads. The suites cover ordering and checkout, payments and receipts, tax and service charge, menu categories and sold out, kitchen notes and tables, PINs, lockout and loyalty discounts, order status and cancelling, reports and CSV export, settings, menu navigation, the saved cart, renamed foods, input rules, the colors and layout, and clean exits.
