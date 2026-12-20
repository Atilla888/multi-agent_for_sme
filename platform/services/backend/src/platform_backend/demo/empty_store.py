"""Create an empty store for a real owner: no products, stock or orders, the owner fills it in from the
Documents page. Replaces every business in the target database (local development only).

    python -m platform_backend.demo.empty_store --name "My Shop" \
        --owner-issuer http://127.0.0.1:8080/realms/p5i-engineering-demo --owner-subject <keycloak sub>

Needs MIGRATOR_DATABASE_URL. Prints the new business id (put it in frontend APP_BUSINESS_ID).
"""

from __future__ import annotations

import argparse
import os
from uuid import UUID, uuid4

import psycopg

from platform_backend.demo.import_sneaker_store import purge_all_businesses


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an empty store")
    parser.add_argument("--name", default="My Shop")
    parser.add_argument("--timezone", default="Asia/Almaty")
    parser.add_argument("--business-id", default=None)
    parser.add_argument("--owner-issuer", required=True)
    parser.add_argument("--owner-subject", required=True)
    args = parser.parse_args()
    business_id = UUID(args.business_id) if args.business_id else uuid4()
    with psycopg.connect(os.environ["MIGRATOR_DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM app_users WHERE issuer=%s AND subject=%s",
            (args.owner_issuer, args.owner_subject),
        )
        row = cur.fetchone()
        owner_id = row[0] if row else uuid4()
        purge_all_businesses(cur)
        if row is None:
            cur.execute(
                "INSERT INTO app_users (id, issuer, subject, updated_at) VALUES (%s,%s,%s,now())",
                (owner_id, args.owner_issuer, args.owner_subject),
            )
        cur.execute(
            "INSERT INTO businesses (id, name, timezone, configuration_version, updated_at) "
            "VALUES (%s, %s, %s, '1', now())",
            (business_id, args.name, args.timezone),
        )
        cur.execute(
            "INSERT INTO business_memberships (business_id, id, user_id, role, updated_at) "
            "VALUES (%s, %s, %s, 'OWNER', now())",
            (business_id, uuid4(), owner_id),
        )
    print(f"Empty store '{args.name}' created: business_id={business_id}, owner user {owner_id}")


if __name__ == "__main__":
    main()
