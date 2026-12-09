"""Add 1C/ERP integration tables: external id links, sync runs and connection settings.

The approved tables are not altered. External ids (1C GUIDs, "product#characteristic"
offer ids) live in ``external_refs``, which also keeps the content hash and the platform
row version seen at the last sync, so re-runs skip unchanged records and detect local edits.
Every new table gets the same forced row-level tenant policy as the approved schema.
Passwords are never stored: ``erp_connections.secret_reference`` names an environment
secret (``env:ONEC_*``).
"""

import os
import re

from alembic import op

revision = "0008_erp_integration"
down_revision = "0007_consultant_agent_role"
branch_labels = None
depends_on = None

TABLES = ("external_refs", "integration_sync_runs", "erp_connections")


def _runtime_role() -> str:
    role = os.environ.get("POSTGRES_RUNTIME_USER", "platform_runtime")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise RuntimeError("POSTGRES_RUNTIME_USER is not a safe PostgreSQL identifier")
    return role


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE external_refs (
          business_id uuid NOT NULL,
          id uuid NOT NULL,
          source text NOT NULL,
          entity_type text NOT NULL,
          external_id text NOT NULL,
          entity_id uuid NOT NULL,
          origin text NOT NULL DEFAULT 'EXTERNAL',
          content_hash char(64),
          entity_version bigint,
          external_version text,
          metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
          last_synced_at timestamptz NOT NULL DEFAULT now(),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
          PRIMARY KEY (business_id, id),
          UNIQUE (business_id, source, entity_type, external_id),
          UNIQUE (business_id, source, entity_type, entity_id),
          CHECK (source IN ('ONEC')),
          CHECK (entity_type IN ('PRODUCT','INVENTORY','CUSTOMER','ORDER')),
          CHECK (origin IN ('EXTERNAL','PLATFORM')),
          CHECK (length(external_id) BETWEEN 1 AND 200),
          CHECK (content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'),
          FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        """
        CREATE TABLE integration_sync_runs (
          business_id uuid NOT NULL,
          id uuid NOT NULL,
          source text NOT NULL,
          transport text NOT NULL,
          status text NOT NULL,
          requested_by text NOT NULL,
          counts jsonb NOT NULL DEFAULT '{}'::jsonb,
          warnings jsonb NOT NULL DEFAULT '[]'::jsonb,
          error_code text,
          error_message text,
          started_at timestamptz NOT NULL DEFAULT now(),
          finished_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
          PRIMARY KEY (business_id, id),
          CHECK (source IN ('ONEC')),
          CHECK (transport IN ('COMMERCEML','ODATA','COMMERCEML_EXPORT')),
          CHECK (status IN ('RUNNING','SUCCEEDED','PARTIAL','FAILED')),
          FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_integration_sync_runs_0 "
        "ON integration_sync_runs (business_id, started_at DESC, id)"
    )
    # At most one running import per business and source.
    op.execute(
        "CREATE UNIQUE INDEX ux_integration_sync_running "
        "ON integration_sync_runs (business_id, source) WHERE status = 'RUNNING'"
    )
    op.execute(
        """
        CREATE TABLE erp_connections (
          business_id uuid NOT NULL,
          id uuid NOT NULL,
          source text NOT NULL,
          transport text NOT NULL,
          base_url text,
          username text,
          secret_reference text,
          settings jsonb NOT NULL DEFAULT '{}'::jsonb,
          enabled boolean NOT NULL DEFAULT true,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
          PRIMARY KEY (business_id, id),
          UNIQUE (business_id, source),
          CHECK (source IN ('ONEC')),
          CHECK (transport IN ('COMMERCEML','ODATA')),
          CHECK (secret_reference IS NULL OR secret_reference ~ '^env:ONEC_[A-Z0-9_]{1,64}$'),
          FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE RESTRICT
        )
        """
    )
    role = _runtime_role()
    predicate = "business_id = nullif(current_setting('app.current_business_id', true), '')::uuid"
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY tenant_isolation ON "{table}" USING ({predicate}) '
            f"WITH CHECK ({predicate})"
        )
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO "{role}"')


def downgrade() -> None:
    role = _runtime_role()
    for table in reversed(TABLES):
        op.execute(f'REVOKE ALL ON TABLE "{table}" FROM "{role}"')
        op.execute(f'DROP TABLE "{table}"')
