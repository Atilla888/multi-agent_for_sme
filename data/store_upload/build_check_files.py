"""Files for checking the app by hand, as a shop owner would: numbered in the order to upload them.

    python3 data/store_upload/build_check_files.py      # after build_upload_files.py
    -> data/store_upload/sneaker_shop/проверка/

1_товары.xlsx               the full catalogue with stock (first upload)
2_ответы_покупателям.txt    answers for the seven questions, to paste card by card
3_история_продаж.csv        2023–2025 sales, for the charts
4_остатки_декабрь.xlsx      a stock update the way a real shop exports it: a title row, other column names,
                            two broken rows, a price change and sold-out sizes
5_продажи_ноябрь_декабрь.csv fresh sales up to yesterday (one row names a product the shop doesn't have)
"""

from __future__ import annotations

import csv
import random
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from build_upload_files import ALMATY, OUT, phone, write_csv, write_xlsx

CHECK = OUT / "проверка"
NAMES = ["Айгерим К.", "Данияр С.", "Алия М.", "Тимур Б.", "Мадина Ж.", "Арман Е.", "Камила Т.", "Ерлан Н.",
         "Асель О.", "Руслан Д.", "Жанна А.", "Нурлан Р.", "Диана Х.", "Бекзат У.", "Сабина Л."]


def catalogue() -> list[dict[str, str]]:
    with (OUT / "товары.csv").open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def stock_update(rows: list[dict[str, str]]) -> list[list[object]]:
    """Air Force 1 and Samba sizes with new counts, one price change, two rows the importer must report."""
    picked = [r for r in rows if r["Название"] in ("Nike Air Force 1 '07", "Adidas Samba OG") and r["Цвет"] == "белый"]
    table: list[list[object]] = [["Остатки на 10.12.2026 — шоурум Алматы"], [],
                                 ["Наименование товара", "Цвет", "Размер", "Цена розничная, тг", "Кол-во"]]
    for i, r in enumerate(picked):
        price = int(r["Цена"]) + (2000 if r["Название"].startswith("Adidas") else 0)  # Samba got 2 000 ₸ dearer
        stock = 0 if r["Размер"] in ("42", "43") else (i * 7) % 13 + 1                 # 42 and 43 sold out
        table.append([r["Название"], r["Цвет"], int(r["Размер"]), price, stock])
    table.append(["Nike Air Force 1 '07", "чёрный", 44, "", 3])            # no price -> reported, skipped
    table.append(["Adidas Samba OG", "чёрный", 41, 61990, "много"])     # not a number -> reported, skipped
    return table


def fresh_sales(rows: list[dict[str, str]], today: datetime) -> list[list[object]]:
    rng = random.Random(2026)
    sellable = [r for r in rows if int(r["Остаток"]) > 0]
    out: list[list[object]] = []
    number = 70000
    day = today - timedelta(days=30)
    while day.date() < today.date():
        for _ in range(rng.randint(8, 22)):
            number += 1
            moment = day.replace(hour=rng.randint(10, 22), minute=rng.randint(0, 59))
            customer = rng.choice(NAMES)
            for r in rng.sample(sellable, 2 if rng.random() < 0.12 else 1):
                out.append([moment.strftime("%d.%m.%Y %H:%M"), f"{number:06d}", r["Название"], r["Цвет"], r["Размер"],
                            1, int(r["Цена"]), customer, phone(customer)])
        day += timedelta(days=1)
    out.append([(today - timedelta(days=1)).strftime("%d.%m.%Y 18:30"), f"{number + 1:06d}", "Puma Speedcat",
                "красный", "40", 1, 54990, "Ерлан Н.", phone("Ерлан Н.")])  # not in the catalogue -> reported
    return out


def main() -> None:
    CHECK.mkdir(exist_ok=True)
    rows = catalogue()
    shutil.copy(OUT / "товары.xlsx", CHECK / "1_товары.xlsx")
    shutil.copy(OUT / "правила.txt", CHECK / "2_ответы_покупателям.txt")
    shutil.copy(OUT / "продажи.csv", CHECK / "3_история_продаж.csv")
    write_xlsx(CHECK / "4_остатки_декабрь.xlsx", stock_update(rows))
    today = datetime.now(ALMATY).replace(hour=0, minute=0, second=0, microsecond=0)
    header = ["Дата", "Номер заказа", "Товар", "Цвет", "Размер", "Количество", "Цена", "Покупатель", "Телефон"]
    n = write_csv(CHECK / "5_продажи_ноябрь_декабрь.csv", header, fresh_sales(rows, today))
    print(f"{CHECK}: 5 файлов, свежих продаж {n} строк")


if __name__ == "__main__":
    main()
