# Adding a messenger

Customers can reach the business from any messenger that sends webhooks. Every
messenger is a **channel adapter**. All adapters feed the same channel inbox, which
handles persistence, the agent run, customer wording and the staff inbox, so adding a
messenger never touches the agents.

```
messenger ──POST /webhooks/<slug>──▶ adapter.authenticate → adapter.parse ──▶ ChannelInbox
          ◀──────────────── adapter.build_sender().send_text ◀───────────────────┘
```

Code: `platform/services/backend/src/platform_backend/channels/`.

| File | Role |
| --- | --- |
| `base.py` | The contract: `ChannelAdapter`, `InboundMessage`, `DeliveryStatus`, `WebhookEvents`, `ChannelSender` |
| `meta.py` | Shared by Meta's messengers: `X-Hub-Signature-256` check and `hub.challenge` handshake |
| `whatsapp.py`, `telegram.py`, `instagram.py` | Built-in adapters |
| `generic.py` | Config-driven adapter: a new messenger described in JSON, no code |
| `wiring.py` | Builds an endpoint (adapter + inbox) per slug; staff replies find senders here |
| `routes.py` | One router for all messengers: `GET` and `POST /webhooks/{slug}` |

There are three ways to connect a messenger, from least to most work.

## 1. Config only: the generic webhook adapter

Use this when the messenger:

- posts JSON webhooks;
- signs them with an HMAC of the body, or sends a fixed secret in a header;
- has an HTTP API that sends a text message.

Viber, most website chat widgets and many regional messengers fit.
[`platform/infra/channels/channel_webhooks.example.json`](../platform/infra/channels/channel_webhooks.example.json)
is a complete Viber example, and the tests run against it.

**Step 1. Describe the messenger.** Write one JSON object per messenger and put the
list in `CHANNEL_WEBHOOKS` (inline JSON) or in a file named by `CHANNEL_WEBHOOKS_FILE`.

| Key | Meaning |
| --- | --- |
| `slug` | URL segment: the webhook is `https://<host>/webhooks/<slug>`. Lower case; `whatsapp`, `telegram` and `instagram` are taken |
| `channel` | Name stored on the customer and shown in the staff inbox, e.g. `VIBER`. Upper case; the built-in names are reserved |
| `business_id` | The business whose inbox this messenger feeds |
| `account_id` | Your account id on the messenger: the integration row is looked up by (`channel`, `account_id`) |
| `auth` | `{"type": "hmac-sha256" \| "hmac-sha1", "header", "secret_env", "prefix"?, "encoding": "hex" \| "base64"}`, or `{"type": "shared-secret", "header", "secret_env"}`. No unauthenticated mode exists |
| `handshake` | Optional. `{"type": "meta-hub", "verify_token_env"}` for Meta-style GET verification. Without it, `GET` returns 405 |
| `inbound.events` | Dotted path to the list of events in the payload. Leave it empty when the payload is one event |
| `inbound.match` | `{path: value}`: only events with these values are messages, e.g. `{"event": "message"}` |
| `inbound.skip_when` | Paths whose truthy value drops the event: echoes of your own replies, bots, operators |
| `inbound.fields` | Paths of `message_id`, `user_id` (required), and `text`, `display_name`, `type` (optional) |
| `inbound.text_types` | `type` values that carry text (default `["text"]`). Others get the "please type your question" reply |
| `statuses` | Optional delivery receipts: `events`, `match`, `fields.message_id`, `fields.status`, plus a `map` from the messenger's status to `PENDING_DELIVERY` / `DELIVERED` / `FAILED` |
| `outbound.url`, `method`, `headers` | The send call. `${env:NAME}` is replaced from the environment |
| `outbound.body` | JSON template. In string values, `{to}`, `{text}` and `{reply_to}` are filled in |
| `outbound.success` | Optional `{path: value}` the response must contain, for APIs that report errors with HTTP 200 (Viber: `{"status": 0}`) |
| `outbound.message_id_path` | Where the provider message id is in the response. Omit it if the API returns none |
| `outbound.confirms_delivery` | `true` if acceptance means delivered, because the messenger sends no receipts |

Paths are dotted, and digits index into lists: `entry.0.messaging`.

Placeholders are filled in a single pass. Customer text that contains `{to}` therefore
reaches the customer as typed and is never substituted.

**Step 2. Provide the secrets.** Set every variable named in `secret_env`,
`verify_token_env` and `${env:…}`. With Docker, add each one to the backend's
`environment:` in `platform/infra/compose/compose.override.yaml`.

Secrets never go into the config itself: the config has no field for a literal secret,
and unknown keys are rejected. If a variable is missing, the webhook answers 503 and the
log names the variable, never its value.

**Step 3. Register the integration** so the inbox accepts the messenger's events (same
pattern as `platform/infra/telegram/setup_telegram.py`):

