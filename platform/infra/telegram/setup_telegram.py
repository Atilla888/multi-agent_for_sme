"""Local-dev Telegram bot bootstrap: checks the token, registers the integration, sets the webhook.

Not for production or shared environments. Stdlib only, runs from the host:

    python infra/telegram/setup_telegram.py https://<public-host>

Reads platform/.env (TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET, WHATSAPP_BUSINESS_ID,
POSTGRES_*). Never prints the token. Safe to re-run: every step is idempotent.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
POSTGRES_CONTAINER = os.environ.get("POSTGRES_CONTAINER", "sme_platform_dev-postgres-1")
NAMESPACE = uuid.UUID("6f1c2d55-1f0e-4d8e-9a57-3c1f5d0b7a21")


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def bot_api(token: str, method: str, body: dict[str, Any] | None = None) -> Any:
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(body or {}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        data = json.loads(exc.read() or b"{}")
    except urllib.error.URLError as exc:
        raise SystemExit(f"Telegram is unreachable ({method}): {exc.reason}") from None
    if not data.get("ok"):
        raise SystemExit(f"Telegram rejected {method}: {data.get('description')}")
    return data["result"]


def psql(env: dict[str, str], sql: str) -> str:
    result = subprocess.run(
        [
            "docker", "exec", "-e", f"PGPASSWORD={env['POSTGRES_MIGRATOR_PASSWORD']}",
            POSTGRES_CONTAINER, "psql", "-v", "ON_ERROR_STOP=1", "-tAX",
            "-U", env.get("POSTGRES_MIGRATOR_USER", "platform_migrator"),
            "-d", env.get("POSTGRES_DB", "sme_platform_dev"), "-c", sql,
        ],
        check=False, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"psql failed: {result.stderr.strip()}")
    return result.stdout.strip()


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        raise SystemExit("usage: setup_telegram.py https://<public-host>")
    public_base = sys.argv[1].rstrip("/")
    env = load_env()
    token = env.get("TELEGRAM_BOT_TOKEN", "")
    secret = env.get("TELEGRAM_WEBHOOK_SECRET", "")
    business_id = str(uuid.UUID(env.get("TELEGRAM_BUSINESS_ID") or env["WHATSAPP_BUSINESS_ID"]))
    if ":" not in token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is empty or malformed in platform/.env")
    if len(secret) < 16:
        raise SystemExit("TELEGRAM_WEBHOOK_SECRET is missing in platform/.env")

    me = bot_api(token, "getMe")
    bot_id = str(me["id"])
    print(f"bot: @{me.get('username')} (id {bot_id})")

    integration_id = uuid.uuid5(NAMESPACE, f"{business_id}:integration:TELEGRAM:{bot_id}")
    psql(
        env,
        f"SELECT set_config('app.current_business_id', '{business_id}', false); "
        "INSERT INTO integrations(business_id,id,channel,provider_account_id,secret_reference,"
        f"mode,enabled,updated_at) VALUES ('{business_id}','{integration_id}','TELEGRAM',"
        f"'{bot_id}','env:TELEGRAM_BOT_TOKEN','LIVE',true,now()) "
        "ON CONFLICT (business_id,id) DO UPDATE SET enabled=true,updated_at=now();",
    )
    print(f"integration: TELEGRAM {bot_id} enabled for business {business_id}")

    webhook_url = f"{public_base}/webhooks/telegram"
    bot_api(
        token,
        "setWebhook",
        {"url": webhook_url, "secret_token": secret, "allowed_updates": ["message"]},
    )
    info = bot_api(token, "getWebhookInfo")
    print(f"webhook: {info.get('url')} (pending updates: {info.get('pending_update_count', 0)})")
    if info.get("last_error_message"):
        print(f"last Telegram delivery error: {info['last_error_message']}")


if __name__ == "__main__":
    main()
