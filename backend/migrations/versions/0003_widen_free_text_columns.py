"""widen registry free-text columns that had guessed length limits

Found by the first real dev ingestion: a location ZIP longer than 20 characters.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

COLUMNS = [
    ("trial_locations", "zip", 20),
    ("trials", "acronym", 100),
    ("trials", "minimum_age", 30),
    ("trials", "maximum_age", 30),
]


def upgrade() -> None:
    for table, column, _ in COLUMNS:
        op.alter_column(table, column, type_=sa.Text())


def downgrade() -> None:
    for table, column, length in COLUMNS:
        op.alter_column(table, column, type_=sa.String(length))
