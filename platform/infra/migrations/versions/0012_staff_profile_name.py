"""Let staff read and change their own profile name without opening app_users to the runtime role.

app_users is shared by every business and stays revoked. Two narrow functions reach one column of
one row, and only when that person is a member of the current business.
"""

import os
import re

from alembic import op

revision = "0012_staff_profile_name"
down_revision = "0011_order_cancelled_status"
branch_labels = None
depends_on = None

# Same business scope as the row-level security policies; unset means no business and no rows.
MEMBER = (
    "EXISTS (SELECT 1 FROM public.business_memberships m WHERE m.user_id = u.id "
    "AND m.business_id = "
    "nullif(current_setting('app.current_business_id', true), '')::uuid)"
)
FUNCTIONS = ("get_staff_display_name(uuid)", "set_staff_display_name(uuid,text)")


def _runtime_role() -> str:
    role = os.environ.get("POSTGRES_RUNTIME_USER", "platform_runtime")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError("POSTGRES_RUNTIME_USER is not a safe PostgreSQL identifier")
    return role


def upgrade() -> None:
    op.execute(
        "CREATE FUNCTION public.get_staff_display_name(p_user_id uuid) "  # noqa: S608
        "RETURNS text LANGUAGE sql STABLE SECURITY DEFINER "
        "SET search_path = pg_catalog, public AS $$ "
        f"SELECT u.display_name FROM public.app_users u WHERE u.id = p_user_id AND {MEMBER} $$"
    )
    op.execute(
        "CREATE FUNCTION public.set_staff_display_name(p_user_id uuid, p_name text) "  # noqa: S608
        "RETURNS text LANGUAGE sql VOLATILE SECURITY DEFINER "
        "SET search_path = pg_catalog, public AS $$ "
        "UPDATE public.app_users u "
        "SET display_name = p_name, updated_at = now(), version = u.version + 1 "
        f"WHERE u.id = p_user_id AND {MEMBER} RETURNING u.display_name $$"
    )
    for function in FUNCTIONS:
        op.execute(f"REVOKE ALL ON FUNCTION public.{function} FROM PUBLIC")
        op.execute(f'GRANT EXECUTE ON FUNCTION public.{function} TO "{_runtime_role()}"')
    # The sample-store import used to write this placeholder. Nobody chose it, and the name is now
    # shown in the app, so it becomes "not set".
    op.execute(
        "UPDATE app_users SET display_name = NULL, updated_at = now(), version = version + 1 "
        "WHERE display_name = 'Demo sneaker store owner'"
    )


def downgrade() -> None:
    for function in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION public.{function}")
