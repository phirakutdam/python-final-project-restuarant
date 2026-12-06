"""ui.py checks: color detection, aligned colored tables, ASCII fallback."""
import contextlib, io, os, re, sys
from pathlib import Path
proj = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import check, finish
from restaurant import ui

ANSI = re.compile(r"\033\[[0-9;]*m")

class FakeStream(io.StringIO):
    def __init__(self, tty, encoding):
        super().__init__(); self._tty = tty; self._enc = encoding
    def isatty(self): return self._tty
    @property
    def encoding(self): return self._enc

def capture(func, tty=False, encoding="utf-8"):
    stream = FakeStream(tty, encoding)
    with contextlib.redirect_stdout(stream):
        ui.configure()
        func()
    ui.configure()
    return stream.getvalue()

for var in ("NO_COLOR", "FORCE_COLOR"):
    os.environ.pop(var, None)

out = capture(lambda: ui.success("Saved."), tty=False)
check("no color when not a terminal", out == "\u2714 Saved.\n", repr(out))

os.environ["FORCE_COLOR"] = "1"
out = capture(lambda: ui.success("Saved."), tty=False)
check("FORCE_COLOR turns color on", "\033[92m" in out and ANSI.sub("", out) == "\u2714 Saved.\n", repr(out))

os.environ["NO_COLOR"] = "1"
out = capture(lambda: ui.success("Saved."), tty=False)
check("NO_COLOR beats FORCE_COLOR", "\033[" not in out, repr(out))
del os.environ["NO_COLOR"]

# Colored cells must not break column alignment (FORCE_COLOR still on)
def colored_table():
    ui.table(["#", "Status", "Total"],
             [["1", ui.status_cell("Pending"), "$5.00"],
              ["10", ui.status_cell("Completed"), "$120.00"]],
             align="rlr")
out = capture(colored_table)
plain = [ANSI.sub("", line) for line in out.splitlines()]
check("table has color codes", "\033[93m" in out and "\033[92m" in out, repr(out))
check("colored table rows line up", len({len(line) for line in plain}) == 1, repr(plain))
check("numbers right-aligned", plain[2].startswith("   1") and plain[3].startswith("  10") and plain[2].endswith("  $5.00"), repr(plain))
del os.environ["FORCE_COLOR"]

# ASCII fallback for consoles that can't print box characters
out = capture(lambda: (ui.title("MENU"), ui.success("ok"), ui.error("bad"), ui.table(["A"], [["x"]])), encoding="cp1252")
check("ASCII fallback under cp1252", out.encode("cp1252", errors="strict") is not None and "+====" in out and "+ ok" in out and "x bad" in out, repr(out))
out = capture(lambda: ui.title("MENU"), encoding="utf-8")
check("box characters under UTF-8", "\u2554" in out and "\u2551" in out, repr(out))

# Menu, money, pairs
out = capture(lambda: ui.menu(["Orders", ("8", "View"), ("10", "Analytics"), ("0", "Logout")]))
lines = out.splitlines()
check("menu keys right-aligned under heading", lines == ["  ORDERS", "     8  View", "    10  Analytics", "     0  Logout"], repr(lines))
check("money format", ui.money(5) == "$5.00" and ui.money(1234.5) == "$1234.50")
out = capture(lambda: ui.pairs([("Total", "$1.00"), ("Items sold", "3")]))
check("pairs aligned", out.splitlines() == ["  Total        $1.00", "  Items sold   3"], repr(out))

# Every module the user runs must import without starting
import importlib
for name in ("restaurant.ui", "restaurant.storage", "restaurant.admin", "restaurant.customer", "main"):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        importlib.import_module(name)
    check(name + " imports quietly", stream.getvalue() == "", stream.getvalue())
finish()
