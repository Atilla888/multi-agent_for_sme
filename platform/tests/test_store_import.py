import io
import zipfile
from zoneinfo import ZoneInfo

import pytest

from platform_backend.api.uploads import extract_text, looks_like_table, split_rule_text
from platform_backend.application.store_import import (
    FileRejected,
    ImportKind,
    detect_columns,
    display_name,
    interpret,
    parse_file,
    product_key,
    read_table,
)

ALMATY = ZoneInfo("Asia/Almaty")


def _xlsx(rows: list[list[str]]) -> bytes:
    cells = "".join(
        "<row>"
        + "".join(f'<c t="inlineStr"><is><t>{v}</t></is></c>' for v in row)
        + "</row>"
        for row in rows
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        book.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{cells}</sheetData></worksheet>",
        )
    return buffer.getvalue()


def test_reads_xlsx_and_recognises_russian_headers() -> None:
    data = _xlsx([["Прайс магазина"], ["Наименование", "Цвет", "Размер", "Цена, тг", "Остаток"],
                  ["Nike Air Force 1", "белые", "42", "67 400", "5"]])
    parsed = parse_file(ImportKind.CATALOG, data, "товары.xlsx")
    assert parsed.header[0] == "Наименование"
    mapping = detect_columns(parsed.header, ImportKind.CATALOG)
    assert mapping == {"name": 0, "color": 1, "size": 2, "price": 3, "stock": 4}
    row = interpret(ImportKind.CATALOG, parsed.body[0], 3, mapping, ALMATY)
    assert row.problem is None and row.values["price"] == "67400" and row.values["stock"] == "5"


def test_reads_windows_1251_semicolon_csv() -> None:
    data = "Товар;Цена;Кол-во\nAdidas Samba;59990;2\n".encode("cp1251")
    rows = read_table(data)
    assert rows[1] == ["Adidas Samba", "59990", "2"]
    assert detect_columns(rows[0], ImportKind.CATALOG) == {"name": 0, "price": 1, "stock": 2}


def test_old_xls_is_refused_with_code() -> None:
    with pytest.raises(FileRejected) as caught:
        read_table(b"\xd0\xcf\x11\xe0junk", "old.xls")
    assert caught.value.code == "XLS_NOT_SUPPORTED"


def test_row_problems_are_codes() -> None:
    mapping = {"name": 0, "price": 1}
    assert interpret(ImportKind.CATALOG, ["X", ""], 2, mapping, ALMATY).problem.code == "MISSING_PRICE"
    bad = interpret(ImportKind.CATALOG, ["X", "дорого"], 2, mapping, ALMATY).problem
    assert bad.code == "BAD_NUMBER" and bad.params == {"value": "дорого"}


def test_sales_dates_accept_russian_and_excel_formats() -> None:
    mapping = {"date": 0, "name": 1}
    first = interpret(ImportKind.SALES, ["14.03.2025 18:05", "Samba"], 2, mapping, ALMATY)
    assert first.values["date"].startswith("2025-03-14T18:05")
    serial = interpret(ImportKind.SALES, ["45730", "Samba"], 3, mapping, ALMATY)
    assert serial.values["date"].startswith("2025-03-14")
    assert serial.values["quantity"] == "1"


def test_system_codes_are_stable_and_hidden_in_names() -> None:
    assert product_key("Nike AF1", "Белые", "42") == product_key("nike  af1", "белые", "42")
    assert display_name("Nike AF1", "белые", "42") == "Nike AF1, белые, размер 42"


def test_rule_text_helpers() -> None:
    assert split_rule_text("Возврат и обмен", "Возврат и обмен\n\n14 дней.") == "14 дней."
    assert looks_like_table(b"sku,name,price\nA,B,1\nC,D,2\n")
    assert extract_text("Доставка 1-2 дня.".encode("cp1251"), "rules.txt") == "Доставка 1-2 дня."
