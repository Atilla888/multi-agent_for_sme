"""Let staff close an order that will not be fulfilled: the CANCELLED order status.

Until now an order that needed a person could only stay in NEEDS_ATTENTION. Downgrade puts
cancelled orders back there, because the earlier schema has no other word for them.
"""

from alembic import op

revision = "0011_order_cancelled_status"
down_revision = "0010_channel_polling_lookup"
branch_labels = None
depends_on = None

BEFORE = "status IN ('CREATED','CONFIRMED','NEEDS_ATTENTION')"
AFTER = "status IN ('CREATED','CONFIRMED','NEEDS_ATTENTION','CANCELLED')"


def _replace(check: str) -> None:
    op.execute("ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_status_check")
    op.execute(f"ALTER TABLE orders ADD CONSTRAINT orders_status_check CHECK ({check})")


def upgrade() -> None:
    _replace(AFTER)


def downgrade() -> None:
    # Row-level security is forced on orders, so the owner lifts it for this one update.
    op.execute("ALTER TABLE orders NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "UPDATE orders SET status='NEEDS_ATTENTION',version=version+1,updated_at=now() "
        "WHERE status='CANCELLED'"
    )
    op.execute("ALTER TABLE orders FORCE ROW LEVEL SECURITY")
    _replace(BEFORE)
