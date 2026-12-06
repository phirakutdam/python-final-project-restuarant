"""Run every test suite. Usage (from the project folder): python tests/run_all.py

Each suite runs on its own temporary copy of the project, filled with the
sample data in tests/fixtures/, so your real data/ folder is never touched
and the results don't depend on what you've done in the app.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_DIR = TESTS_DIR.parent
FIXTURES_DIR = TESTS_DIR / "fixtures"

# (suite file, needs sample data?) - the first-run suite starts with no data at all.
SUITES = [
    ("suite_core.py", True),
    ("suite_order_status.py", True),
    ("suite_features.py", True),
    ("suite_bugfixes.py", True),
    ("suite_cart_rename_dates.py", True),
    ("suite_payments.py", True),
    ("suite_menu_categories.py", True),
    ("suite_security_reports.py", True),
    ("suite_navigation.py", True),
    ("suite_launcher.py", True),
    ("suite_ui.py", True),
    ("suite_first_run.py", False),
]


def make_project_copy(with_data):
    copy_dir = Path(tempfile.mkdtemp(prefix="restaurant_test_"))
    shutil.copy2(PROJECT_DIR / "main.py", copy_dir / "main.py")
    shutil.copytree(
        PROJECT_DIR / "restaurant",
        copy_dir / "restaurant",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    if with_data:
        shutil.copytree(FIXTURES_DIR, copy_dir / "data")
    return copy_dir


def main():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("FORCE_COLOR", None)
    env.pop("NO_COLOR", None)

    total_passed = 0
    total_failed = 0
    broken_suites = []

    for suite, with_data in SUITES:
        copy_dir = make_project_copy(with_data)
        try:
            done = subprocess.run(
                [sys.executable, str(TESTS_DIR / suite), str(copy_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=120,
            )
        finally:
            shutil.rmtree(copy_dir, ignore_errors=True)

        lines = done.stdout.splitlines()
        passed = sum(1 for line in lines if line.startswith("PASS "))
        failed_lines = [line for line in lines if line.startswith("FAIL ")]
        total_passed += passed
        total_failed += len(failed_lines)

        crashed = done.returncode != 0 and not failed_lines
        status = "ok" if done.returncode == 0 and not failed_lines else "FAILED"
        print(suite.ljust(28) + str(passed).rjust(3) + " passed, " + str(len(failed_lines)) + " failed   " + status)

        for line in failed_lines:
            print("    " + line[:300])
        if crashed:
            broken_suites.append(suite)
            print("    suite crashed:")
            print("    " + (done.stderr or done.stdout)[-1500:].replace("\n", "\n    "))

    print()
    print("TOTAL: " + str(total_passed) + " passed, " + str(total_failed) + " failed"
          + (", " + str(len(broken_suites)) + " suite(s) crashed" if broken_suites else ""))
    sys.exit(0 if total_failed == 0 and not broken_suites else 1)


if __name__ == "__main__":
    main()
