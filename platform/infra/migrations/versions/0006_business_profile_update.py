"""Let the runtime role rename its own business: name, updated_at and version only."""

import os
import re

from alembic import op

revision = "0006_business_profile_update"
down_revision = "0005_embedding_provenance"
branch_labels = None
depends_on = None


def _runtime_role() -> str:
    role = os.environ.get("POSTGRES_RUNTIME_USER", "platform_runtime")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError("POSTGRES_RUNTIME_USER is not a safe PostgreSQL identifier")
    return role


def upgrade() -> None:
    # Column-level grant; row-level security still limits it to the current business.
    op.execute(
        f'GRANT UPDATE (name, updated_at, version) ON TABLE businesses TO "{_runtime_role()}"'
    )


def downgrade() -> None:
    op.execute(
        f'REVOKE UPDATE (name, updated_at, version) ON TABLE businesses FROM "{_runtime_role()}"'
    )
