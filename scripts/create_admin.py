"""Provision the initial HR/administrator account securely."""

import argparse
import getpass

from app.core.security import hash_password
from app.database.mongodb import db


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", required=True)
    parser.add_argument("--emp-code")
    args = parser.parse_args()

    password = getpass.getpass("Administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")
    if len(password) < 12:
        raise SystemExit("Password must be at least 12 characters")

    db.users.update_one(
        {"username": args.username},
        {
            "$set": {
                "username": args.username,
                "password_hash": hash_password(password),
                "role": "ADMIN",
                "emp_code": args.emp_code,
                "departments": [],
                "active": True,
            }
        },
        upsert=True,
    )
    print(f"Administrator '{args.username}' provisioned")


if __name__ == "__main__":
    main()
