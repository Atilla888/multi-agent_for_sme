"""Direct multi-horizon XGBoost forecaster, baselines and the rolling-origin backtest.

Every training row is (group, origin day o, horizon h): features use only days <= o, the
target is units on day o + h. One model covers h = 1..H, so no prediction is fed back in.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from platform_backend.forecasting.calendar import ShopCalendar
from platform_backend.forecasting.series import SalesPanel

HORIZON = 14
SEASON = 7
MIN_ORIGIN = 91  # days of history the slowest feature (91-day mean) needs
FEATURES = (
    "h", "last", "mean7", "mean28", "mean91", "std28", "zero28", "seas7", "seas14", "yoy",
    "price_ratio", "dow", "month", "dom", "promo", "black_friday", "holiday", "level",
)
XGB_ROUNDS = 400
XGB_PARAMS: dict[str, Any] = {
    "objective": "count:poisson",
    "eta": 0.05,
    "max_depth": 6,
    "min_child_weight": 5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "tree_method": "hist",
    "seed": 2026,
    "nthread": 4,
}


def _window_stats(units: np.ndarray, width: int) -> tuple[np.ndarray, np.ndarray]:
    """Mean and std over the ``width`` days ending at each day (inclusive)."""
    pad = np.zeros((1, units.shape[1]))
    s1 = np.vstack([pad, np.cumsum(units, axis=0)])
    s2 = np.vstack([pad, np.cumsum(units**2, axis=0)])
    end = np.arange(1, units.shape[0] + 1)
    start = np.maximum(end - width, 0)
    count = (end - start)[:, None]
    mean = (s1[end] - s1[start]) / count
    var = np.maximum((s2[end] - s2[start]) / count - mean**2, 0)
    return mean, np.sqrt(var)


@dataclass(frozen=True)
class Precomputed:
    mean7: np.ndarray
    mean28: np.ndarray
    mean91: np.ndarray
    std28: np.ndarray
    zero28: np.ndarray
    price7: np.ndarray
    price91: np.ndarray


def precompute(panel: SalesPanel) -> Precomputed:
    units = panel.units
    mean7, _ = _window_stats(units, 7)
    mean28, std28 = _window_stats(units, 28)
    mean91, _ = _window_stats(units, 91)
    zero28, _ = _window_stats((units == 0).astype(float), 28)
    v7, _ = _window_stats(panel.value, 7)
    v91, _ = _window_stats(panel.value, 91)
    price7 = np.divide(v7, mean7, out=np.zeros_like(v7), where=mean7 > 0)
    price91 = np.divide(v91, mean91, out=np.zeros_like(v91), where=mean91 > 0)
    return Precomputed(mean7, mean28, mean91, std28, zero28, price7, price91)


def seasonal_index(origin: int, h: int, lag_weeks: int = 1) -> int:
    """The latest day <= origin on the target's weekday (``lag_weeks`` = 2: one week before)."""
    return origin + h - SEASON * (math.ceil(h / SEASON) + lag_weeks - 1)


