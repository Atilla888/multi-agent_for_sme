# Channels the owner connects in the app

The owner opens **Ассистент › Каналы** and connects Telegram, WhatsApp or Instagram by pasting the
keys from the provider. The backend checks every key with the provider before saving, stores the
keys encrypted (`CHANNEL_SECRETS_KEY`) in that shop's `integrations` row, and gives each shop its own
webhook address: `/webhooks/<telegram|whatsapp|instagram>/<business id>`. Nothing goes into `.env`
per shop.

| Channel | What the owner pastes | Needs a public address? |
|---|---|---|
| Telegram | bot token from @BotFather | No. Without `PUBLIC_BASE_URL` the backend reads the bot itself (getUpdates); with it, the webhook is set automatically |
| WhatsApp | Phone number ID, access token, App secret (Meta app › WhatsApp) | Yes: Meta must reach the webhook. The app then shows «Callback URL» and «Verify token» to paste in Meta › WhatsApp › Configuration and subscribe to `messages` |
| Instagram | Instagram user access token, Instagram app secret (Meta app › Instagram › API setup with Instagram login) | Yes, same as WhatsApp (Meta › Instagram › Configure webhooks, field `messages`). The account must be professional (business or creator) |

## Platform settings (operator, once)

In `platform/.env`:

```dotenv
CHANNEL_SECRETS_KEY=<long random string; changing it disconnects every channel>
PUBLIC_BASE_URL=https://<public address that reaches the backend on port 8000>
```

For local development a free Cloudflare quick tunnel is enough:

```bash
brew install cloudflared
cloudflared tunnel --url http://127.0.0.1:8000
```

Put the printed `https://….trycloudflare.com` into `PUBLIC_BASE_URL` and restart the backend. A quick
tunnel gets a new address on every start, so the Callback URL in Meta must then be pasted again; a
named tunnel or a real domain keeps it.

## Meta notes

- A Meta app in development mode only talks to people added to the app (test numbers in WhatsApp
  «To», Instagram testers). Going live needs Meta's app review.
- Replies are allowed within 24 hours after the customer's last message (Meta's messaging window).
- One Meta app has one webhook address per product, so a shop that reuses someone else's Meta app
  takes that app's webhook over.
