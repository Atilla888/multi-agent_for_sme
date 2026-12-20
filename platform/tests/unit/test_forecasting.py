"""Sales forecasting: grouping, leakage-free features, backtest gate and the forecast service."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import numpy as np
import pytest

pytest.importorskip("xgboost")

from platform_backend.domain.errors import DomainFailure, ErrorCode  # noqa: E402
from platform_backend.forecasting import artifacts  # noqa: E402
from platform_backend.forecasting.calendar import ShopCalendar, kz_holiday  # noqa: E402
from platform_backend.forecasting.model import (  # noqa: E402
    feature_rows,
    passes,
    precompute,
    seasonal_index,
)
from platform_backend.forecasting.series import build_panel, product_group  # noqa: E402
from platform_backend.forecasting.service import ArtifactForecastService  # noqa: E402
from platform_backend.forecasting.train import train  # noqa: E402
from platform_backend.tools.contracts import ForecastSalesInput  # noqa: E402

START = date(2024, 1, 1)
DAYS = 420


def synthetic_rows(days: int = DAYS, start: date = START, seed: int = 7) -> list[dict]:
    """Three models in two sizes; weekend peaks and a slow trend, Poisson noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for g, (model, base) in enumerate((("Runner", 6.0), ("Court", 3.0), ("Trail", 1.5))):
        for i in range(days):
            day = start + timedelta(days=i)
            rate = base * (1.8 if day.weekday() >= 5 else 1.0) * (1 + i / days * 0.3)
            for k, (size, share) in enumerate((("40", 0.6), ("42", 0.4))):
                qty = int(rng.poisson(rate * share))
                if qty:
                    rows.append({
                        "day": day, "product_id": str(UUID(int=10 * g + k + 1)), "name": f"{model} Black EU {size}",
                        "quantity": qty, "value": qty * 10_000.0, "currency": "KZT",
                    })
    return rows


def test_sizes_share_a_product_group():
    assert product_group("Nike Air Force 1 '07 White EU 36") == "Nike Air Force 1 '07 White"
    assert product_group("Samba OG, White, 41") == "Samba OG, White"
    assert product_group("Gift card") == "Gift card"


def test_panel_fills_days_without_sales_with_zeros_and_splits_sizes():
    rows = [
        {"day": date(2025, 1, 1), "product_id": "a", "name": "Run EU 40", "quantity": 3,
         "value": 30, "currency": "KZT"},
        {"day": date(2025, 1, 3), "product_id": "b", "name": "Run EU 41", "quantity": 1,
         "value": 10, "currency": "KZT"},
    ]
    panel = build_panel(rows)
    assert panel.groups == ("Run",)
    assert panel.units[:, 0].tolist() == [3.0, 0.0, 1.0]
    assert panel.product_share == pytest.approx({"a": 0.75, "b": 0.25})


def test_features_never_look_past_the_origin():
    panel = build_panel(synthetic_rows())
    origin = 300
    before, _, _, _ = feature_rows(panel, precompute(panel), ShopCalendar(), np.array([origin]))
    future = panel.units.copy()
    future[origin + 1:] = 999.0  # rewrite the future
    panel = replace(panel, units=future)
    after, _, _, _ = feature_rows(panel, precompute(panel), ShopCalendar(), np.array([origin]))
    assert before.equals(after)
    assert all(seasonal_index(origin, h) <= origin for h in range(1, 15))
    assert seasonal_index(origin, 1) == origin - 6 and seasonal_index(origin, 7) == origin


def test_kazakhstan_holidays_are_built_in():
    assert kz_holiday(date(2025, 12, 16)) and kz_holiday(date(2025, 3, 22))
    assert not kz_holiday(date(2025, 12, 17))


def test_gate_needs_mase_below_one_and_both_baselines():
    def m(xgb, naive, seasonal):
        return {"groups": {"xgboost": {"mase": xgb}, "naive": {"mase": naive},
                           "seasonal_naive": {"mase": seasonal}}}

    assert passes(m(0.8, 0.9, 1.0))
    assert not passes(m(1.05, 1.2, 1.3))
    assert not passes(m(0.8, 0.7, 1.0))


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    root = tmp_path_factory.mktemp("models")
    business = uuid4()
    rows = synthetic_rows()
    path, manifest = train(business, rows, ShopCalendar(), root, dataset_version="synthetic")
    return SimpleNamespace(root=root, business=business, rows=rows, path=path, manifest=manifest)