def feature_rows(
    panel: SalesPanel,
    pre: Precomputed,
    calendar: ShopCalendar,
    origins: np.ndarray,
    horizons: range = range(1, HORIZON + 1),
    *,
    target_dates: pd.DatetimeIndex | None = None,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    """Features for every (origin, h, group). Returns frame, origin idx, h, group idx."""
    units = panel.units
    n_groups = units.shape[1]
    all_dates = panel.dates if target_dates is None else target_dates
    blocks = []
    o_idx, h_idx, g_idx = [], [], []
    for origin in origins:
        for h in horizons:
            target = origin + h
            day = all_dates[target] if target < len(all_dates) else (
                panel.dates[origin] + pd.Timedelta(days=h)
            )
            promo, friday, holiday = calendar.flags([day.date()])[0]
            yoy_i = target - 364
            price_ratio = np.divide(
                pre.price7[origin], pre.price91[origin],
                out=np.ones(n_groups), where=pre.price91[origin] > 0,
            )
            blocks.append(np.column_stack([
                np.full(n_groups, h),
                units[origin],
                pre.mean7[origin], pre.mean28[origin], pre.mean91[origin],
                pre.std28[origin], pre.zero28[origin],
                units[seasonal_index(origin, h)],
                units[seasonal_index(origin, h, 2)],
                units[yoy_i] if 0 <= yoy_i <= origin else np.full(n_groups, np.nan),
                price_ratio,
                np.full(n_groups, day.day_of_week), np.full(n_groups, day.month),
                np.full(n_groups, day.day),
                np.full(n_groups, promo), np.full(n_groups, friday), np.full(n_groups, holiday),
                np.log1p(pre.mean91[origin]),
            ]))
            o_idx.append(np.full(n_groups, origin))
            h_idx.append(np.full(n_groups, h))
            g_idx.append(np.arange(n_groups))
    frame = pd.DataFrame(np.vstack(blocks), columns=list(FEATURES))
    return frame, np.concatenate(o_idx), np.concatenate(h_idx), np.concatenate(g_idx)


def predict(booster: Any, frame: pd.DataFrame) -> np.ndarray:
    import xgboost  # heavy import, only where a model is used

    result: np.ndarray = np.maximum(booster.predict(xgboost.DMatrix(frame)), 0)
    return result


def fit(
    panel: SalesPanel, pre: Precomputed, calendar: ShopCalendar, last_target: int, step: int = 3
) -> Any:
    """Train on every ``step``-th origin whose targets all end on or before ``last_target``."""
    origins = np.arange(MIN_ORIGIN, last_target - HORIZON + 1, step)
    if len(origins) < 20:
        raise ValueError("Not enough history to train")
    frame, _, _, _ = feature_rows(panel, pre, calendar, origins)
    targets = np.concatenate([
        panel.units[origin + h] for origin in origins for h in range(1, HORIZON + 1)
    ])
    import xgboost

    return xgboost.train(XGB_PARAMS, xgboost.DMatrix(frame, label=targets), XGB_ROUNDS)


def _mase(actual: np.ndarray, predicted: np.ndarray, scale: np.ndarray) -> float:
    """Mean over series of MAE / in-sample seasonal-naive MAE; series with zero scale skipped."""
    mae = np.abs(actual - predicted).mean(axis=0)
    usable = scale > 0
    return float((mae[usable] / scale[usable]).mean()) if usable.any() else float("nan")


def _scale(units: np.ndarray, origin: int) -> np.ndarray:
    history = units[: origin + 1]
    scale: np.ndarray = np.abs(history[SEASON:] - history[:-SEASON]).mean(axis=0)
    return scale


def _summary(actual: np.ndarray, predicted: np.ndarray, scale: np.ndarray) -> dict[str, float]:
    err = actual - predicted
    return {
        "mae": float(np.abs(err).mean()),
        "rmse": float(np.sqrt((err**2).mean())),
        "mase": _mase(actual, predicted, scale),
    }


def backtest(
    panel: SalesPanel, calendar: ShopCalendar, folds: int = 4
) -> dict[str, Any]:
    """Rolling origin: ``folds`` origins 14 days apart over the last folds*14 days.

    For each fold the model is refitted on targets up to its origin, then XGBoost, naive and
    seasonal-naive forecasts for days origin+1..origin+14 are scored per group and for the
    whole shop. Residual ratios per horizon feed the prediction interval.
    """
    pre = precompute(panel)
    last = len(panel.dates) - 1
    names = ("xgboost", "naive", "seasonal_naive")
    group_actual: list[np.ndarray] = []
    group_pred: dict[str, list[np.ndarray]] = {name: [] for name in names}
    total_actual: list[np.ndarray] = []
    total_pred: dict[str, list[np.ndarray]] = {name: [] for name in names}
    scales: list[np.ndarray] = []
    total_scales: list[np.ndarray] = []
    residuals: dict[str, dict[int, list[float]]] = {"group": {}, "total": {}}
    fold_origins = []
    for k in range(folds, 0, -1):
        origin = last - HORIZON * k
        if origin - HORIZON < MIN_ORIGIN + 60:
            continue
        fold_origins.append(origin)
        model = fit(panel, pre, calendar, origin)
        frame, _, h_idx, g_idx = feature_rows(panel, pre, calendar, np.array([origin]))
        xgb = predict(model, frame).reshape(HORIZON, -1)
        actual = np.stack([panel.units[origin + h] for h in range(1, HORIZON + 1)])
        naive = np.tile(panel.units[origin], (HORIZON, 1))
        seasonal = np.stack(
            [panel.units[seasonal_index(origin, h)] for h in range(1, HORIZON + 1)]
        )
        group_actual.append(actual)
        for name, pred in zip(names, (xgb, naive, seasonal), strict=True):
            group_pred[name].append(pred)
            total_pred[name].append(pred.sum(axis=1, keepdims=True))
        total_actual.append(actual.sum(axis=1, keepdims=True))
        scale = _scale(panel.units, origin)
        scales.append(scale)
        total_scales.append(_scale(panel.units.sum(axis=1, keepdims=True), origin))
        for h in range(HORIZON):
            residuals["group"].setdefault(h + 1, []).extend(
                ((actual[h] - xgb[h]) / np.sqrt(xgb[h] + 1)).tolist()
            )
            t_pred = xgb[h].sum()
            residuals["total"].setdefault(h + 1, []).append(
                float((actual[h].sum() - t_pred) / math.sqrt(t_pred + 1))
            )
    if not fold_origins:
        raise ValueError("Not enough history for a backtest")
    scale = np.mean(scales, axis=0)
    total_scale = np.mean(total_scales, axis=0)
    actual = np.vstack(group_actual)
    t_actual = np.vstack(total_actual)
    metrics = {
        "groups": {n: _summary(actual, np.vstack(group_pred[n]), scale) for n in names},
        "total": {n: _summary(t_actual, np.vstack(total_pred[n]), total_scale) for n in names},
    }
    quantiles = {
        level: {
            str(h): [float(np.quantile(vals, 0.1)), float(np.quantile(vals, 0.9))]
            for h, vals in by_h.items()
        }
        for level, by_h in residuals.items()
    }
    by_horizon = {
        str(h + 1): _mase(
            actual.reshape(len(fold_origins), HORIZON, -1)[:, h],
            np.vstack(group_pred["xgboost"]).reshape(len(fold_origins), HORIZON, -1)[:, h],
            scale,
        )
        for h in range(HORIZON)
    }
    return {
        "folds": [panel.dates[o].date().isoformat() for o in fold_origins],
        "metrics": metrics,
        "mase_by_horizon": by_horizon,
        "interval_ratio_quantiles": quantiles,
        "series": {
            "dates": [
                (panel.dates[o] + pd.Timedelta(days=h)).date().isoformat()
                for o in fold_origins for h in range(1, HORIZON + 1)
            ],
            "actual": t_actual.ravel().tolist(),
            "xgboost": np.vstack(total_pred["xgboost"]).ravel().tolist(),
            "seasonal_naive": np.vstack(total_pred["seasonal_naive"]).ravel().tolist(),
        },
    }


def passes(metrics: dict[str, Any]) -> bool:
    """VALIDATED only when XGBoost beats both baselines and the seasonal-naive scale."""
    groups = metrics["groups"]
    mase = groups["xgboost"]["mase"]
    return bool(
        mase < 1
        and mase < groups["naive"]["mase"]
        and mase < groups["seasonal_naive"]["mase"]
    )
