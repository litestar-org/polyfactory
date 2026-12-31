from datetime import datetime, timedelta, timezone, tzinfo
from typing import Annotated, Optional, cast
from unittest.mock import patch

import pytest
from faker import Faker
from hypothesis import given
from hypothesis.strategies import datetimes, timezones

import pydantic

from polyfactory.factories.base import BaseFactory
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.field_meta import Constraints, FieldMeta
from polyfactory.value_generators.constrained_dates import handle_constrained_datetime


@given(
    datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2000, 1, 1, 12)),
    datetimes(min_value=datetime(2000, 1, 1, 12), max_value=datetime(2001, 1, 1)),
)
@pytest.mark.parametrize(("start", "end"), (("ge", "le"), ("gt", "lt"), ("ge", "lt"), ("gt", "le")))
def test_handle_constrained_datetime(
    start: Optional[str],
    end: Optional[str],
    start_date: datetime,
    end_date: datetime,
) -> None:
    if start_date != end_date:
        kwargs: dict[str, datetime] = {}
        if start:
            kwargs[start] = start_date
        if end:
            kwargs[end] = end_date

        field_meta = FieldMeta.from_type(
            annotation=datetime,
            name="value",
            constraints=cast(Constraints, kwargs),
        )
        result = BaseFactory.get_field_value(field_meta)

        assert type(result) is datetime
        assert result.tzinfo is None
        if start == "ge":
            assert result >= start_date
        else:
            assert result > start_date
        if end == "le":
            assert result <= end_date
        else:
            assert result < end_date


@given(tz=timezones())
def test_handle_constrained_datetime_tz(tz: tzinfo) -> None:
    faker = Faker()

    fixed_utc_now = datetime(2020, 1, 1, 23, 0, 0, tzinfo=timezone.utc)

    def mock_now(tz: Optional[tzinfo] = None) -> datetime:
        if tz is not None:
            return fixed_utc_now.astimezone(tz)
        return fixed_utc_now

    with patch("polyfactory.value_generators.constrained_dates.datetime") as mock_datetime:
        mock_datetime.now.side_effect = mock_now

        expected_start = fixed_utc_now.astimezone(tz) - timedelta(days=100)
        expected_end = fixed_utc_now.astimezone(tz) + timedelta(days=100)

        result_end = handle_constrained_datetime(faker=faker, tz=tz, ge=expected_end)
        assert result_end == expected_end
        assert result_end.tzinfo == tz

        result_start = handle_constrained_datetime(faker=faker, tz=tz, le=expected_start)
        assert result_start == expected_start
        assert result_start.tzinfo == tz


def test_handle_constrained_datetime_infers_timezone_from_bounds() -> None:
    faker = Faker()
    tz = timezone(timedelta(hours=2))
    gt = datetime(2020, 1, 1, 12, 0, tzinfo=tz)

    result = handle_constrained_datetime(faker=faker, gt=gt)

    assert type(result) is datetime
    assert result.tzinfo == tz
    assert result > gt


@pytest.mark.parametrize(
    ("tz", "expected_tzinfo"),
    (
        (True, timezone.utc),
        (False, None),
    ),
)
def test_handle_constrained_datetime_tz_bool(tz: bool, expected_tzinfo: Optional[tzinfo]) -> None:
    result = handle_constrained_datetime(faker=Faker(), tz=tz)

    assert type(result) is datetime
    assert result.tzinfo == expected_tzinfo


@pytest.mark.parametrize("constraint", ("ge", "gt", "le", "lt"))
def test_handle_constrained_datetime_one_sided_bound_outside_default_range(constraint: str) -> None:
    faker = Faker()
    bound = datetime.now(timezone.utc) + timedelta(days=500 if constraint in ("ge", "gt") else -500)

    if constraint == "ge":
        result = handle_constrained_datetime(faker=faker, ge=bound)
        assert result >= bound
    elif constraint == "gt":
        result = handle_constrained_datetime(faker=faker, gt=bound)
        assert result > bound
    elif constraint == "le":
        result = handle_constrained_datetime(faker=faker, le=bound)
        assert result <= bound
    else:
        result = handle_constrained_datetime(faker=faker, lt=bound)
        assert result < bound

    assert type(result) is datetime
    assert result.tzinfo == timezone.utc


def test_handle_constrained_datetime_enforces_exact_microsecond_bound() -> None:
    bound = datetime(2020, 1, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)

    result = handle_constrained_datetime(faker=Faker(), ge=bound, le=bound)

    assert type(result) is datetime
    assert result == bound


@pytest.mark.skipif(pydantic.VERSION.startswith("1"), reason="BeforeValidator is only available in pydantic v2")
def test_annotated_datetime_uses_before_validator_with_datetime() -> None:
    from pydantic import BaseModel, BeforeValidator, Field  # noqa: PLC0415

    validated_types: list[type] = []

    def validate_datetime(value: datetime) -> datetime:
        validated_types.append(type(value))
        assert value.tzinfo == timezone.utc
        return value

    ValidatedDatetime = Annotated[datetime, BeforeValidator(validate_datetime)]

    class MyModel(BaseModel):
        dt: ValidatedDatetime = Field(gt=datetime(2022, 1, 1, tzinfo=timezone.utc))

    class MyModelFactory(ModelFactory[MyModel]):
        pass

    result = MyModelFactory.build()

    assert validated_types == [datetime]
    assert type(result.dt) is datetime
    assert result.dt.tzinfo == timezone.utc
    assert result.dt > datetime(2022, 1, 1, tzinfo=timezone.utc)
