"""e-mail unique ignoring case, enforced by the database

Revision ID: 0002
Revises: 0001

The API stores e-mails in lower case, but another writer (a script, a psql session) could
insert `A@x.org` next to `a@x.org`. A unique index on lower(email) refuses that too. It keeps
the name of the old constraint, so the API maps the same error to `409 email_taken`.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ("students", "teachers")


def upgrade() -> None:
    for table in TABLES:
        op.drop_constraint(f"uq_{table}_email", table, type_="unique")
        op.execute(f"CREATE UNIQUE INDEX uq_{table}_email ON {table} (lower(email))")


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP INDEX uq_{table}_email")
        op.create_unique_constraint(f"uq_{table}_email", table, ["email"])
