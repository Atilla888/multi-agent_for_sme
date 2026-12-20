"""Calendar features: Kazakhstan public holidays and the shop's own promotion days."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

# Fixed-date public holidays of the Republic of Kazakhstan. Kurban Ait moves with the lunar
# calendar and is left to the shop calendar.
_KZ_FIXED = {
    (1, 1), (1, 2), (1, 7), (3, 8), (3, 21), (3, 22), (3, 23), (5, 1), (5, 7), (5, 9),
    (7, 6), (8, 30), (10, 25), (12, 16),
}


def kz_holiday(day: date) -> bool:
    return (day.month, day.day) in _KZ_FIXED


@dataclass(frozen=True)
class ShopCalendar:
    """Promotion and Black Friday days the shop has planned or run; holidays are built in."""

    promo: frozenset[date] = field(default_factory=frozenset)
    black_friday: frozenset[date] = field(default_factory=frozenset)
    holidays: frozenset[date] = field(default_factory=frozenset)

    def flags(self, days: Iterable[date]) -> list[tuple[int, int, int]]:
        return [
            (
                int(day in self.promo),
                int(day in self.black_friday),
                int(day in self.holidays or kz_holiday(day)),
            )
            for day in days
        ]

    def to_manifest(self) -> dict[str, list[str]]:
        return {
            "promo": sorted(d.isoformat() for d in self.promo),
            "black_friday": sorted(d.isoformat() for d in self.black_friday),
            "holidays": sorted(d.isoformat() for d in self.holidays),
        }

    @classmethod
    def from_manifest(cls, data: dict[str, list[str]] | None) -> ShopCalendar:
        data = data or {}
        return cls(
            *(frozenset(date.fromisoformat(d) for d in data.get(key, ()))
              for key in ("promo", "black_friday", "holidays"))
        )

    @classmethod
    def from_csv(cls, path: Path) -> ShopCalendar:
        """``date,promo,black_friday,public_holiday`` with 0/1 flags (data/sneaker_dataset)."""
        promo, friday, holidays = set(), set(), set()
        with path.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                day = date.fromisoformat(row["date"])
                if row.get("promo") == "1":
                    promo.add(day)
                if row.get("black_friday") == "1":
                    friday.add(day)
                if row.get("public_holiday") == "1":
                    holidays.add(day)
        return cls(frozenset(promo), frozenset(friday), frozenset(holidays))
