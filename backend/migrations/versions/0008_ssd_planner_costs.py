"""planner cost for SSD storage

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-25

At 188k trials the default random_page_cost (4.0, tuned for spinning disks) made the planner
prefer a sequential scan over the GIN full-text index for broad queries (~20% of rows
matching). The scan de-TOASTs every trial's tsvector; the bitmap index scan touches only the
matches. Measured: lexical p95 447 -> 227 ms over benchmarks/queries/latency.txt
(docs/BENCHMARKS.md, section 5). Set per database so the API, scripts and psql all plan alike.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RANDOM_PAGE_COST = 1.1


def _alter(clause: str) -> None:
    op.execute(
        "DO $$ BEGIN EXECUTE format('ALTER DATABASE %I " + clause + "', current_database()); END $$"
    )


def upgrade() -> None:
    _alter(f"SET random_page_cost = {RANDOM_PAGE_COST}")


def downgrade() -> None:
    _alter("RESET random_page_cost")