def test_backtest_beats_baselines_on_a_seasonal_series(trained):
    metrics = trained.manifest["backtest"]["metrics"]
    assert trained.manifest["status"] == "VALIDATED"
    assert metrics["total"]["xgboost"]["mase"] < 1
    assert metrics["groups"]["xgboost"]["mase"] < metrics["groups"]["seasonal_naive"]["mase"]
    assert artifacts.latest_validated(trained.root, trained.business).path == trained.path


def service_for(trained, rows=None):
    rows = trained.rows if rows is None else rows

    def history(business_id, first, last):
        assert business_id == trained.business
        return [r for r in rows if first <= r["day"] <= last]

    return ArtifactForecastService(history, trained.root)


def request(**overrides):
    last = START + timedelta(days=DAYS - 1)
    values = {
        "as_of": datetime(last.year, last.month, last.day, 12, tzinfo=UTC) + timedelta(days=1),
        "horizon": 14, "granularity": "DAY", "target_definition": "CONFIRMED_ORDER_UNITS",
    }
    values.update(overrides)
    return ForecastSalesInput(**values)


def context(business):
    return SimpleNamespace(business_id=business)


def test_forecast_for_the_whole_shop_and_one_size(trained):
    service = service_for(trained)
    shop = service.forecast(context(trained.business), request())
    assert shop["is_actual"] is False and len(shop["series"]) == 14
    assert all(p["low"] <= p["predicted"] <= p["high"] for p in shop["series"])
    assert shop["model"]["backtest_mase"] < 1
    weekend = [p["predicted"] for p in shop["series"]
               if date.fromisoformat(p["date"]).weekday() >= 5]
    weekday = [p["predicted"] for p in shop["series"]
               if date.fromisoformat(p["date"]).weekday() < 5]
    assert np.mean(weekend) > np.mean(weekday)  # the weekly pattern is learned


def test_forecast_for_one_size_uses_its_share_and_price(trained):
    service = service_for(trained)
    runner_40, runner_42 = UUID(int=1), UUID(int=2)
    small = service.forecast(context(trained.business), request(product_id=runner_40))
    large = service.forecast(context(trained.business), request(product_id=runner_42))
    value = service.forecast(
        context(trained.business),
        request(product_id=runner_40, target_definition="CONFIRMED_ORDER_VALUE"),
    )
    assert small["product_group"] == "Runner Black"
    assert small["total"]["predicted"] > large["total"]["predicted"]  # 60% vs 40% of sales
    assert value["unit"] == "KZT"
    assert value["total"]["predicted"] == pytest.approx(
        small["total"]["predicted"] * 10_000, rel=1e-3
    )


def test_unknown_product_is_not_forecast(trained):
    with pytest.raises(DomainFailure) as failure:
        service_for(trained).forecast(context(trained.business), request(product_id=uuid4()))
    assert failure.value.detail == "NO_SALES_HISTORY_FOR_PRODUCT"


def test_weekly_steps_sum_the_days(trained):
    weekly = service_for(trained).forecast(
        context(trained.business), request(horizon=2, granularity="WEEK")
    )
    daily = service_for(trained).forecast(context(trained.business), request())
    assert len(weekly["series"]) == 2
    assert weekly["total"]["predicted"] == pytest.approx(daily["total"]["predicted"], abs=0.05)


@pytest.mark.parametrize(
    ("overrides", "code", "detail"),
    [
        ({"horizon": 15}, ErrorCode.VALIDATION_ERROR, "HORIZON_NOT_SUPPORTED"),
        ({"horizon": 1, "granularity": "MONTH"}, ErrorCode.VALIDATION_ERROR, "HORIZON_NOT_SUPPORTED"),
        ({"as_of": datetime(2025, 3, 25, tzinfo=UTC)}, ErrorCode.DEPENDENCY_UNAVAILABLE,
         "SALES_HISTORY_STALE"),
    ],
)
def test_refuses_what_it_cannot_forecast(trained, overrides, code, detail):
    with pytest.raises(DomainFailure) as failure:
        service_for(trained).forecast(context(trained.business), request(**overrides))
    assert (failure.value.code, failure.value.detail) == (code, detail)


def test_no_validated_model_means_model_not_ready(trained, tmp_path):
    service = ArtifactForecastService(lambda *_: trained.rows, tmp_path)
    with pytest.raises(DomainFailure) as failure:
        service.forecast(context(trained.business), request())
    assert failure.value.detail == "MODEL_NOT_READY"
