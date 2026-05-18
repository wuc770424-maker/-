"""
Generate an offline activation key for CASE1.6.

Usage:
    python tools\generate_license_key.py
    python tools\generate_license_key.py 2027-12-31
"""

import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import app  # noqa: E402
import license_control  # noqa: E402


def main():
    if len(sys.argv) > 1:
        expires_at = sys.argv[1]
        datetime.date.fromisoformat(expires_at)
    else:
        expires_at = (datetime.date.today() + datetime.timedelta(days=365)).isoformat()

    print("到期日期:", expires_at)
    print("授权密钥:", license_control.make_key(app, expires_at))


if __name__ == "__main__":
    main()
