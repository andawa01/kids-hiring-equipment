"""Create (or reset) an admin from the command line.

Usage: python -m app.create_admin you@example.com --name "Jane" [--role owner|staff]
The password is asked for interactively and checked against the password policy."""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.errors import DomainError
from app.core.security import hash_password, validate_password
from app.models.admin import Admin, AdminRole


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("email")
    ap.add_argument("--name", default="")
    ap.add_argument("--role", choices=[r.value for r in AdminRole], default="owner")
    args = ap.parse_args()
    email = args.email.lower()
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.")
        return 1
    try:
        validate_password(password, email)
    except DomainError as exc:
        print(exc.message)
        return 1
    with SessionLocal() as db:
        admin = db.execute(select(Admin).where(Admin.email == email)).scalars().first()
        if admin is None:
            db.add(Admin(email=email, full_name=args.name, role=AdminRole(args.role), password_hash=hash_password(password)))  # noqa: E501
            print(f"Created {args.role} {email}")
        else:
            admin.password_hash, admin.token_version = hash_password(password), admin.token_version + 1
            print(f"Updated password for {email} (all their sessions were signed out)")
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
