"""energy and CO2 of a scan, measured with CodeCarbon (decision 047)

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("energy_kwh", sa.Float(), nullable=True))
    op.add_column("runs", sa.Column("emissions_g", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "emissions_g")
    op.drop_column("runs", "energy_kwh")
