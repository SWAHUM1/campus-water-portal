"""widen model version columns

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-03 00:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d5e6f7a8b9c0"
down_revision: str | None = "c4d5e6f7a8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "health_logs",
        "model_version",
        existing_type=sa.String(length=60),
        type_=sa.String(length=120),
        existing_nullable=True,
    )
    op.alter_column(
        "risk_scores",
        "model_version",
        existing_type=sa.String(length=60),
        type_=sa.String(length=120),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "risk_scores",
        "model_version",
        existing_type=sa.String(length=120),
        type_=sa.String(length=60),
        existing_nullable=False,
    )
    op.alter_column(
        "health_logs",
        "model_version",
        existing_type=sa.String(length=120),
        type_=sa.String(length=60),
        existing_nullable=True,
    )
