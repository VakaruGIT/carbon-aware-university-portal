"""First admin: python -m app.bootstrap, run by the migration Job (decision 019).

Creates the admin from ADMIN_EMAIL / ADMIN_PASSWORD (Secret `auth-admin`) only if there is
no admin yet. Runs on every upgrade and never changes an existing account, so a password
an admin changed later is not reset.
"""

import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import passwords
from app.db import get_engine
from app.models import Role, User


def bootstrap(session: Session, email: str, password: str) -> bool:
    """True if the first admin was created, False if an admin already exists."""
    if session.scalar(select(User.id).where(User.role == Role.ADMIN).limit(1)) is not None:
        return False
    email = email.lower()
    if session.scalar(select(User.id).where(func.lower(User.email) == email)) is not None:
        raise SystemExit(f"bootstrap: {email} exists but is not an admin; change ADMIN_EMAIL")
    session.add(User(email=email, password_hash=passwords.hash_password(password), role=Role.ADMIN))
    session.commit()
    return True


if __name__ == "__main__":
    admin_email = os.environ["ADMIN_EMAIL"]
    with Session(get_engine()) as db:
        created = bootstrap(db, admin_email, os.environ["ADMIN_PASSWORD"])
    # The password is never printed; `make auth-admin-password` reads it from the Secret.
    print(f"first admin {admin_email}: {'created' if created else 'an admin exists, unchanged'}")
