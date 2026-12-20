"""From confirmed order lines to a dense daily panel of units per product group."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

_SIZE_SUFFIX = re.compile(r"\s+(EU|US|UK|RU)?\s*\d{1,2}([.,]5)?$", re.IGNORECASE)


def product_group(name: str) -> str:
    """The sellable model a size variant belongs to.

    Imported catalogues write ``"Model, colour, size"``; the demo catalogue writes
    ``"Nike Air Force 1 '07 White EU 36"``. Forecasting per size is too sparse, so sizes share a
    group and the group forecast is split back to a size by its recent share of sales.
    """
    name = name.strip()
    if ", " in name:
        parts = name.split(", ")
        return ", ".join(parts[:-1]) if len(parts) > 2 else parts[0]
    return _SIZE_SUFFIX.sub("", name) or name


@dataclass(frozen=True)
class SalesPanel:
    """Units (and value) per day and product group; days without sales are zeros, not gaps."""

    dates: pd.DatetimeIndex
    groups: tuple[str, ...]
    units: np.ndarray  # shape (days, groups)
    value: np.ndarray  # shape (days, groups), in the business currency
    product_group: Mapping[str, str]  # product_id -> group
    product_share: Mapping[str, float]  # product_id -> share of its group, last 90 days
    currency: str | None

    @property
    def last_date(self) -> date:
        return self.dates[-1].date()

    def price(self, window: int = 28) -> np.ndarray:
        """Average selling price per group over the last ``window`` days with sales."""
        units = self.units[-window:].sum(axis=0)
        value = self.value[-window:].sum(axis=0)
        overall_units = self.units.sum(axis=0)
        overall = np.divide(
            self.value.sum(axis=0), overall_units, out=np.zeros(len(self.groups)),
            where=overall_units > 0,
        )
        price: np.ndarray = np.where(units > 0, value / np.maximum(units, 1e-9), overall)
        return price


def build_panel(
    rows: Iterable[Mapping[str, Any]],
    *,
    end: date | None = None,
    groups: Iterable[str] | None = None,
) -> SalesPanel:
    """Rows: ``day`` (local date), ``product_id``, ``name``, ``quantity``, ``value``,
    ``currency``."""
    frame = pd.DataFrame(list(rows))
    if frame.empty:
        raise ValueError("No confirmed sales")
    frame["day"] = pd.to_datetime(frame["day"]).dt.normalize()
    frame["product_id"] = frame["product_id"].astype(str)
    frame["group"] = frame["name"].map(product_group)
    frame["quantity"] = frame["quantity"].astype(float)
    frame["value"] = frame["value"].astype(float)
    currencies: list[Any] = (
        list(frame["currency"].dropna().unique()) if "currency" in frame else []
    )
    if len(currencies) > 1:
        raise ValueError("Sales in more than one currency")
    last = pd.Timestamp(end) if end else frame["day"].max()
    frame = frame[frame["day"] <= last]
    dates = pd.date_range(frame["day"].min(), last, freq="D")
    known = list(groups) if groups is not None else sorted(frame["group"].unique())
    frame = frame[frame["group"].isin(known)]
    units = (
        frame.pivot_table(index="day", columns="group", values="quantity", aggfunc="sum")
        .reindex(index=dates, columns=known).fillna(0.0)
    )
    value = (
        frame.pivot_table(index="day", columns="group", values="value", aggfunc="sum")
        .reindex(index=dates, columns=known).fillna(0.0)
    )
    recent = frame[frame["day"] > last - timedelta(days=90)]
    if recent.empty:
        recent = frame
    by_product = recent.groupby(["product_id", "group"])["quantity"].sum().reset_index()
    group_total = by_product.groupby("group")["quantity"].transform("sum")
    by_product["share"] = np.where(group_total > 0, by_product["quantity"] / group_total, 0.0)
    mapping = dict(zip(frame["product_id"], frame["group"], strict=False))
    shares = {pid: 0.0 for pid in mapping}
    shares.update(dict(zip(by_product["product_id"], by_product["share"], strict=False)))
    return SalesPanel(
        dates=dates,
        groups=tuple(known),
        units=units.to_numpy(dtype=float),
        value=value.to_numpy(dtype=float),
        product_group=mapping,
        product_share=shares,
        currency=str(currencies[0]) if len(currencies) else None,
    )
