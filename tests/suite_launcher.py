"""main.py launcher checks. Usage: python main_test.py <project_copy_dir>"""
import contextlib, io, os, sys
from pathlib import Path
proj = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(proj))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import drive, check, has_pair, finish

out = io.StringIO()
with contextlib.redirect_stdout(out):
    import main  # importing must not start the program
check("importing main.py starts nothing", out.getvalue() == "", out.getvalue())

o = drive(main.main, [
    "1", "1", "", "0",                     # Customer -> Browse Menu (Enter to finish) -> Back
    "2", "1", "Dom", "Dom007", "0", "0",   # Admin -> login -> Logout -> Back
    "9",                                   # invalid choice
    "0",                                   # Exit
])
check("customer part opens", "CUSTOMER MENU" in o and has_pair(o, "Pizza", "$5.00"), o)
check("admin part opens and logs in", "Login successful." in o and "ADMIN MENU" in o, o)
check("returns to role menu after each part", o.count("RESTAURANT SYSTEM") == 4, str(o.count("RESTAURANT SYSTEM")))
check("admin says Back, not Goodbye, from launcher", o.count("Goodbye!") == 1 and "0  Back" in o, o)
check("invalid choice handled", "Invalid choice." in o, o)
finish()