```sql
INSERT INTO integrations (business_id, id, channel, provider_account_id,
                          secret_reference, mode, enabled, updated_at)
VALUES ('<business uuid>', gen_random_uuid(), 'VIBER', 'viber-shop-bot',
        'env:VIBER_AUTH_TOKEN', 'LIVE', true, now());
```

Run migrations first (`alembic upgrade head`). Migration `0008_open_channel_names` lets
`integrations` and `customer_identities` accept any upper-case channel name; before it,
only the four built-in names were allowed.

**Step 4. Point the messenger at `https://<host>/webhooks/<slug>`.** For Viber, call
`set_webhook` with that URL. Its first call, an `event: "webhook"` check, is answered 200
and ignored.

**Step 5. Add tests.** Add fixtures (a recorded or documented payload, ids scrubbed)
under `platform/tests/unit/fixtures/channels/<slug>/`. Add a case to `CONTRACT` in
`platform/tests/unit/test_channel_adapters.py`.

## 2. Instagram Direct (built in)

The adapter uses Meta's messaging webhooks (`object: "instagram"`) and the Send API.

1. In the Meta app: add the Instagram product and link the Instagram professional
   account. On the Page route, also link it to a Facebook Page.
2. Subscribe the app to the `messages` and `messaging_seen` webhook fields. The callback
   URL is `https://<host>/webhooks/instagram`, and the verify token is your
   `INSTAGRAM_VERIFY_TOKEN`.
3. Set the environment:

   | Variable | Value |
   | --- | --- |
   | `INSTAGRAM_VERIFY_TOKEN` | Any long random string, also pasted into Meta |
   | `INSTAGRAM_APP_SECRET` | Meta app secret; signs webhooks (`X-Hub-Signature-256`) |
   | `INSTAGRAM_ACCESS_TOKEN` | Page access token with `instagram_manage_messages` (or an Instagram-login token, see below) |
   | `INSTAGRAM_ACCOUNT_ID` | The Instagram professional account id, which appears as `entry[].id` in webhooks |
   | `INSTAGRAM_BUSINESS_ID` | Tenant UUID; falls back to `WHATSAPP_BUSINESS_ID` |
   | `INSTAGRAM_SENDER_NODE` | `me` (default) or the Page id. For Instagram Login, use the account id and set `INSTAGRAM_GRAPH_BASE_URL=https://graph.instagram.com` |

4. Register the integration row with `channel = 'INSTAGRAM'` and
   `provider_account_id = INSTAGRAM_ACCOUNT_ID`.
5. **Development mode.** Until the app passes App Review, only Instagram accounts with a
   role on the app can message it. Add test users under *App roles → Roles → Instagram
   Testers*; each tester accepts the invite in their Instagram settings. Messages from
   anyone else never reach the webhook.

Behaviour:

- Echoes of the business's own replies, `is_self` test messages, deletions and
  reactions are ignored.
- Images and other media get the standard "please type your question" reply.
- A `read` event marks the reply as delivered.
- Replies are cut to Instagram's 1000-byte limit.
- Instagram cannot edit a sent message, so a staff edit is sent as a new
  "✏️ Исправлено" message.
- Meta only allows replies within 24 hours of the customer's last message. Later sends
  fail and are marked `FAILED` in the inbox.

## 3. A code adapter

Write a code adapter when the messenger needs something JSON paths cannot express: a
custom handshake, several accounts per payload, or message editing. Subclass
`ChannelAdapter` (see `telegram.py`, the shortest), then:

- set `channel` and `slug`, and `supports_handshake` / `auth_failure_code` if they apply;
- implement `business_id`, `authenticate(headers, body)`, `parse(payload)` →
  `WebhookEvents`, and `build_sender()`;
- add the slug to `BUILTIN` in `wiring.py` with an environment builder, and the channel
  name to `RESERVED_CHANNELS` in `generic.py`.

The sender implements `send_text(to, text, *, reply_to_message_id=None)` and returns the
provider message id. It can also have:

- `confirms_delivery = True` when the messenger sends no receipts;
- `edit_text(provider_message_id, text)` when the messenger lets the sender edit its
  own messages (Telegram).

## Security rules every adapter keeps

- **Authenticate the raw body before parsing it.** Compare secrets with
  `hmac.compare_digest`. A webhook that fails the check gets 403 and is never parsed.
- **No secrets in logs or URLs.** Send tokens in headers where the API allows it.
  `httpx` request logging is held at WARNING, so URLs that do carry a token (Telegram)
  are never logged. Log transport errors by exception type only, and API rejections by
  status and error code, never the response text.
- **Treat inbound text as untrusted data.** Adapters never interpret it. Text is cut to
  2000 characters and display names to 120.
- **Acknowledge fast.** The router answers 200 and runs the agent in a background task.
  Messengers retry anything but 2xx, and the inbox drops duplicates by provider message
  id.
