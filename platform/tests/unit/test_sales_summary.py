"""Periods and comparisons must match the Reports screen (salesModel.ts, periodFor)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from platform_backend.application.sales_summary import SalesHistory, add_months, period_for

FIRST, LAST = date(2024, 1, 1), date(2026, 12, 20)


@pytest.mark.parametrize(
    ("name", "period", "previous"),
    [
        ("7d", (date(2026, 12, 14), LAST), (date(2026, 12, 7), date(2026, 12, 13))),
        ("30d", (date(2026, 11, 21), LAST), (date(2026, 10, 22), date(2026, 11, 20))),
        ("90d", (date(2026, 9, 21), LAST), (date(2026, 6, 22), date(2026, 9, 20))),
        ("year", (date(2026, 1, 1), LAST), (date(2025, 1, 1), date(2025, 12, 20))),
        ("all", (FIRST, LAST), None),
    ],
)
def test_report_periods(name, period, previous):
    assert period_for(name, FIRST, LAST) == (period, previous)


def test_add_months_keeps_to_the_end_of_a_short_month():
    assert add_months(date(2024, 2, 29), -12) == date(2023, 2, 28)
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def row(day, value, units=1, orders=1, currency="KZT"):
    return {"day": day, "value": Decimal(value), "units": Decimal(units), "orders": orders,
            "currency": currency}


def test_compares_only_with_a_fully_recorded_period():
    history = SalesHistory(row(LAST - timedelta(i), 100 if i < 7 else 50) for i in range(14))
    full = history.compared(*period_for("7d", history.first, history.last))
    assert (full["revenue"], full["orders"], full["average_check"]) == (700, 7, 100)
    assert full["previous_period"]["revenue"] == 350
    assert full["change_percent"]["revenue"] == 100.0
    partial = history.compared(*period_for("30d", history.first, history.last))
    assert "previous_period" not in partial and "change_percent" not in partial


def test_one_currency_is_counted_and_the_rest_are_named():
    history = SalesHistory([row(LAST, 10, currency="USD"), row(LAST, 5000)])
    assert history.currency == "KZT" and history.other_currencies == ["USD"]
    assert history.total(LAST, LAST).revenue == 5000


def test_days_without_sales_are_zeros():
    history = SalesHistory([row(LAST - timedelta(2), 10), row(LAST, 20)])
    assert [line[1] for line in history.by_day(LAST - timedelta(2), LAST)["rows"]] == [10, 0, 20]
    assert history.by_month(5)["rows"] == [["2026-12", 30, 2, 2]]


def test_no_sales():
    history = SalesHistory([])
    assert history.first is None and history.last is None and history.currency is None
