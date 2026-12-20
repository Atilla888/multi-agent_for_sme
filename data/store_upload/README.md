# How a shop brings its own data in

A new shop starts **empty**: no products, stock, sales or rules. The owner fills it on one screen,
**«Что знает ассистент»** (`/documents`). Nothing is seeded.

The design follows what established merchant tools do (Square, МойСклад, Poster, InSales, Kaspi for tables;
Tidio, Chatfuel, Jivo for assistant knowledge): accept the owner's own Excel, recognise columns automatically,
show a preview, save good rows and explain skipped ones; collect shop rules as ready questions with answers.

| What the owner gives | How | Where it goes | How the assistant uses it |
|---|---|---|---|
| **Товары и наличие** | their own Excel/CSV, one row per size and colour | store tables | exact answers via tools: price, «есть ли 42 размер» |
| **Правила магазина** | answers to ready questions (delivery, payment, returns, sizes, address…), or text from a file | RAG (pgvector) | searched by meaning to answer in the shop's own words |
| **История продаж** (optional) | Excel/CSV of past sales | store tables | sales charts only; not needed for answering customers |

Tables never go into RAG: a text search cannot reliably say how many pairs are left. The owner never sees
this split, codes, SKUs or file formats.

## The owner's table

Any column order and names; recognised in Russian, Kazakh and English (e.g. «Наименование», «Товар»,
«Цена розничная, тг», «Кол-во», «Остаток», «Артикул»). Excel (.xlsx) or CSV in UTF-8 or Windows-1251,
comma or semicolon. A title row above the table is fine.

| Название | Цвет | Размер | Цена | Остаток |
|---|---|---|---|---|
| Nike Air Force 1 | белый | 42 | 67400 | 5 |
| Nike Air Force 1 | белый | 43 | 67400 | 2 |

Needed: name and price. Colour, size, stock and the shop's own article number are optional. Without an article
number the system makes a stable internal code from name + colour + size, so uploading the same table again
updates products instead of duplicating them.

Sales history columns: date (also «14.03.2025 18:05» and Excel dates), product (or article), and optionally
colour, size, quantity, price, order number, customer, phone.

## Example shop

```bash
python3 data/sneaker_dataset/generate_sneaker_dataset.py data/sneaker_dataset   # once, ~1 min
python3 data/store_upload/build_upload_files.py
```

gives `data/store_upload/sneaker_shop/`: `товары.xlsx` (1,089 rows), `товары.csv`, `продажи.csv`
(67,263 lines, 55,812 orders, three years moved to end yesterday) and `правила.txt`. Products load in under a second, sales in ~8 s.

## Developers

API contract: [docs/STORE_DATA_API.md](../../docs/STORE_DATA_API.md). Empty shop for local testing
(replaces every business in that database):

```bash
cd platform
docker compose -f infra/compose/compose.yaml -f infra/compose/compose.p5i.yaml --env-file .env \
  --profile test run --rm -T db-tests python -m platform_backend.demo.empty_store \
  --name "My Shop" --owner-issuer <OIDC issuer> --owner-subject <owner's Keycloak sub>
```

## Limits worth stating in the thesis

- An upload is a snapshot: stock does not sync between uploads (a 1C/POS/Kaspi connector would).
- Old binary `.xls` is refused with a hint to save as `.xlsx`; PDF rules are not read yet (paste the text).
- Size and colour are folded into the product name («Nike Air Force 1, белый, размер 42») because the
  current schema has no attribute columns.
- RAG ranking uses a small local embedding model; the best passage is not always first.
