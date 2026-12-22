"""Sales totals and comparisons worked out from daily rows, by the rules of the Reports screen.

The periods are the ones of ``frontend/src/features/analytics/salesModel.ts`` (``periodFor``):
each ends on the last day that has sales, not on today, so the assistant and the screen give
the same figures.
"""

from calendar import monthrange
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

Period = tuple[date, date]


def add_months(day: date, months: int) -> date:
    """The same day n months away, or the month's last day when it is shorter."""
    index = day.year * 12 + day.month - 1 + months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def period_for(name: str, first: date, last: date) -> tuple[Period, Period | None]:
    """A Reports period ("7d", "30d", "90d", "year", "all") and the one it is compared with."""
    if name == "all":
        return (first, last), None
    if name == "year":
        start = add_months(last.replace(day=1), -11)
        return (start, last), (add_months(start, -12), add_months(last, -12))
    if name == "90d":
        start = last - timedelta(last.weekday() + 12 * 7)
    else:
        start = last - timedelta(6 if name == "7d" else 29)
    length = (last - start).days + 1
    return (start, last), (start - timedelta(length), start - timedelta(1))


def plain(value: Decimal | int | float) -> int | float:
    """A figure for the model: whole when it is whole, else two decimals."""
    number = Decimal(value)
    return int(number) if number == number.to_integral_value() else float(round(number, 2))


def _ratio(value: Decimal, count: Decimal | int) -> int | float | None:
    if not count:
        return None
    result = value / count
    return int(round(result)) if abs(result) >= 1000 else plain(result)


def _change(now: Decimal | int, before: Decimal | int) -> float | None:
    return float(round((Decimal(now) - before) / before * 100, 1)) if before else None


@dataclass(frozen=True)
class Totals:
    revenue: Decimal = Decimal(0)
    units: Decimal = Decimal(0)
    orders: int = 0

    def __add__(self, other: "Totals") -> "Totals":
        return Totals(
            self.revenue + other.revenue, self.units + other.units, self.orders + other.orders
        )

    def as_facts(self) -> dict[str, Any]:
        return {
            "revenue": plain(self.revenue),
            "units": plain(self.units),
            "orders": self.orders,
            "average_check": _ratio(self.revenue, self.orders),
        }


class SalesHistory:
    """Confirmed sales by local day, in the currency with the most revenue."""

    def __init__(self, rows: Iterable[Mapping[str, Any]]) -> None:
        rows = list(rows)
        revenue: dict[str, Decimal] = {}
        for row in rows:
            revenue[row["currency"]] = revenue.get(row["currency"], Decimal(0)) + row["value"]
        ranked = sorted(revenue, key=lambda code: (-revenue[code], code))
        self.currency: str | None = ranked[0] if ranked else None
        self.other_currencies = ranked[1:]
        self.days = {
            row["day"]: Totals(row["value"], row["units"], int(row["orders"]))
            for row in rows
            if row["currency"] == self.currency
        }

    @property
    def first(self) -> date | None:
        return min(self.days, default=None)

    @property
    def last(self) -> date | None:
        return max(self.days, default=None)

    def total(self, start: date, end: date) -> Totals:
        total = Totals()
        for day, sales in self.days.items():
            if start <= day <= end:
                total += sales
        return total

    def compared(self, period: Period, previous: Period | None) -> dict[str, Any]:
        now = self.total(*period)
        facts = {"from": str(period[0]), "to": str(period[1]), **now.as_facts()}
        if previous is None or self.first is None or previous[0] < self.first:
            return facts  # Never compared with a period the records do not fully cover.
        before = self.total(*previous)
        return {
            **facts,
            "previous_period": {
                "from": str(previous[0]),
                "to": str(previous[1]),
                **before.as_facts(),
            },
            "change_percent": {
                "revenue": _change(now.revenue, before.revenue),
                "units": _change(now.units, before.units),
                "orders": _change(now.orders, before.orders),
            },
        }

    def by_day(self, start: date, end: date) -> dict[str, Any]:
        """One row per calendar day; a day without sales is a zero, not a gap."""
        days = [start + timedelta(i) for i in range((end - start).days + 1)]
        rows = []
        for day in days:
            sales = self.days.get(day, Totals())
            rows.append(
                [f"{day} {day:%a}", plain(sales.revenue), plain(sales.units), sales.orders]
            )
        return {"columns": ["day", "revenue", "units", "orders"], "rows": rows}

    def by_month(self, months: int) -> dict[str, Any]:
        """The latest months that have sales; the newest one may still be running."""
        totals: dict[str, Totals] = {}
        for day, sales in sorted(self.days.items()):
            key = f"{day:%Y-%m}"
            totals[key] = totals.get(key, Totals()) + sales
        rows = [
            [key, plain(total.revenue), plain(total.units), total.orders]
            for key, total in list(totals.items())[-months:]
        ]
        return {"columns": ["month", "revenue", "units", "orders"], "rows": rows}

    def weekdays(self, start: date, end: date) -> dict[str, Any]:
        """Average sales of one Monday, one Tuesday… in the period."""
        totals = [Totals() for _ in range(7)]
        counts = [0] * 7
        for offset in range((end - start).days + 1):
            day = start + timedelta(offset)
            counts[day.weekday()] += 1
            totals[day.weekday()] += self.days.get(day, Totals())
        names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        return {
            "columns": ["weekday", "average_revenue", "average_units"],
            "rows": [
                [name, _ratio(total.revenue, count), _ratio(total.units, count)]
                for name, total, count in zip(names, totals, counts, strict=True)
                if count
            ],
        }

    def best_days(self, start: date, end: date, limit: int) -> dict[str, Any]:
        chosen = sorted(
            ((day, sales) for day, sales in self.days.items() if start <= day <= end),
            key=lambda item: (-item[1].revenue, item[0]),
        )[:limit]
        return {
            "columns": ["day", "revenue", "units", "orders"],
            "rows": [
                [str(day), plain(sales.revenue), plain(sales.units), sales.orders]
                for day, sales in chosen
            ],
        }
