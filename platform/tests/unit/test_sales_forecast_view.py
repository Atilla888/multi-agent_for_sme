"""The owner's forecast screen: starts the day after the sales history ends."""

from contextlib import contextmanager
from datetime import date, timedelta
from uuid import uuid4

import pytest

from platform_backend.application.queries import QueryService
from platform_backend.domain.context import PrincipalContext, PrincipalKind, StaffRole
from platform_backend.domain.errors import DomainFailure

BUSINESS = uuid4()
OWNER = uuid4()
LAST = date(2025, 12, 30)


class FakeRepository:
    business_id = BUSINESS

    def __init__(self, last):
        self.last = last

    def get_membership_role(self, user_id):
        return "OWNER" if user_id == OWNER else None

    def last_confirmed_sale_day(self):
        return self.last

    def forecast_sales_rows(self, first, last):
        return [
            {"day": LAST, "quantity": 3, "value": 300},
            {"day": LAST, "quantity": 2, "value": 200},
            {"day": LAST - timedelta(1), "quantity": 7, "value": 700},
        ]


class FakeDatabase:
    def __init__(self, last=LAST):
        self.last = last

    @contextmanager
    def transaction(self, business_id):
        yield FakeRepository(self.last)


class FakeForecast:
    def __init__(self):
        self.requests = []

    def forecast(self, context, request):
        self.requests.append(request)
        return {"series": [], "history_through": LAST.isoformat()}


def _owner(role=StaffRole.OWNER, subject=OWNER):
    return PrincipalContext(PrincipalKind.USER, subject, BUSINESS, role)


def test_forecast_starts_after_the_history_and_carries_the_chart_history():
    model = FakeForecast()
    result = QueryService(FakeDatabase(), forecast=model).sales_forecast(
        _owner(), 14, "CONFIRMED_ORDER_UNITS"
    )
    request = model.requests[0]
    # Midnight of 31.12.2025 in Almaty, so the model's origin day is the last sale day.
    assert request.as_of.isoformat() == "2025-12-30T19:00:00+00:00"
    assert request.horizon == 14 and request.granularity == "DAY"
    assert len(result["history"]) == 60
    assert result["history"][-1] == {"date": "2025-12-30", "actual": 5.0}
    assert result["history"][-2] == {"date": "2025-12-29", "actual": 7.0}


def test_forecast_value_history_uses_value():
    result = QueryService(FakeDatabase(), forecast=FakeForecast()).sales_forecast(
        _owner(), 7, "CONFIRMED_ORDER_VALUE"
    )
    assert result["history"][-1]["actual"] == 500.0


@pytest.mark.parametrize(
    ("principal", "horizon"),
    [
        (_owner(StaffRole.OPERATOR), 14),  # not the owner
        (_owner(subject=uuid4()), 14),  # not a member
        (_owner(), 15),  # beyond the model's horizon
    ],
)
def test_forecast_is_owner_only_and_bounded(principal, horizon):
    with pytest.raises(DomainFailure):
        QueryService(FakeDatabase(), forecast=FakeForecast()).sales_forecast(
            principal, horizon, "CONFIRMED_ORDER_UNITS"
        )


def test_no_history_is_reported_not_guessed():
    with pytest.raises(DomainFailure) as failure:
        QueryService(FakeDatabase(last=None), forecast=FakeForecast()).sales_forecast(
            _owner(), 14, "CONFIRMED_ORDER_UNITS"
        )
    assert failure.value.detail == "NO_SALES_HISTORY"
