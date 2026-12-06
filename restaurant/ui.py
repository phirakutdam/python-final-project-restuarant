"""Terminal styling helpers: colors, boxed titles, menus, tables and messages.

Uses plain ANSI escape codes, so no extra packages are needed. Colors switch
off automatically when they would show up as junk:
  - output is not a terminal (piped to a file, or captured by tests)
  - running inside IDLE, which can't display ANSI codes
  - the NO_COLOR environment variable is set
Set FORCE_COLOR=1 to turn colors on anyway (for example in a PyCharm console).
"""
import os
import sys

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"

STATUS_COLORS = {
    "pending": YELLOW,
    "preparing": CYAN,
    "served": BLUE,
    "completed": GREEN,
    "cancelled": RED,
}

# Unicode symbols and the ASCII used when the output can't encode them.
_SYMBOLS = {
    "tl": ("╔", "+"), "tr": ("╗", "+"), "bl": ("╚", "+"), "br": ("╝", "+"),
    "h2": ("═", "="), "v2": ("║", "|"), "h1": ("─", "-"),
    "ok": ("✔", "+"), "bad": ("✘", "x"), "warn": ("!", "!"), "dot": ("•", "*"),
    "arrow": ("›", ">"),
    "mid": (" · ", " - "),
}

_settings = {"color": None, "unicode": None}


def _enable_windows_ansi():
    """Turn on ANSI escape handling in the Windows console. Returns success."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # standard output
        mode = ctypes.c_uint32()

        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False

        enable_virtual_terminal = 0x0004
        if mode.value & enable_virtual_terminal:
            return True

        return bool(kernel32.SetConsoleMode(handle, mode.value | enable_virtual_terminal))
    except (AttributeError, OSError, ValueError):
        return False


def _detect_color():
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    if "idlelib" in sys.modules:
        return False

    try:
        if not sys.stdout.isatty():
            return False
    except (AttributeError, ValueError):
        return False

    if os.name == "nt":
        return _enable_windows_ansi()

    return True


def _detect_unicode():
    encoding = getattr(sys.stdout, "encoding", None)
    if not encoding:
        return True

    sample = "".join(symbol for symbol, _ in _SYMBOLS.values())
    try:
        sample.encode(encoding)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def configure(color=None, unicode=None):
    """Reset detection. Pass True/False to force a setting, or None to re-detect."""
    _settings["color"] = color
    _settings["unicode"] = unicode


def color_enabled():
    if _settings["color"] is None:
        _settings["color"] = _detect_color()
    return _settings["color"]


def unicode_enabled():
    if _settings["unicode"] is None:
        _settings["unicode"] = _detect_unicode()
    return _settings["unicode"]


def sym(name):
    fancy, plain = _SYMBOLS[name]
    return fancy if unicode_enabled() else plain


def paint(text, *codes):
    if not codes or not color_enabled():
        return text
    return "".join(codes) + text + RESET


# ---------------------------------------------------------------- headings

def title(text):
    """Boxed screen title."""
    width = max(len(text) + 10, 34)
    border = sym("h2") * width

    print()
    print(paint(sym("tl") + border + sym("tr"), CYAN))
    print(paint(sym("v2"), CYAN) + paint(text.center(width), BOLD, WHITE) + paint(sym("v2"), CYAN))
    print(paint(sym("bl") + border + sym("br"), CYAN))


def section(text):
    """Smaller heading for a screen inside a menu."""
    line = sym("h1") * 2 + " " + text + " "
    line += sym("h1") * max(36 - len(line), 3)
    print()
    print(paint(line, CYAN, BOLD))


# ---------------------------------------------------------------- menus

def menu(options):
    """Print numbered options.

    options is a list of (key, label) or (key, label, description) tuples.
    A plain string in the list is printed as a group heading; an empty string
    prints a blank spacer line. Descriptions are shown dimmed and aligned.
    """
    entries = [option for option in options if not isinstance(option, str)]
    key_width = max((len(entry[0]) for entry in entries), default=1)
    label_width = max((len(entry[1]) for entry in entries if len(entry) > 2), default=0)

    for option in options:
        if option == "":
            print()
            continue

        if isinstance(option, str):
            print("  " + paint(option.upper(), MAGENTA, BOLD))
            continue

        key, label = option[0], option[1]
        key_color = RED if key == "0" else YELLOW
        line = "    " + paint(key.rjust(key_width), key_color, BOLD) + "  "

        if len(option) > 2 and option[2]:
            line += label.ljust(label_width) + "   " + paint(option[2], DIM)
        else:
            line += label

        print(line)


def ask(prompt):
    """input() with a colored marker in front of the prompt."""
    return input(paint(sym("arrow") + " ", CYAN, BOLD) + prompt)


def confirm(prompt):
    """Ask a yes/no question. Only 'y' or 'yes' (any case, spaces ignored) count as yes."""
    return ask(prompt).strip().lower() in ("y", "yes")


# ---------------------------------------------------------------- messages

def success(message):
    print(paint(sym("ok") + " " + message, GREEN))


def error(message):
    print(paint(sym("bad") + " " + message, RED))


def warning(message):
    print(paint(sym("warn") + " " + message, YELLOW))


def info(message):
    print(paint(sym("dot") + " " + message, CYAN))


# ---------------------------------------------------------------- values

def money(amount):
    return "$" + format(amount, ".2f")


def cell(text, *codes):
    """A table cell whose color is applied after the column is padded."""
    return (str(text), codes)


def status_cell(status):
    return cell(status, STATUS_COLORS.get(status.strip().lower(), WHITE), BOLD)


def status(status_text):
    text, codes = status_cell(status_text)
    return paint(text, *codes)


def _split_cell(value):
    if isinstance(value, tuple):
        return value
    return (str(value), ())


def table(headers, rows, align=None, footer=None, indent=2):
    """Print an aligned table.

    headers: list of column titles, or None for no header row.
    rows / footer: lists of rows; each cell is a string or a cell(...).
        A plain string instead of a row prints a group heading line.
    align: string with one 'l' or 'r' per column (default: all left).
    """
    all_rows = [row for row in list(rows) + list(footer or []) if not isinstance(row, str)]
    if not headers and not all_rows:
        return
    columns = len(headers) if headers else max(len(row) for row in all_rows)
    align = align or "l" * columns

    widths = [0] * columns
    for row in ([headers] if headers else []) + all_rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(_split_cell(value)[0]))

    pad = " " * indent

    def render(row, extra_codes=()):
        parts = []
        for index in range(columns):
            text, codes = _split_cell(row[index]) if index < len(row) else ("", ())
            padded = text.rjust(widths[index]) if align[index] == "r" else text.ljust(widths[index])
            parts.append(paint(padded, *(tuple(codes) + tuple(extra_codes))))
        return pad + "  ".join(parts).rstrip()

    rule = pad + paint("  ".join(sym("h1") * width for width in widths), DIM)

    if headers:
        print(render(headers, (CYAN, BOLD)))
        print(rule)

    for row in rows:
        if isinstance(row, str):
            print(pad + paint(row.upper(), MAGENTA, BOLD))
        else:
            print(render(row))

    if footer:
        print(rule)
        for row in footer:
            print(render(row, (BOLD,)))


def menu_table(items):
    """Print menu item dicts as a numbered table, with a heading for each category.

    Pass items already in display order (storage.items_in_display_order), so
    the numbers shown match their positions in the list.
    """
    show_description = any(item["description"] for item in items)
    headers = ["#", "Item", "Price"] + (["Description"] if show_description else [])
    rows = []
    current_category = None

    for number, item in enumerate(items, start=1):
        if item["category"].strip().lower() != (current_category or "").strip().lower():
            current_category = item["category"]
            rows.append(current_category)

        name = item["name"]
        codes = ()
        if not item["available"]:
            name += " (Sold out)"
            codes = (DIM,)

        row = [cell(str(number), *codes), cell(name, *codes), cell(money(item["price"]), *codes)]
        if show_description:
            row.append(cell(item["description"], DIM))
        rows.append(row)

    table(headers, rows, align="rlrl")


def print_receipt(text):
    print()
    for line in text.splitlines():
        print("    " + paint(line, BOLD) if line.startswith("TOTAL") else "    " + line)


def run(main_function):
    """Run a program's main loop; Ctrl+C or end of input exits cleanly."""
    try:
        main_function()
    except (KeyboardInterrupt, EOFError):
        print()
        print("Goodbye!")


