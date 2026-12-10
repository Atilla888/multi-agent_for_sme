"""Files for checking the app by hand, as a shop owner would: numbered in the order to upload them.

    python3 data/store_upload/build_check_files.py      # after build_upload_files.py
    -> data/store_upload/sneaker_shop/проверка/

1_товары.xlsx               the catalogue with stock: what the shop sells
2_ответы_покупателям.txt    answers for the seven customer questions, pasted card by card
3_продажи.csv               three years of sales up to yesterday, for the reports
                            (one row names a product the shop doesn't sell, so the app must report it)
4_пересчёт_склада.xlsx      later, after a stock count: a few rows exported the way a real shop does it
                            (a title row, other column names, two broken rows, a price change, sold-out sizes)
"""

from __future__ import annotations

import csv
import shutil
from datetime import datetime, timedelta

from build_upload_files import ALMATY, OUT, phone, write_csv, write_xlsx

CHECK = OUT / "проверка"
OLD = ("3_история_продаж.csv", "4_остатки_декабрь.xlsx", "5_продажи_ноябрь_декабрь.csv")


def catalogue() -> list[dict[str, str]]:
    with (OUT / "товары.csv").open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def stock_count(rows: list[dict[str, str]], today: datetime) -> list[list[object]]:
    """Air Force 1 and Samba sizes with new counts, one price change, two rows the importer must report."""
    picked = [r for r in rows if r["Название"] in ("Nike Air Force 1 '07", "Adidas Samba OG") and r["Цвет"] == "белый"]
    table: list[list[object]] = [[f"Пересчёт склада {today:%d.%m.%Y} — шоурум Алматы"], [],
                                 ["Наименование товара", "Цвет", "Размер", "Цена розничная, тг", "Кол-во"]]
    for i, r in enumerate(picked):
        price = int(r["Цена"]) + (2000 if r["Название"].startswith("Adidas") else 0)  # Samba got 2 000 ₸ dearer
        stock = 0 if r["Размер"] in ("42", "43") else (i * 7) % 13 + 1                 # 42 and 43 sold out
        table.append([r["Название"], r["Цвет"], int(r["Размер"]), price, stock])
    table.append(["Nike Air Force 1 '07", "чёрный", 44, "", 3])            # no price -> reported, skipped
    table.append(["Adidas Samba OG", "чёрный", 41, 61990, "много"])     # not a number -> reported, skipped
    return table


def sales_with_one_unknown(today: datetime) -> list[list[str]]:
    with (OUT / "продажи.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        body = list(reader)
    number = max(int(row[1]) for row in body) + 1
    body.append([(today - timedelta(days=1)).strftime("%d.%m.%Y 18:30"), f"{number:06d}", "Puma Speedcat",
                 "красный", "40", "1", "54990", "Ерлан Н.", phone("Ерлан Н.")])  # not in the catalogue
    return [header, *body]


def main() -> None:
    CHECK.mkdir(exist_ok=True)
    for name in OLD:
        (CHECK / name).unlink(missing_ok=True)
    today = datetime.now(ALMATY).replace(hour=0, minute=0, second=0, microsecond=0)
    shutil.copy(OUT / "товары.xlsx", CHECK / "1_товары.xlsx")
    shutil.copy(OUT / "правила.txt", CHECK / "2_ответы_покупателям.txt")
    header, *body = sales_with_one_unknown(today)
    n = write_csv(CHECK / "3_продажи.csv", header, body)
    write_xlsx(CHECK / "4_пересчёт_склада.xlsx", stock_count(catalogue(), today))
    print(f"{CHECK}: 4 файла, продаж {n} строк")


if __name__ == "__main__":
    main()
