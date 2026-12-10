# Store data onboarding API (owner-only)

All calls: `Authorization: Bearer …`, `X-Business-ID`. Upload bodies are the raw file bytes; the original file
name goes in the `X-Filename` header (URL-encoded). Accepted tables: `.xlsx`, `.csv` (UTF-8 or Windows-1251,
comma/semicolon/tab). Old `.xls` → error code `XLS_NOT_SUPPORTED`. Max 25 MB.

Errors and warnings are **codes + params**, never sentences; the frontend words them in RU/KK/EN.

## Tables: `kind` = `catalog` (products + stock) or `sales` (sales history, feeds charts)

Fields

| kind | field | required | meaning |
|---|---|---|---|
| catalog | `name` | yes | product name |
| catalog | `price` | yes | price |
| catalog | `color` | no | colour/variant |
| catalog | `size` | no | size |
| catalog | `stock` | no | quantity on hand (blank → not changed / 0 for new) |
| catalog | `code` | no | owner's own article/code; if absent the system makes one from name+colour+size |
| sales | `date` | yes | sale date (date or date+time, Excel dates OK) |
| sales | `name` | yes* | product name (*or `code`) |
| sales | `code` | no | article; matched first if present |
| sales | `color`, `size` | no | help match the product |
| sales | `quantity` | no | default 1 |
| sales | `price` | no | price paid per item; default = catalogue price |
| sales | `order_number` | no | rows with the same number are one order; absent → each row is its own sale |
| sales | `customer` | no | customer name |
| sales | `contact` | no | phone / @handle |

### `POST /imports/{kind}/preview`
Response 200:
```json
{
  "kind": "catalog",
  "file_name": "товары.xlsx",
  "rows_total": 215,
  "fields": [{"key": "name", "required": true}, …],
  "columns": [{"index": 0, "header": "Наименование", "field": "name", "samples": ["Nike Air Force 1", "…"]}, …],
  "missing_required": [],
  "preview": [{"line": 2, "values": {"name": "Nike Air Force 1", "color": "белые", "size": "42", "price": "67400", "stock": "5"}, "problem": null}],
  "problems_total": 3
}
```
`columns[].field` is the auto-detected field or `null` (ignored). `preview` = first 5 data rows interpreted with the
detected mapping (`values` already normalised: price/stock as plain numbers). `problem` = `{"code","params"}` or null.
Errors 422: `{"code": "EMPTY_FILE" | "XLS_NOT_SUPPORTED" | "UNREADABLE_FILE" | "TOO_LARGE" | "NO_HEADER"}`.

### `POST /imports/{kind}?mapping=<urlencoded JSON {"name":0,"price":3,…}>`
Imports with the confirmed mapping (omit `mapping` to use auto-detection). Partial: good rows are saved.
Response 200:
```json
{"kind":"catalog","rows":215,"imported":212,"created":200,"updated":12,
 "skipped":[{"line":14,"code":"MISSING_PRICE","params":{}}], "skipped_total":3}
```
`skipped` lists at most 50. 422 if a required field has no column: `{"code":"MISSING_COLUMNS","fields":["price"]}`.

Row problem codes: `MISSING_NAME`, `MISSING_PRICE`, `MISSING_DATE`, `BAD_NUMBER {value}`, `BAD_DATE {value}`,
`UNKNOWN_PRODUCT {value}`, `DUPLICATE_ROW {line}` (same product twice in one catalog file; later row wins → reported).

### `GET /imports` → `{"items":[{"kind":"catalog","file_name":"…","rows":215,"imported":212,"at":"…"}]}`

## Overview: `GET /assistant/knowledge`
```json
{"products": 1089, "in_stock": 898, "stock_updated_at": "…|null", "sales": 56389,
 "rules": 5, "last_sale_at": "…|null"}
```

## Shop rules (RAG)

A rule = one question + its answer, stored as one RAG document (title = question).

- `GET /rules` → `{"items":[{"id","question","answer","updated_at"}]}` (published, not removed; answer text included)
- `POST /rules` body JSON `{"question","answer"}` → item
- `PUT /rules/{id}` body JSON `{"question","answer"}` → item (re-indexed; old text no longer used)
- `DELETE /rules/{id}` → 204
- `POST /rules/extract` body = raw file (`.txt`, `.md`, `.docx`; `X-Filename`) → `{"text": "…"}` extracted plain
  text, NOT saved. The UI lets the owner paste/edit it as a rule's answer (or "Другое" rule).
Errors 422: `EMPTY_ANSWER`, `TOO_LONG` (answer > 20 000 chars), `UNSUPPORTED_FILE`, `LOOKS_LIKE_TABLE`.
