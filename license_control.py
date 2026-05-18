"""
Offline license control for CASE1.6.

The license file stores only local dates. Activation keys are generated with
HMAC so the system can verify them without network access.
"""

import datetime
import hashlib
import hmac
import json
import os


LICENSE_FILE = "license.json"
KEY_PREFIX = "CASE16"


def today():
    return datetime.date.today()


def parse_date(value):
    return datetime.date.fromisoformat(value)


def add_days(day, days):
    return day + datetime.timedelta(days=days)


def license_path(app):
    return os.path.join(app.root_path, LICENSE_FILE)


def _secret(app):
    return app.config.get("LICENSE_KEY_SECRET", app.config.get("SECRET_KEY", "case1.6"))


def key_signature(app, expires_at):
    msg = f"{KEY_PREFIX}:{expires_at}".encode("utf-8")
    return hmac.new(_secret(app).encode("utf-8"), msg, hashlib.sha256).hexdigest()[:16].upper()


def make_key(app, expires_at):
    return f"{KEY_PREFIX}-{expires_at.replace('-', '')}-{key_signature(app, expires_at)}"


def verify_key(app, key):
    parts = (key or "").strip().upper().split("-")
    if len(parts) != 3 or parts[0] != KEY_PREFIX:
        return None, "密钥格式不正确"

    raw_date = parts[1]
    if len(raw_date) != 8 or not raw_date.isdigit():
        return None, "密钥日期不正确"

    expires_at = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
    try:
        expiry = parse_date(expires_at)
    except ValueError:
        return None, "密钥日期无效"

    expected = key_signature(app, expires_at)
    if not hmac.compare_digest(parts[2], expected):
        return None, "密钥校验失败"
    if expiry <= today():
        return None, "密钥已过期"

    return expires_at, None


def load_license(app):
    path = license_path(app)
    if not os.path.exists(path):
        now = today()
        data = {
            "started_at": now.isoformat(),
            "expires_at": add_days(now, 365).isoformat(),
            "last_activated_at": now.isoformat(),
        }
        save_license(app, data)
        return data

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_license(app, data):
    path = license_path(app)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def activate(app, key):
    expires_at, error = verify_key(app, key)
    if error:
        return None, error

    data = load_license(app)
    data["expires_at"] = expires_at
    data["last_activated_at"] = today().isoformat()
    save_license(app, data)
    return data, None


def status(app):
    data = load_license(app)
    expiry = parse_date(data["expires_at"])
    remaining_days = (expiry - today()).days
    warning_days = int(app.config.get("LICENSE_WARNING_DAYS", 90))
    return {
        "started_at": data.get("started_at"),
        "expires_at": data["expires_at"],
        "remaining_days": remaining_days,
        "is_expired": remaining_days < 0,
        "expires_today": remaining_days == 0,
        "should_warn": 0 <= remaining_days <= warning_days,
    }
