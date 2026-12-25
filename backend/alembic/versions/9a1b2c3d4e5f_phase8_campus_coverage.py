"""phase 8 campus coverage denominator

Revision ID: 9a1b2c3d4e5f
Revises: 8d6f5e52bf5d
Create Date: 2026-12-01 00:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9a1b2c3d4e5f"
down_revision: str | None = "8d6f5e52bf5d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("campuses", sa.Column("total_known_assets", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "total_known_assets_positive",
        "campuses",
        "total_known_assets IS NULL OR total_known_assets > 0",
    )


def downgrade() -> None:
    op.drop_constraint("total_known_assets_positive", "campuses", type_="check")
    op.drop_column("campuses", "total_known_assets")
