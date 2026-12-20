"""Turn the synthetic sneaker dataset into the files a shop owner would actually have.

    python3 data/store_upload/build_upload_files.py        # -> data/store_upload/sneaker_shop/

Output, in the owner's own words (Russian headers, no codes):
    товары.xlsx / товары.csv   Название, Цвет, Размер, Цена, Остаток   (one row per size and colour)
    продажи.csv                Дата, Номер заказа, Товар, Цвет, Размер, Количество, Цена, Покупатель, Телефон
                               three years of sales, moved so the last one is yesterday (charts look current)
    правила.txt                the shop rules, to paste into «Правила магазина»
Needs data/sneaker_dataset/*.csv (run generate_sneaker_dataset.py first). Standard library only.
"""

import csv
import hashlib
import io
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from shop_rules import as_text

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "sneaker_dataset"
OUT = ROOT / "sneaker_shop"
ALMATY = ZoneInfo("Asia/Almaty")
COLORS = {
    "White": "белый", "Black": "чёрный", "Grey": "серый", "Gray": "серый", "Blue": "синий",
    "Red": "красный", "Green": "зелёный", "Beige": "бежевый", "Brown": "коричневый",
    "Pink": "розовый", "Navy": "тёмно-синий", "Cream": "кремовый", "Orange": "оранжевый",
}


def rows(name: str):
    with (SOURCE / f"{name}.csv").open(encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def color_ru(value: str) -> str:
    words = value.replace("/", " / ").split()
    return " ".join(COLORS.get(word, word) for word in words).replace(" / ", "/")


def write_csv(path: Path, header: list[str], data) -> int:
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as handle:  # BOM: Excel opens it correctly
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in data:
            writer.writerow(row)
            count += 1
    return count


def phone(seed: str) -> str:
    """A stable, realistic-looking Kazakh mobile number for a synthetic customer."""
    n = int(hashlib.sha1(seed.encode()).hexdigest(), 16)
    return f"+7 70{n % 8} {n // 10 % 1000:03d} {n // 10_000 % 100:02d} {n // 1_000_000 % 100:02d}"


def write_xlsx(path: Path, table: list[list[object]]) -> None:
    """Minimal one-sheet .xlsx (inline strings, numbers as numbers)."""
    def cell(value: object) -> str:
        if isinstance(value, (int, float)):
            return f"<c><v>{value}</v></c>"
        return f'<c t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'

    sheet = "".join("<row>" + "".join(cell(v) for v in row) + "</row>" for row in table)
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>",
        )
        book.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" '
            f'Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        book.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
            '<sheet name="Товары" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" '
            f'Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        book.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{main}"><sheetData>{sheet}</sheetData></worksheet>',
        )
    path.write_bytes(buffer.getvalue())


def main() -> None:
    if not (SOURCE / "products.csv").exists():
        raise SystemExit("Run: python3 data/sneaker_dataset/generate_sneaker_dataset.py data/sneaker_dataset")
    OUT.mkdir(exist_ok=True)
    attrs = {r["product_id"]: r for r in rows("product_attributes")}
    products = {r["id"]: r for r in rows("products")}
    stock = {r["product_id"]: int(float(r["available_qty"])) for r in rows("inventory")}

    def describe(pid: str) -> tuple[str, str, str]:
        a = attrs[pid]
        return f"{a['brand']} {a['model']}", color_ru(a["colorway"]), a["size_eu"]

    header = ["Название", "Цвет", "Размер", "Цена", "Остаток"]
    table = []
    for pid, p in products.items():
        name, color, size = describe(pid)
        table.append([name, color, size, int(float(p["unit_price"])), stock.get(pid, 0)])
    table.sort(key=lambda r: (r[0], r[1], float(r[2])))
    write_csv(OUT / "товары.csv", header, table)
    write_xlsx(OUT / "товары.xlsx", [header, *table])
    print(f"товары.xlsx / товары.csv  {len(table)} строк")

    customers = {r["id"]: r for r in rows("customers")}
    identity = {r["customer_id"]: r["external_user_id"] for r in rows("customer_identities")}
    orders = {r["id"]: r for r in rows("orders")}
    numbers = {oid: f"{i:06d}" for i, oid in enumerate(orders, start=1)}

    def local_time(order: dict[str, str]) -> datetime:
        return datetime.fromisoformat(order["created_at"].replace("Z", "+00:00")).astimezone(ALMATY)

    # The dataset ends 30.12.2025. Move every date by whole days so the last sale is yesterday:
    # weekdays shift a little, the shape of the year stays the same.
    last = max(local_time(o) for o in orders.values() if o["status"] == "CONFIRMED").date()
    yesterday = datetime.now(ALMATY).date() - timedelta(days=1)
    shift = timedelta(days=(yesterday - last).days)

    def sales():
        for item in rows("order_items"):
            order = orders[item["order_id"]]
            if order["status"] != "CONFIRMED":
                continue
            name, color, size = describe(item["product_id"])
            local = local_time(order) + shift
            yield [
                local.strftime("%d.%m.%Y %H:%M"),
                numbers[order["id"]],
                name, color, size,
                int(float(item["quantity"])),
                int(float(item["unit_price"])),
                customers[order["customer_id"]]["display_name"],
                phone(identity.get(order["customer_id"], order["customer_id"])),
            ]

    n = write_csv(
        OUT / "продажи.csv",
        ["Дата", "Номер заказа", "Товар", "Цвет", "Размер", "Количество", "Цена", "Покупатель", "Телефон"],
        sales(),
    )
    print(f"продажи.csv               {n} строк, последняя продажа {yesterday:%d.%m.%Y}")
    (OUT / "правила.txt").write_text(as_text(), encoding="utf-8")
    print("правила.txt               ответы на вопросы покупателей")


if __name__ == "__main__":
    main()
