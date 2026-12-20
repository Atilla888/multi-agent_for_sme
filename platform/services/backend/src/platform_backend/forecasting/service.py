"""The ``forecast_sales`` backend: a VALIDATED model of this business plus its recent sales."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd

from platform_backend.domain.context import ExecutionContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.forecasting import artifacts
from platform_backend.forecasting.calendar import ShopCalendar
from platform_backend.forecasting.model import (
    HORIZON,
    MIN_ORIGIN,
    feature_rows,
    precompute,
    predict,
)
from platform_backend.forecasting.series import build_panel
from platform_backend.tools.contracts import ForecastSalesInput

# (business_id, first day, last day) -> confirmed order lines with a local ``day``
HistoryLoader = Callable[[UUID, date, date], Iterable[Mapping[str, Any]]]
HISTORY_DAYS = 400  # covers the 364-day same-weekday-last-year feature
STALE_DAYS = 14


def _not_ready(detail: str = "MODEL_NOT_READY") -> DomainFailure:
    return DomainFailure(
        ErrorCode.DEPENDENCY_UNAVAILABLE, "Validated forecast model is not ready", detail=detail
    )


class ArtifactForecastService:
    def __init__(
        self,
        history: HistoryLoader,
        root: Path | None = None,
        timezone: str = "Asia/Almaty",
    ) -> None:
        self._history = history
        self._root = root or artifacts.model_root()
        self._timezone = timezone

    def forecast(self, context: ExecutionContext, request: ForecastSalesInput) -> dict[str, Any]:
        stored = artifacts.latest_validated(self._root, context.business_id)
        if stored is None:
            raise _not_ready()
        days_per_step = {"DAY": 1, "WEEK": 7}.get(request.granularity)
        if days_per_step is None or request.horizon * days_per_step > HORIZON:
            raise DomainFailure(
                ErrorCode.VALIDATION_ERROR,
                f"Forecasts reach at most {HORIZON} days ahead",
                detail="HORIZON_NOT_SUPPORTED",
            )
        manifest = stored.manifest
        origin_day = pd.Timestamp(request.as_of).tz_convert(self._timezone).date() - timedelta(1)
        rows = list(
            self._history(context.business_id, origin_day - timedelta(HISTORY_DAYS), origin_day)
        )
        if not rows:
            raise _not_ready("NO_RECENT_SALES")
        last_sale = max(pd.Timestamp(row["day"]).date() for row in rows)
        if (origin_day - last_sale).days > STALE_DAYS:
            # Zeros since the last recorded sale would read as a collapse in demand.
            raise _not_ready("SALES_HISTORY_STALE")
        panel = build_panel(rows, end=origin_day, groups=manifest["groups"])
        if len(panel.dates) <= MIN_ORIGIN:
            raise _not_ready("NOT_ENOUGH_HISTORY")
        calendar = ShopCalendar.from_manifest(manifest.get("calendar"))
        pre = precompute(panel)
        origin = len(panel.dates) - 1
        days = request.horizon * days_per_step
        frame, _, _, _ = feature_rows(panel, pre, calendar, np.array([origin]), range(1, days + 1))
        units = predict(stored.booster(), frame).reshape(days, -1)  # (day, group)

        product = str(request.product_id) if request.product_id else None
        if product is not None:
            group = manifest["product_group"].get(product)
            if group is None:
                raise _not_ready("NO_SALES_HISTORY_FOR_PRODUCT")
            g = manifest["groups"].index(group)
            share = float(manifest["product_share"].get(product, 0.0))
            point = units[:, g] * share
            level, scale = "group", share
            price = panel.price()[g]
        else:
            point = units.sum(axis=1)
            level, scale = "total", 1.0
            price = None
        quantiles = manifest["backtest"]["interval_ratio_quantiles"][level]
        base = units[:, g] if product is not None else point
        low = np.array([
            max(0.0, base[i] + quantiles[str(i + 1)][0] * math.sqrt(base[i] + 1)) * scale
            for i in range(days)
        ])
        high = np.array([
            max(0.0, base[i] + quantiles[str(i + 1)][1] * math.sqrt(base[i] + 1)) * scale
            for i in range(days)
        ])
        point_scaled = base * scale
        low, high = np.minimum(low, point_scaled), np.maximum(high, point_scaled)
        value_mode = request.target_definition == "CONFIRMED_ORDER_VALUE"
        if value_mode:
            if product is not None:
                factor = np.full(days, price)
                point, low, high = point * factor, low * factor, high * factor
            else:
                prices = panel.price()
                value = (units * prices).sum(axis=1)
                ratio = np.divide(value, point, out=np.zeros(days), where=point > 0)
                point, low, high = value, low * ratio, high * ratio
        dates = [origin_day + timedelta(days=i + 1) for i in range(days)]
        points: list[dict[str, Any]] = [
            {"date": d.isoformat(), "predicted": round(float(p), 2),
             "low": round(float(lo), 2), "high": round(float(hi), 2)}
            for d, p, lo, hi in zip(dates, point, low, high, strict=True)
        ]
        if days_per_step == 7:
            points = [
                {"week_start": points[i]["date"],
                 "predicted": round(sum(p["predicted"] for p in points[i:i + 7]), 2),
                 "low": round(sum(p["low"] for p in points[i:i + 7]), 2),
                 "high": round(sum(p["high"] for p in points[i:i + 7]), 2)}
                for i in range(0, days, 7)
            ]
        metrics = manifest["backtest"]["metrics"]["total" if product is None else "groups"]
        return {
            "kind": "FORECAST",
            "is_actual": False,
            "target_definition": request.target_definition,
            "unit": manifest.get("currency") if value_mode else "units",
            "granularity": request.granularity,
            "as_of": request.as_of.isoformat(),
            "history_through": origin_day.isoformat(),
            "product_id": product,
            "product_group": manifest["groups"][g] if product is not None else None,
            "series": points,
            "total": {
                "predicted": round(sum(p["predicted"] for p in points), 2),
                "low": round(sum(p["low"] for p in points), 2),
                "high": round(sum(p["high"] for p in points), 2),
            },
            "interval": "10th-90th percentile of backtest errors; the total is conservative",
            "model": {
                "version": manifest["model_version"],
                "algorithm": manifest["algorithm"],
                "trained_through": manifest["history"]["to"],
                "backtest_mase": round(metrics["xgboost"]["mase"], 3),
                "baseline_mase": round(metrics["seasonal_naive"]["mase"], 3),
                "dataset_version": manifest["dataset_version"],
            },
            "limitations": manifest.get("limitations", []),
            "generated_at": datetime.now(UTC).isoformat(),
        }


def database_history(database: Any) -> HistoryLoader:
    def load(business_id: UUID, first: date, last: date) -> list[dict[str, Any]]:
        with database.transaction(business_id) as repository:
            return [dict(row) for row in repository.forecast_sales_rows(first, last)]

    return load
