"""Accounts, password/PIN hashing, and lockout after too many wrong tries."""
import hashlib
import math
import secrets
import time

from restaurant.storage import DATA_DIR
from restaurant.storage import _write_lines_atomically
from restaurant.storage import normalize_text

ADMIN_TXT_FILE = DATA_DIR / "admin_accounts.txt"
CUSTOMER_TXT_FILE = DATA_DIR / "customer_accounts.txt"
LOGIN_ATTEMPTS_TXT_FILE = DATA_DIR / "login_attempts.txt"

PIN_MIN_LENGTH = 4
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 5

KIND_ADMIN = "admin"
KIND_CUSTOMER = "customer"


def _now():
    """Current time in seconds. Tests replace this to simulate time passing."""
    return time.time()


# ================================================================ hashing

def hash_secret(secret, salt=None):
    """Return (salt, hash) for a password or PIN using salted SHA-256."""
    if salt is None:
        salt = secrets.token_hex(8)
    digest = hashlib.sha256((salt + secret).encode("utf-8")).hexdigest()
    return salt, digest


def verify_secret(secret, record):
    """Check a password/PIN against a stored record.

    A record is either {"salt": ..., "hash": ...} or, for accounts saved
    before hashing was added, {"plain": ...}.
    """
    if "plain" in record:
        return secrets.compare_digest(record["plain"], secret)

    _, digest = hash_secret(secret, record["salt"])
    return secrets.compare_digest(record["hash"], digest)


def make_secret_record(secret):
    salt, digest = hash_secret(secret)
    return {"salt": salt, "hash": digest}


def validate_pin(pin):
    """Return the cleaned PIN, or raise ValueError explaining the rule."""
    pin = pin.strip()
    if not pin.isdigit() or len(pin) < PIN_MIN_LENGTH:
        raise ValueError("PIN must be at least " + str(PIN_MIN_LENGTH) + " digits.")
    return pin


# ================================================================ account files

def _load_secret_accounts(path):
    # Line formats: "name:salt:hash" (hashed) or "name:password" (legacy plain text).
    accounts = {}

    if path.exists():
        with open(path, "r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if line == "" or ":" not in line:
                    continue

                parts = line.split(":")
                if len(parts) == 3:
                    accounts[parts[0]] = {"salt": parts[1], "hash": parts[2]}
                elif len(parts) == 2:
                    accounts[parts[0]] = {"plain": parts[1]}

    return accounts


def _save_secret_accounts(path, accounts):
    lines = []
    for name, record in accounts.items():
        if "plain" in record:
            # Never write plain text back out; hash it on save.
            record = make_secret_record(record["plain"])
            accounts[name] = record
        lines.append(name + ":" + record["salt"] + ":" + record["hash"])
    _write_lines_atomically(path, lines)


def load_admin_accounts():
    return _load_secret_accounts(ADMIN_TXT_FILE)


def save_admin_accounts(accounts):
    _save_secret_accounts(ADMIN_TXT_FILE, accounts)


def load_customer_accounts():
    """Keys are normalized customer names."""
    return _load_secret_accounts(CUSTOMER_TXT_FILE)


def save_customer_accounts(accounts):
    _save_secret_accounts(CUSTOMER_TXT_FILE, accounts)


# ================================================================ lockout

def _account_key(kind, name):
    # Admin usernames are exact; customer names ignore case and extra spaces.
    return (kind, name if kind == KIND_ADMIN else normalize_text(name))


def _load_attempts():
    """{(kind, name): {"fails": int, "locked_until": seconds}}"""
    attempts = {}

    if not LOGIN_ATTEMPTS_TXT_FILE.exists():
        return attempts

    with open(LOGIN_ATTEMPTS_TXT_FILE, "r", encoding="utf-8") as file:
        for line in file:
            parts = line.rstrip("\n").split("|")
            if len(parts) != 4 or parts[0] not in (KIND_ADMIN, KIND_CUSTOMER):
                continue
            try:
                attempts[(parts[0], parts[1])] = {"fails": int(parts[2]), "locked_until": float(parts[3])}
            except ValueError:
                continue

    return attempts


def _save_attempts(attempts):
    lines = [
        kind + "|" + name + "|" + str(entry["fails"]) + "|" + str(entry["locked_until"])
        for (kind, name), entry in attempts.items()
    ]
    if lines:
        _write_lines_atomically(LOGIN_ATTEMPTS_TXT_FILE, lines)
    elif LOGIN_ATTEMPTS_TXT_FILE.exists():
        LOGIN_ATTEMPTS_TXT_FILE.unlink()


def lock_minutes_left(kind, name):
    """Whole minutes until the account unlocks (0 if it isn't locked)."""
    entry = _load_attempts().get(_account_key(kind, name))
    if entry is None:
        return 0

    seconds_left = entry["locked_until"] - _now()
    return math.ceil(seconds_left / 60) if seconds_left > 0 else 0


def record_failed_attempt(kind, name):
    """Count a wrong password/PIN. Returns (now_locked, tries_left)."""
    attempts = _load_attempts()
    key = _account_key(kind, name)
    entry = attempts.get(key, {"fails": 0, "locked_until": 0.0})

    if entry["locked_until"] <= _now() and entry["fails"] >= MAX_FAILED_ATTEMPTS:
        entry = {"fails": 0, "locked_until": 0.0}  # an old lock that has run out

    entry["fails"] += 1
    now_locked = entry["fails"] >= MAX_FAILED_ATTEMPTS
    if now_locked:
        entry["locked_until"] = _now() + LOCK_MINUTES * 60

    attempts[key] = entry
    _save_attempts(attempts)
    return now_locked, max(MAX_FAILED_ATTEMPTS - entry["fails"], 0)


def record_successful_login(kind, name):
    unlock_account(kind, name)


def unlock_account(kind, name):
    attempts = _load_attempts()
    if attempts.pop(_account_key(kind, name), None) is not None:
        _save_attempts(attempts)


def locked_accounts():
    """[(kind, name, minutes_left)] for accounts that are locked right now."""
    result = []
    now = _now()
    for (kind, name), entry in sorted(_load_attempts().items()):
        if entry["locked_until"] > now:
            result.append((kind, name, math.ceil((entry["locked_until"] - now) / 60)))
    return result


def lockout_message(minutes):
    return (
        "Too many wrong tries. This account is locked for "
        + str(minutes)
        + " more minute"
        + ("" if minutes == 1 else "s")
        + "."
    )
