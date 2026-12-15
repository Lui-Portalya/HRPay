"""Create (or promote) a platform operator. The only way to get one outside the dev seed.

    python -m app.create_platform_admin --email ops@yourcompany.com --name "Ops Person"

The password is read from the terminal (never from argv or the environment).
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.security import hash_password
from app.models import Base as _Base  # noqa: F401
from app.modules.identity.models import User
from app.modules.identity.schemas import PASSWORD_MIN


def main(argv: list[str] | None = None, password: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a HRPay platform administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    email = args.email.strip().lower()
    if password is None:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            print("Passwords do not match", file=sys.stderr)
            return 1
    if len(password) < PASSWORD_MIN:
        print(f"Password must be at least {PASSWORD_MIN} characters", file=sys.stderr)
        return 1
    sm = make_sessionmaker(make_engine(get_settings().database_url))
    with sm() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(
                User(
                    email=email,
                    full_name=args.name,
                    password_hash=hash_password(password),
                    is_platform_admin=True,
                )
            )
            print(f"Created platform admin {email}")
        else:
            user.is_platform_admin = True
            print(f"Existing account {email} is now a platform admin (password unchanged)")
        db.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
