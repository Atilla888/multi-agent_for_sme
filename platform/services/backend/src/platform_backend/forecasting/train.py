"""Train, backtest and store a shop's sales forecasting model.

    python -m platform_backend.forecasting.train --csv data/sneaker_dataset
    python -m platform_backend.forecasting.train --database-url "$DATABASE_URL" --business-id <id>

The model is saved as VALIDATED only if its backtest MASE is below 1 and below both baselines;
otherwise it is saved as CANDIDATE and the forecast tool keeps answering MODEL_NOT_READY.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd

from platform_backend.forecasting import artifacts
from platform_backend.forecasting.calendar import ShopCalendar
from platform_backend.forecasting.model import (
    FEATURES,
    HORIZON,
    MIN_ORIGIN,
    XGB_PARAMS,
    XGB_ROUNDS,
    backtest,
    fit,
    passes,
    precompute,
)
from platform_backend.forecasting.series import build_panel

MIN_HISTORY_DAYS = MIN_ORIGIN + 4 * HORIZON + 60  # features + backtest folds + training origins


def csv_rows(dataset: Path, timezone: str = "Asia/Almaty") -> tuple[UUID, list[dict[str, Any]]]:
    """Confirmed order lines from the CSV layout of data/sneaker_dataset (physical schema)."""
    orders = pd.read_csv(dataset / "orders.csv", usecols=["id", "status", "currency", "created_at",
                                                          "business_id"])
    items = pd.read_csv(dataset / "order_items.csv",
                        usecols=["order_id", "product_id", "quantity", "unit_price"])
    products = pd.read_csv(dataset / "products.csv", usecols=["id", "name"])
    orders = orders[orders["status"] == "CONFIRMED"]
    lines = items.merge(orders, left_on="order_id", right_on="id").merge(
        products, left_on="product_id", right_on="id", suffixes=("", "_product")
    )
    local = pd.to_datetime(lines["created_at"], utc=True).dt.tz_convert(timezone)
    lines = lines.assign(
        day=local.dt.date,
        value=lines["quantity"] * lines["unit_price"],
    )
    business_id = UUID(str(orders["business_id"].iloc[0]))
    columns = ["day", "product_id", "name", "quantity", "value", "currency"]
    records: list[dict[str, Any]] = lines[columns].to_dict("records")  # type: ignore[assignment]
    return business_id, records


def database_rows(database_url: str, business_id: UUID) -> list[dict[str, Any]]:
    from platform_backend.repositories.postgres import PostgresDatabase

    with PostgresDatabase(database_url).transaction(business_id) as repository:
        return [dict(row) for row in repository.forecast_sales_rows(None, None)]


def train(
    business_id: UUID,
    rows: Iterable[Mapping[str, Any]],
    calendar: ShopCalendar,
    root: Path,
    *,
    dataset_version: str,
    end: date | None = None,
) -> tuple[Path, dict[str, Any]]:
    panel = build_panel(rows, end=end)
    if len(panel.dates) < MIN_HISTORY_DAYS:
        raise SystemExit(
            f"MODEL_NOT_READY: {len(panel.dates)} days of sales, {MIN_HISTORY_DAYS} needed"
        )
    report = backtest(panel, calendar)
    model = fit(panel, precompute(panel), calendar, len(panel.dates) - 1)
    status = "VALIDATED" if passes(report["metrics"]) else "CANDIDATE"
    created = datetime.now(UTC)
    version = f"xgb-daily-{created:%Y%m%dT%H%M%S}"
    manifest = {
        "business_id": str(business_id),
        "model_version": version,
        "dataset_version": dataset_version,
        "status": status,
        "created_at": created.isoformat(),
        "algorithm": "XGBoost (direct multi-horizon, Poisson objective)",
        "params": {**XGB_PARAMS, "rounds": XGB_ROUNDS},
        "features": list(FEATURES),
        "target": "CONFIRMED_ORDER_UNITS per day and product group",
        "horizon_days": HORIZON,
        "history": {
            "from": panel.dates[0].date().isoformat(),
            "to": panel.last_date.isoformat(),
            "days": len(panel.dates),
        },
        "currency": panel.currency,
        "groups": list(panel.groups),
        "product_group": dict(panel.product_group),
        "product_share": {k: round(float(v), 6) for k, v in panel.product_share.items()},
        "calendar": calendar.to_manifest(),
        "backtest": {k: v for k, v in report.items() if k != "series"},
        "limitations": [
            "Demand is learned from confirmed orders; stock-outs are not modelled.",
            "Future promotions count only if they are in the shop calendar.",
        ],
    }
    path = artifacts.save(root, business_id, version, model, manifest)
    (path / "backtest_series.json").write_text(json.dumps(report["series"]), encoding="utf-8")
    return path, manifest


def _table(manifest: dict[str, Any]) -> str:
    lines = ["| Уровень | Модель | MAE | RMSE | MASE |", "| --- | --- | --- | --- | --- |"]
    for level, label in (("groups", "модель обуви"), ("total", "весь магазин")):
        for name, values in manifest["backtest"]["metrics"][level].items():
            lines.append(
                f"| {label} | {name} | {values['mae']:.3f} | {values['rmse']:.3f} | "
                f"{values['mase']:.3f} |"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path, help="dataset folder in the physical-schema CSV layout")
    source.add_argument("--database-url")
    parser.add_argument("--business-id", type=UUID)
    parser.add_argument("--calendar", type=Path, help="date,promo,black_friday,public_holiday CSV")
    parser.add_argument("--end", type=date.fromisoformat, help="last day of history to use")
    parser.add_argument("--out", type=Path, default=None, help="model folder root")
    args = parser.parse_args(argv)
    if args.csv:
        business_id, rows = csv_rows(args.csv)
        calendar_file = args.calendar or args.csv / "calendar.csv"
        dataset_version = f"csv:{args.csv.name}"
    else:
        if args.business_id is None:
            parser.error("--business-id is required with --database-url")
        business_id = args.business_id
        rows = database_rows(args.database_url, business_id)
        calendar_file = args.calendar
        dataset_version = "database"
    calendar = (
        ShopCalendar.from_csv(calendar_file)
        if calendar_file and calendar_file.is_file() else ShopCalendar()
    )
    path, manifest = train(
        business_id, rows, calendar, args.out or artifacts.model_root(),
        dataset_version=dataset_version, end=args.end,
    )
    print(f"{manifest['status']}: {path}")
    print(_table(manifest))
    by_h = manifest["backtest"]["mase_by_horizon"]
    print("MASE by horizon:", ", ".join(f"h{h}={v:.2f}" for h, v in by_h.items()))
    if not np.isfinite(manifest["backtest"]["metrics"]["groups"]["xgboost"]["mase"]):
        print("warning: MASE undefined (no series with a non-zero seasonal-naive scale)")


if __name__ == "__main__":
    main()
