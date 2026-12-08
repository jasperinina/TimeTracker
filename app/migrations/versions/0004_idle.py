"""idle: idle periods

Бездействие (ФТ-8, 9): интервалы без ввода, пока шел таймер, и ответы на них.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-08 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

import app.core.db

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "idle_period",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("started_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("ended_at", app.core.db.UTCDateTime(), nullable=True),
        sa.Column("task_id", sa.Integer(), nullable=True),
        sa.Column(
            "resolution",
            sa.Enum(
                "work",
                "break",
                "partial",
                "other_task",
                "auto_pause",
                name="idleresolution",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=True,
        ),
        sa.Column("split_at", app.core.db.UTCDateTime(), nullable=True),
        sa.Column("target_task_id", sa.Integer(), nullable=True),
        sa.Column("created_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("resolved_at", app.core.db.UTCDateTime(), nullable=True),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at > started_at",
            name=op.f("ck_idle_period_ends_after_start"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idle_period")),
    )
    op.create_index("ix_idle_period_started_at", "idle_period", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_idle_period_started_at", table_name="idle_period")
    op.drop_table("idle_period")
