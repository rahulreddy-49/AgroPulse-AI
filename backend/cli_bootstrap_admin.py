"""
One-time administrator bootstrap CLI for AgroPulse-AI (`agropulse_app.db`).

Reads credentials from environment variables (`BOOTSTRAP_ADMIN_EMAIL`,
`BOOTSTRAP_ADMIN_PASSWORD`, optional `BOOTSTRAP_ADMIN_NAME`) or interactive
hidden prompt (`getpass`), NEVER hardcodes passwords and NEVER prints secrets.
"""

from __future__ import annotations

import getpass
import os
import sys

from services.auth_service import AuthService


def main() -> int:
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    display_name = os.getenv("BOOTSTRAP_ADMIN_NAME", "Platform Administrator").strip() or "Platform Administrator"

    if not email:
        email = input("Administrator email: ").strip()
    if not password:
        password = getpass.getpass("Administrator password (>=10 chars, letters + digits): ")

    svc = AuthService()
    try:
        user = svc.bootstrap_admin(email=email, password=password, display_name=display_name)
    except Exception as exc:
        print(f"Bootstrap failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(f"Admin bootstrap ready: id={user['id']} role={user['role']} status={user['account_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
