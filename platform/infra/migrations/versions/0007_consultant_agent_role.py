"""Rename the customer agent role from Sales to Consultant in agent run records."""

from alembic import op

revision = "0007_consultant_agent_role"
down_revision = "0006_business_profile_update"
branch_labels = None
depends_on = None


def _rename(old: str, new: str) -> None:
    # The table forces row-level security even for its owner; lift it only for this
    # single-statement data rename, then restore it.
    op.execute("ALTER TABLE agent_runs DROP CONSTRAINT IF EXISTS agent_runs_active_agent_check")
    op.execute("ALTER TABLE agent_runs NO FORCE ROW LEVEL SECURITY")
    op.execute(f"UPDATE agent_runs SET active_agent = '{new}' WHERE active_agent = '{old}'")
    op.execute("ALTER TABLE agent_runs FORCE ROW LEVEL SECURITY")
    op.execute(
        "ALTER TABLE agent_runs ADD CONSTRAINT agent_runs_active_agent_check "
        f"CHECK (active_agent IS NULL OR active_agent IN ('{new}','Support','Analytics'))"
    )


def upgrade() -> None:
    _rename("Sales", "Consultant")


def downgrade() -> None:
    _rename("Consultant", "Sales")
