# Channel payload fixtures

One JSON file per webhook call or API response, as the messenger sends it. Each file
follows the shape in the messenger's public documentation (WhatsApp Cloud API, Telegram
Bot API, Instagram messaging webhooks, Viber REST API); ids, names, phone numbers and
timestamps are synthetic. They were not captured from live traffic: replace a file with
a real capture (scrubbed of personal data) whenever one is available — the tests only
depend on the fields the adapters read.

`sitechat/` is a made-up messenger used to exercise the shared-secret mode of the
generic webhook adapter.
