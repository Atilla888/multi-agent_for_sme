"""Narrow lookup of Telegram bots the backend polls, across businesses.

Owners connect their own bots from the app; without a public address the backend reads their
messages with getUpdates. At start it must find every such bot, which row-level security on
integrations otherwise hides. The function returns only what polling needs, and the bot
token inside secret_reference stays encrypted (application key, not in the database).
"""

import os
import re

from alembic import op

revision = "0007_channel_polling_lookup"
down_revision = "0006_business_profile_update"
branch_labels = None
depends_on = None


def _runtime_role() -> str:
    role = os.environ.get("POSTGRES_RUNTIME_USER", "platform_runtime")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError("POSTGRES_RUNTIME_USER is not a safe PostgreSQL identifier")
    return role


def upgrade() -> None:
    op.execute(
        "CREATE FUNCTION public.polled_telegram_integrations() "
        "RETURNS TABLE(business_id uuid, integration_id uuid, secret_reference text) "
        "LANGUAGE sql STABLE SECURITY DEFINER "
        "SET search_path = pg_catalog, public AS $$ "
        "SELECT business_id, id, secret_reference FROM public.integrations "
        "WHERE channel = 'TELEGRAM' AND enabled AND secret_reference LIKE 'enc:%' $$"
    )
    op.execute("REVOKE ALL ON FUNCTION public.polled_telegram_integrations() FROM PUBLIC")
    op.execute(
        f'GRANT EXECUTE ON FUNCTION public.polled_telegram_integrations() TO "{_runtime_role()}"'
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION public.polled_telegram_integrations()")
