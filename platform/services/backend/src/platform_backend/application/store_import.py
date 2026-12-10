"""Owner table uploads: the shop's own Excel/CSV, columns recognised automatically, loaded into store tables.

Two kinds (contract: docs/STORE_DATA_API.md):

* ``catalog`` - products with price and stock, one row per size/colour. Product codes are the owner's
  article numbers when given, otherwise made by the system from name + colour + size (stable across uploads).
* ``sales``   - sales history, used for the sales charts only.

Tables never go into RAG: answers about price and stock must be exact. Problems are reported as codes with
params; the frontend words them. Good rows are saved even when some rows are skipped.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any
from xml.etree import ElementTree
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from psycopg import Connection
from psycopg.rows import tuple_row
from psycopg.types.json import Jsonb

MAX_IMPORT_BYTES = 25 * 1024 * 1024
MAX_REPORTED = 50
PREVIEW_ROWS = 5
_NAMESPACE = uuid.UUID("6f1d2c4e-5a7b-4c3d-9e8f-0a1b2c3d4e5f")


class ImportKind(StrEnum):
    CATALOG = "catalog"
    SALES = "sales"


FIELDS: dict[ImportKind, tuple[tuple[str, bool], ...]] = {
    ImportKind.CATALOG: (
        ("name", True),
        ("color", False),
        ("size", False),
        ("price", True),
        ("stock", False),
        ("code", False),
    ),
    ImportKind.SALES: (
        ("date", True),
        ("name", False),
        ("code", False),
        ("color", False),
        ("size", False),
        ("quantity", False),
        ("price", False),
        ("order_number", False),
        ("customer", False),
        ("contact", False),
    ),
}

# Header words owners and their systems (Excel, 1C, МойСклад, Kaspi, Poster) use. RU / KK / EN.
SYNONYMS: dict[ImportKind, dict[str, tuple[str, ...]]] = {
    ImportKind.CATALOG: {
        "name": ("название", "наименование", "наименование товара", "товар", "модель", "номенклатура",
                 "атауы", "тауар", "product", "product name", "name", "title", "item", "model"),
        "color": ("цвет", "расцветка", "түсі", "түс", "color", "colour"),
        "size": ("размер", "размер eu", "өлшемі", "өлшем", "size", "eu"),
        "price": ("цена", "цена продажи", "розничная цена", "цена розничная", "стоимость", "цена тг",
                  "цена, тг", "бағасы", "баға", "price", "sale price", "retail price"),
        "stock": ("остаток", "остатки", "в наличии", "наличие", "количество", "кол-во", "кол во",
                  "склад", "қалдық", "саны", "stock", "qty", "quantity", "on hand", "pp1"),
        "code": ("артикул", "код", "код товара", "sku", "article", "vendor code", "штрихкод", "barcode"),
    },
    ImportKind.SALES: {
        "date": ("дата", "дата продажи", "дата заказа", "дата и время", "күні", "date", "order date"),
        "name": ("товар", "название", "наименование", "модель", "номенклатура", "тауар", "product",
                 "item", "name"),
        "code": ("артикул", "код", "код товара", "sku", "article"),
        "color": ("цвет", "түсі", "color", "colour"),
        "size": ("размер", "өлшем", "size"),
        "quantity": ("количество", "кол-во", "кол во", "шт", "саны", "qty", "quantity"),
        "price": ("цена", "цена продажи", "стоимость", "бағасы", "price", "unit price"),
        "order_number": ("номер заказа", "№ заказа", "заказ", "номер чека", "чек", "order", "order number",
                         "order id"),
        "customer": ("покупатель", "клиент", "имя", "имя клиента", "сатып алушы", "customer", "client"),
        "contact": ("телефон", "контакт", "whatsapp", "instagram", "телефон клиента", "phone", "contact"),
    },
}


@dataclass(frozen=True)
class Problem:
    code: str
    params: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "params": self.params}


class FileRejected(Exception):
    def __init__(self, code: str, **extra: Any) -> None:
        super().__init__(code)
        self.code = code
        self.extra = extra


# -- reading files ---------------------------------------------------------------------------------


def read_table(data: bytes, file_name: str = "") -> list[list[str]]:
    """Rows of cell strings from .xlsx or .csv (UTF-8 / Windows-1251, any common delimiter)."""
    if not data.strip():
        raise FileRejected("EMPTY_FILE")
    if len(data) > MAX_IMPORT_BYTES:
        raise FileRejected("TOO_LARGE")
    if data.startswith(b"\xd0\xcf\x11\xe0") or file_name.lower().endswith(".xls"):
        raise FileRejected("XLS_NOT_SUPPORTED")
    if data.startswith(b"PK\x03\x04"):
        rows = _read_xlsx(data)
    else:
        rows = _read_csv(data)
    rows = [[cell.strip() for cell in row] for row in rows]
    rows = [row for row in rows if any(row)]
    if not rows:
        raise FileRejected("EMPTY_FILE")
    return rows


def _read_csv(data: bytes) -> list[list[str]]:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileRejected("UNREADABLE_FILE")
    if "\x00" in text:
        raise FileRejected("UNREADABLE_FILE")
    sample = "\n".join(text.splitlines()[:20])
    delimiter = max((";", ",", "\t"), key=sample.count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _read_xlsx(data: bytes) -> list[list[str]]:
    """First worksheet of an .xlsx, standard library only. Dates arrive as Excel serial numbers."""
    try:
        book = zipfile.ZipFile(io.BytesIO(data))
        shared: list[str] = []
        if "xl/sharedStrings.xml" in book.namelist():
            root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
            for item in root.findall("m:si", _NS):
                shared.append("".join(node.text or "" for node in item.iter(f"{{{_NS['m']}}}t")))
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        first = workbook.find("m:sheets/m:sheet", _NS)
        rels = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        target = "worksheets/sheet1.xml"
        if first is not None:
            for rel in rels:
                if rel.get("Id") == first.get(_REL):
                    target = rel.get("Target", target)
        path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
        sheet = ElementTree.fromstring(book.read(path))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise FileRejected("UNREADABLE_FILE") from exc
    rows: list[list[str]] = []
    for row in sheet.iter(f"{{{_NS['m']}}}row"):
        cells: dict[int, str] = {}
        for cell in row.findall("m:c", _NS):
            ref = cell.get("r", "")
            letters = "".join(ch for ch in ref if ch.isalpha())
            index = 0
            for ch in letters:
                index = index * 26 + (ord(ch.upper()) - 64)
            index = index - 1 if letters else len(cells)
            kind = cell.get("t")
            value = cell.find("m:v", _NS)
            if kind == "s" and value is not None and value.text:
                text = shared[int(value.text)]
            elif kind == "inlineStr":
                text = "".join(node.text or "" for node in cell.iter(f"{{{_NS['m']}}}t"))
            elif kind == "b":
                text = "true" if value is not None and value.text == "1" else "false"
            else:
                text = value.text if value is not None and value.text else ""
                if re.fullmatch(r"-?\d+\.0+", text):
                    text = text.split(".")[0]
            cells[index] = text
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


# -- recognising columns ---------------------------------------------------------------------------


def _norm(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[\"'«»()\[\]:.*№#]", " ", text)
    return " ".join(text.split())


def find_header(rows: list[list[str]], kind: ImportKind) -> int:
    """Index of the header row: the first of the top 10 rows that names at least two known fields."""
    best, best_hits = 0, 0
    for index, row in enumerate(rows[:10]):
        hits = len(detect_columns(row, kind))
        if hits > best_hits:
            best, best_hits = index, hits
        if hits >= 2:
            return index
    if best_hits == 0:
        raise FileRejected("NO_HEADER")
    return best


def detect_columns(header: list[str], kind: ImportKind) -> dict[str, int]:
    """field -> column index. Exact header matches win over partial ones; each field used once."""
    synonyms = SYNONYMS[kind]
    candidates: list[tuple[int, int, str, int]] = []  # (exactness, length, field, column)
    for column, raw in enumerate(header):
        name = _norm(raw)
        if not name:
            continue
        for key, words in synonyms.items():
            for word in words:
                if name == word:
                    candidates.append((2, len(word), key, column))
                elif re.search(rf"(^|\s){re.escape(word)}(\s|$)", name):
                    candidates.append((1, len(word), key, column))
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for _, _, key, column in sorted(candidates, reverse=True):
        if key not in mapping and column not in used:
            mapping[key] = column
            used.add(column)
    return mapping


# -- values ----------------------------------------------------------------------------------------


def parse_number(value: str) -> Decimal:
    cleaned = re.sub(r"[\s  ₸]|тг\.?|kzt", "", value.lower())
    if cleaned.count(",") == 1 and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    cleaned = cleaned.replace(",", "")
    try:
        number = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(value) from exc
    if not number.is_finite() or number < 0:
        raise ValueError(value)
    return number


def parse_moment(value: str, zone: ZoneInfo) -> datetime:
    text = value.strip()
    if re.fullmatch(r"\d{5}(\.\d+)?", text):  # Excel serial date
        serial = float(text)
        moment = datetime(1899, 12, 30) + timedelta(days=serial)
        return moment.replace(tzinfo=zone)
    for pattern in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(text, pattern)
            if pattern.endswith("%Y") or pattern.endswith("%y"):
                parsed = datetime.combine(parsed.date(), time(12))
            return parsed.replace(tzinfo=zone)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.combine(date.fromisoformat(text), time(12))
        except ValueError as exc:
            raise ValueError(value) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=zone)


def plain(number: Decimal) -> str:
    """67400, 59.5 - never 6.74E+4."""
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def product_key(name: str, color: str, size: str) -> str:
    """Stable system-made product code from what the owner sees."""
    basis = "|".join(_norm(part) for part in (name, color, size))
    return "A-" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12].upper()  # noqa: S324


def display_name(name: str, color: str, size: str) -> str:
    parts = [name.strip()]
    if color.strip():
        parts.append(color.strip())
    if size.strip():
        parts.append(f"размер {size.strip()}")
    return ", ".join(parts)


def _clean_size(value: str) -> str:
    return value[:-2] if re.fullmatch(r"\d+\.0", value) else value


# -- interpreting rows -----------------------------------------------------------------------------


@dataclass
class Interpreted:
    line: int
    values: dict[str, str]
    problem: Problem | None


def interpret(
    kind: ImportKind, row: list[str], line: int, mapping: dict[str, int], zone: ZoneInfo
) -> Interpreted:
    raw = {key: (row[col] if col < len(row) else "").strip() for key, col in mapping.items()}
    values: dict[str, str] = {}
    problem: Problem | None = None
    if kind is ImportKind.CATALOG:
        values["name"] = raw.get("name", "")
        values["color"] = raw.get("color", "")
        values["size"] = _clean_size(raw.get("size", ""))
        values["code"] = raw.get("code", "")
        if not values["name"]:
            problem = Problem("MISSING_NAME")
        price = raw.get("price", "")
        if problem is None:
            if not price:
                problem = Problem("MISSING_PRICE")
            else:
                try:
                    values["price"] = plain(parse_number(price))
                except ValueError:
                    problem = Problem("BAD_NUMBER", {"value": price})
        stock = raw.get("stock", "")
        if problem is None and stock:
            try:
                values["stock"] = str(int(parse_number(stock)))
            except ValueError:
                problem = Problem("BAD_NUMBER", {"value": stock})
    else:
        for key in ("name", "code", "color", "order_number", "customer", "contact"):
            values[key] = raw.get(key, "")
        values["size"] = _clean_size(raw.get("size", ""))
        when = raw.get("date", "")
        if not when:
            problem = Problem("MISSING_DATE")
        else:
            try:
                values["date"] = parse_moment(when, zone).isoformat()
            except ValueError:
                problem = Problem("BAD_DATE", {"value": when})
        if problem is None and not (values["name"] or values["code"]):
            problem = Problem("MISSING_NAME")
        for key, default in (("quantity", "1"), ("price", "")):
            text = raw.get(key, "")
            if problem is None and text:
                try:
                    number = parse_number(text)
                    values[key] = str(int(number)) if key == "quantity" else plain(number)
                except ValueError:
                    problem = Problem("BAD_NUMBER", {"value": text})
            elif not text and default:
                values[key] = default
        if problem is None and values.get("quantity") == "0":
            problem = Problem("BAD_NUMBER", {"value": "0"})
    return Interpreted(line, values, problem)


@dataclass
class Parsed:
    header: list[str]
    body: list[list[str]]
    header_line: int


def parse_file(kind: ImportKind, data: bytes, file_name: str) -> Parsed:
    rows = read_table(data, file_name)
    header_index = find_header(rows, kind)
    return Parsed(rows[header_index], rows[header_index + 1 :], header_index + 1)


def missing_required(kind: ImportKind, mapping: dict[str, int]) -> list[str]:
    missing = [key for key, required in FIELDS[kind] if required and key not in mapping]
    if kind is ImportKind.SALES and "name" not in mapping and "code" not in mapping:
        missing.append("name")
    return missing


# -- database --------------------------------------------------------------------------------------


@dataclass
class ImportResult:
    kind: str
    rows: int = 0
    imported: int = 0
    created: int = 0
    updated: int = 0
    skipped: list[dict[str, Any]] = field(default_factory=list)
    skipped_total: int = 0

    def skip(self, line: int, problem: Problem) -> None:
        self.skipped_total += 1
        if len(self.skipped) < MAX_REPORTED:
            self.skipped.append({"line": line, **problem.as_dict()})


class StoreImporter:
    """Runs inside one tenant transaction (RLS scoped to the business)."""

    def __init__(self, connection: Connection[Any], business_id: uuid.UUID) -> None:
        self._db = connection
        self._business = business_id

    def zone(self) -> ZoneInfo:
        found = self._rows("SELECT timezone FROM businesses WHERE id=%s")
        try:
            return ZoneInfo(found[0][0] if found and found[0][0] else "Asia/Almaty")
        except ZoneInfoNotFoundError:
            return ZoneInfo("Asia/Almaty")

    def preview(self, kind: ImportKind, data: bytes, file_name: str) -> dict[str, Any]:
        parsed = parse_file(kind, data, file_name)
        mapping = detect_columns(parsed.header, kind)
        zone = self.zone()
        rows = [
            interpret(kind, row, parsed.header_line + 1 + i, mapping, zone)
            for i, row in enumerate(parsed.body)
        ]
        columns = [
            {
                "index": index,
                "header": header,
                "field": next((key for key, col in mapping.items() if col == index), None),
                "samples": [row[index] if index < len(row) else "" for row in parsed.body[:PREVIEW_ROWS]],
            }
            for index, header in enumerate(parsed.header)
        ]
        return {
            "kind": kind.value,
            "file_name": file_name,
            "rows_total": len(parsed.body),
            "fields": [{"key": key, "required": required} for key, required in FIELDS[kind]],
            "columns": columns,
            "missing_required": missing_required(kind, mapping),
            "preview": [
                {
                    "line": item.line,
                    "values": item.values,
                    "problem": item.problem.as_dict() if item.problem else None,
                }
                for item in rows[:PREVIEW_ROWS]
            ],
            "problems_total": sum(1 for item in rows if item.problem),
        }

    def run(
        self,
        kind: ImportKind,
        data: bytes,
        file_name: str,
        mapping: dict[str, int] | None,
        actor_scope: str,
    ) -> ImportResult:
        parsed = parse_file(kind, data, file_name)
        if mapping is None:
            mapping = detect_columns(parsed.header, kind)
        mapping = {k: v for k, v in mapping.items() if 0 <= v < len(parsed.header)}
        missing = missing_required(kind, mapping)
        if missing:
            raise FileRejected("MISSING_COLUMNS", fields=missing)
        zone = self.zone()
        rows = [
            interpret(kind, row, parsed.header_line + 1 + i, mapping, zone)
            for i, row in enumerate(parsed.body)
        ]
        result = ImportResult(kind.value, rows=len(rows))
        if kind is ImportKind.CATALOG:
            self._catalog(rows, result)
        else:
            self._sales(rows, result)
        self._db.execute(
            "INSERT INTO audit_logs(business_id,id,correlation_id,actor_scope,event_type,"
            "resource_type,resource_id,detail) "
            "VALUES (%s,gen_random_uuid(),gen_random_uuid(),%s,'DATA_IMPORTED','BUSINESS',%s,%s)",
            (
                self._business,
                actor_scope,
                self._business,
                Jsonb(
                    {
                        "kind": kind.value,
                        "file_name": file_name[:200],
                        "rows": result.rows,
                        "imported": result.imported,
                        "created": result.created,
                        "updated": result.updated,
                    }
                ),
            ),
        )
        return result

    # -- catalog ---------------------------------------------------------------------------------
    def _catalog(self, rows: list[Interpreted], result: ImportResult) -> None:
        chosen: dict[str, Interpreted] = {}
        for item in rows:
            if item.problem:
                result.skip(item.line, item.problem)
                continue
            values = item.values
            sku = values["code"] or product_key(values["name"], values["color"], values["size"])
            if sku in chosen:
                result.skip(chosen[sku].line, Problem("DUPLICATE_ROW", {"line": str(item.line)}))
            chosen[sku] = item
        if not chosen:
            return
        existing = {r[0]: r[1] for r in self._rows("SELECT sku,id FROM products WHERE business_id=%s")}
        product_rows = []
        for sku, item in chosen.items():
            v = item.values
            product_rows.append(
                (
                    self._business,
                    existing.get(sku, uuid.uuid4()),
                    sku[:100],
                    display_name(v["name"], v["color"], v["size"])[:300],
                    Decimal(v["price"]),
                )
            )
        cursor = self._db.cursor()
        cursor.executemany(
            "INSERT INTO products(business_id,id,sku,name,unit_price,currency,active,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,'KZT',true,now()) ON CONFLICT (business_id,sku) DO UPDATE SET "
            "name=EXCLUDED.name, unit_price=EXCLUDED.unit_price, active=true, updated_at=now(), "
            "version=products.version+1",
            product_rows,
        )
        ids = {r[0]: r[1] for r in self._rows("SELECT sku,id FROM products WHERE business_id=%s")}
        stock_rows = [
            (self._business, uuid.uuid4(), ids[sku], Decimal(item.values["stock"]))
            for sku, item in chosen.items()
            if item.values.get("stock")
        ]
        new_without_stock = [
            (self._business, uuid.uuid4(), ids[sku], Decimal(0))
            for sku, item in chosen.items()
            if not item.values.get("stock") and sku not in existing
        ]
        cursor.executemany(
            "INSERT INTO inventory(business_id,id,product_id,available_qty,reserved_qty,updated_at) "
            "VALUES (%s,%s,%s,%s,0,now()) ON CONFLICT (business_id,product_id) DO UPDATE SET "
            "available_qty=EXCLUDED.available_qty, updated_at=now(), version=inventory.version+1",
            stock_rows,
        )
        cursor.executemany(
            "INSERT INTO inventory(business_id,id,product_id,available_qty,reserved_qty,updated_at) "
            "VALUES (%s,%s,%s,%s,0,now()) ON CONFLICT (business_id,product_id) DO NOTHING",
            new_without_stock,
        )
        result.imported = len(chosen)
        result.updated = sum(1 for sku in chosen if sku in existing)
        result.created = result.imported - result.updated

    # -- sales -----------------------------------------------------------------------------------
    def _sales(self, rows: list[Interpreted], result: ImportResult) -> None:
        products = {
            r[0]: (r[1], r[2])
            for r in self._rows("SELECT sku,id,unit_price FROM products WHERE business_id=%s")
        }
        by_name = {
            _norm(r[0]): r[1]
            for r in self._rows("SELECT name,sku FROM products WHERE business_id=%s")
        }
        orders: dict[str, dict[str, Any]] = {}
        seen_lines: dict[str, int] = {}
        for item in rows:
            if item.problem:
                result.skip(item.line, item.problem)
                continue
            v = item.values
            sku = None
            if v["code"] and v["code"] in products:
                sku = v["code"]
            elif v["name"]:
                key = product_key(v["name"], v["color"], v["size"])
                sku = key if key in products else by_name.get(
                    _norm(display_name(v["name"], v["color"], v["size"]))
                ) or by_name.get(_norm(v["name"]))
            if sku is None:
                result.skip(item.line, Problem("UNKNOWN_PRODUCT", {"value": v["name"] or v["code"]}))
                continue
            product_id, catalog_price = products[sku]
            number = v["order_number"]
            if not number:
                basis = "|".join((v["date"], sku, v["quantity"], v.get("price", ""), v["contact"]))
                seen_lines[basis] = seen_lines.get(basis, 0) + 1
                number = f"auto:{basis}:{seen_lines[basis]}"
            order = orders.setdefault(
                number,
                {
                    "moment": datetime.fromisoformat(v["date"]),
                    "contact": v["contact"],
                    "customer": v["customer"],
                    "reference": v["order_number"] or None,
                    "lines": {},
                },
            )
            price = Decimal(v["price"]) if v.get("price") else Decimal(catalog_price)
            line = order["lines"].setdefault(product_id, [Decimal(0), price])
            line[0] += Decimal(v["quantity"])
            result.imported += 1
        if not orders:
            return
        known = {r[0] for r in self._rows("SELECT id FROM orders WHERE business_id=%s")}
        customers: dict[uuid.UUID, tuple[str, str]] = {}
        order_rows, item_rows = [], []
        for number, order in orders.items():
            contact = order["contact"] or "walk-in"
            customer_id = self._uuid("customer", contact)
            customers.setdefault(customer_id, (order["customer"] or contact, contact))
            order_id = self._uuid("order", number)
            order_rows.append(
                (self._business, order_id, customer_id, order["reference"], order["moment"])
            )
            for product_id, (quantity, price) in order["lines"].items():
                item_rows.append((self._business, uuid.uuid4(), order_id, product_id, quantity, price))
        cursor = self._db.cursor()
        cursor.executemany(
            "INSERT INTO customers(business_id,id,display_name,contact_reference,updated_at) "
            "VALUES (%s,%s,%s,%s,now()) ON CONFLICT (business_id,id) DO UPDATE SET "
            "display_name=EXCLUDED.display_name, updated_at=now(), version=customers.version+1",
            [(self._business, cid, name[:200], contact[:200]) for cid, (name, contact) in customers.items()],
        )
        cursor.executemany(
            "INSERT INTO orders(business_id,id,customer_id,status,currency,delivery_reference,"
            "created_at,updated_at) VALUES (%s,%s,%s,'CONFIRMED','KZT',%s,%s,now()) "
            "ON CONFLICT (business_id,id) DO UPDATE SET customer_id=EXCLUDED.customer_id, "
            "delivery_reference=EXCLUDED.delivery_reference, created_at=EXCLUDED.created_at, "
            "updated_at=now(), version=orders.version+1",
            order_rows,
        )
        self._db.execute(
            "DELETE FROM order_items WHERE business_id=%s AND order_id=ANY(%s)",
            (self._business, [row[1] for row in order_rows]),
        )
        cursor.executemany(
            "INSERT INTO order_items(business_id,id,order_id,product_id,quantity,reserved_qty,"
            "unit_price,updated_at) VALUES (%s,%s,%s,%s,%s,0,%s,now())",
            item_rows,
        )
        result.updated = sum(1 for row in order_rows if row[1] in known)
        result.created = len(order_rows) - result.updated

    # -- overview --------------------------------------------------------------------------------
    def overview(self) -> dict[str, Any]:
        row = self._rows(
            "SELECT (SELECT count(*) FROM products WHERE business_id=%(b)s AND active),"
            " (SELECT count(*) FROM inventory i JOIN products p ON p.business_id=i.business_id"
            "   AND p.id=i.product_id WHERE i.business_id=%(b)s AND p.active"
            "   AND i.available_qty - i.reserved_qty > 0),"
            " (SELECT max(updated_at) FROM inventory WHERE business_id=%(b)s),"
            " (SELECT count(*) FROM orders WHERE business_id=%(b)s),"
            " (SELECT max(created_at) FROM orders WHERE business_id=%(b)s)",
            named=True,
        )[0]
        return {
            "products": row[0],
            "in_stock": row[1],
            "stock_updated_at": row[2],
            "sales": row[3],
            "last_sale_at": row[4],
        }

    # -- helpers ---------------------------------------------------------------------------------
    def _rows(self, sql: str, *, named: bool = False) -> list[tuple[Any, ...]]:
        params: Any = {"b": self._business} if named else (self._business,)
        with self._db.cursor(row_factory=tuple_row) as cursor:
            return cursor.execute(sql, params).fetchall()

    def _uuid(self, *parts: str) -> uuid.UUID:
        return uuid.uuid5(_NAMESPACE, "|".join((str(self._business), *parts)))
