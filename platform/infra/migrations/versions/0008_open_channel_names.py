"""Accept config-defined messenger names on integrations and customer identities.

The approved schema allowed only TELEGRAM, WHATSAPP, INSTAGRAM and WEB. Config-driven
webhook adapters (channels/generic.py) add their own upper-case names, so the check
becomes a name pattern. Downgrade fails while rows with other names exist, on purpose.
"""

from alembic import op

revision = "0008_open_channel_names"
down_revision = "0007_consultant_agent_role"
branch_labels = None
depends_on = None

TABLES = ("customer_identities", "integrations")
PATTERN = "channel ~ '^[A-Z][A-Z0-9_]{1,31}$'"
BUILTIN = "channel IN ('TELEGRAM','WHATSAPP','INSTAGRAM','WEB')"


def _replace(check: str) -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {table}_channel_check")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_channel_check CHECK ({check})")


def upgrade() -> None:
    _replace(PATTERN)


def downgrade() -> None:
    _replace(BUILTIN)
