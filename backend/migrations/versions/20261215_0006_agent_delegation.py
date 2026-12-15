"""Phase 4 part 2: delegated (child) agent runs and runs that wait for the user's input

Revision ID: 0006_agent_delegation
Revises: 0005_agents
Create Date: 2026-12-15 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_agent_delegation"
down_revision: str | None = "0005_agents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD = ("running", "awaiting_approval", "completed", "failed", "cancelled")
_NEW = ("running", "awaiting_approval", "awaiting_input", "completed", "failed", "cancelled")


def _status_check(values: tuple[str, ...]) -> None:
    op.drop_constraint(op.f("ck_agent_runs_agent_run_status"), "agent_runs", type_="check")
    listed = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint("agent_run_status", "agent_runs", f"status IN ({listed})")


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("parent_run_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_agent_runs_parent_run_id_agent_runs"),
        "agent_runs",
        "agent_runs",
        ["parent_run_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_agent_runs_parent_run_id"), "agent_runs", ["parent_run_id"])
    _status_check(_NEW)


def downgrade() -> None:
    op.execute("UPDATE agent_runs SET status = 'completed' WHERE status = 'awaiting_input'")
    _status_check(_OLD)
    op.drop_index(op.f("ix_agent_runs_parent_run_id"), table_name="agent_runs")
    op.drop_constraint(
        op.f("fk_agent_runs_parent_run_id_agent_runs"), "agent_runs", type_="foreignkey"
    )
    op.drop_column("agent_runs", "parent_run_id")
