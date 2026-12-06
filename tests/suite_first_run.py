import builtins, contextlib, io, sys
from pathlib import Path
proj = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(proj))
from restaurant import storage, admin
answers = iter(["1", "Boss", "secret", "secret", "1", "Boss", "secret", "0", "0"])
fake = lambda p="": next(answers)
builtins.input = fake; admin.getpass = fake
out = io.StringIO()
with contextlib.redirect_stdout(out):
    admin.main()
o = out.getvalue()
ok = "No admin accounts exist yet." in o and "Account created." in o and "Login successful." in o
print("PASS first-run bootstrap" if ok else "FAIL first-run bootstrap\n" + o)