def pairs(items, indent=2):
    """Print aligned 'label  value' lines. Values may be strings or cell(...)."""
    width = max(len(label) for label, _ in items)
    for label, value in items:
        text, codes = _split_cell(value)
        print(" " * indent + paint(label.ljust(width), DIM) + "   " + paint(text, *codes))


def order_card(order, number, show_customer=False):
    """Print one saved order: header line, its items and totals."""
    header = [paint("#" + str(number), BOLD), order["timestamp"]]
    if show_customer:
        header.append(paint(order["customer_name"], BOLD))
    header.append(paint(order["order_id"], DIM))
    header.append(status(order["status"]))

    print()
    print("  " + "   ".join(header))

    details = []
    if order.get("order_type") == "Dine-in":
        details.append("Dine-in, table " + str(order["table"]))
    elif order.get("order_type") == "Takeaway":
        details.append("Takeaway")
    if order.get("payment_method") in ("Cash", "Card"):
        details.append("Paid by " + order["payment_method"].lower())
    if details:
        print("      " + paint(sym("mid").join(details), DIM))

    rows = []
    for item in order["items"]:
        rows.append([item["item_name"], "x" + str(item["quantity"]), money(item["subtotal"])])
        if item.get("note"):
            rows.append([cell("  note: " + item["note"], DIM), "", ""])

    footer = []
    extras = order["discount_amount"] > 0 or order.get("service_amount", 0) > 0 or order.get("tax_amount", 0) > 0
    if extras:
        footer.append(["Subtotal", "", money(order["gross_total"])])
    if order["discount_amount"] > 0:
        footer.append(["Discount " + str(order["discount_percent"]) + "%", "", "-" + money(order["discount_amount"])])
    if order.get("service_amount", 0) > 0:
        footer.append(["Service charge", "", money(order["service_amount"])])
    if order.get("tax_amount", 0) > 0:
        footer.append(["Tax", "", money(order["tax_amount"])])
    footer.append(["Total", "", money(order.get("grand_total", order["net_total"]))])

    table(None, rows, align="lrr", footer=footer, indent=6)

    if order["status"].strip().lower() == "cancelled" and order.get("payment_method") in ("Cash", "Card"):
        print("      " + paint("Refund due: " + money(order["grand_total"]) + " (" + order["payment_method"].lower() + ")", YELLOW, BOLD))
