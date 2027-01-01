from dataclasses import make_dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Annotated, Any, Optional
from unittest.mock import patch

import pytest
from annotated_types import Interval
from faker import Faker
from hypothesis import given
from hypothesis.strategies import dates, timezones

from pydantic import BaseModel, condate

from polyfactory.factories import DataclassFactory
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.value_generators.constrained_dates import handle_constrained_date


@given(
    dates(max_value=date.today() - timedelta(days=3)),
    dates(min_value=date.today()),
)
@pytest.mark.parametrize(("start", "end"), (("ge", "le"), ("gt", "lt"), ("ge", "lt"), ("gt", "le")))
def test_handle_constrained_date(
    start: Optional[str],
    end: Optional[str],
    start_date: date,
    end_date: date,
) -> None:
    if start_date != end_date:
        kwargs: dict[str, date] = {}
        if start:
            kwargs[start] = start_date
        if end:
            kwargs[end] = end_date

        class MyModel(BaseModel):
            value: condate(**kwargs)  # type: ignore[valid-type]

        class MyFactory(ModelFactory):
            __model__ = MyModel

        result = MyFactory.build()

        assert result.value


@given(tz=timezones())
def test_handle_constrained_date_tz(tz: tzinfo) -> None:
    faker = Faker()

    # Create a fixed UTC time close to midnight (23:00) so that positive timezone offsets shift the date to tomorrow.
    fixed_utc_now = datetime(2020, 1, 1, 23, 0, 0, tzinfo=timezone.utc)

    def mock_now(tz: Optional[tzinfo] = None) -> datetime:
        if tz is not None:
            return fixed_utc_now.astimezone(tz)
        return fixed_utc_now

    with patch("polyfactory.value_generators.constrained_dates.datetime") as mock_datetime:
        mock_datetime.now.side_effect = mock_now

        expected_start = fixed_utc_now.astimezone(tz).date() - timedelta(days=100)
        expected_end = fixed_utc_now.astimezone(tz).date() + timedelta(days=100)

        faker.seed_instance(1)
        result = handle_constrained_date(faker=faker, tz=tz)

    faker.seed_instance(1)
    assert result == faker.date_between(start_date=expected_start, end_date=expected_end)


@pytest.mark.parametrize(
    "constraints, start, end",
    (
        ({"ge": date(2100, 1, 1)}, date(2100, 1, 1), date(2100, 4, 11)),
        ({"gt": date(2100, 1, 1)}, date(2100, 1, 2), date(2100, 4, 12)),
        ({"le": date(1900, 12, 31)}, date(1900, 9, 22), date(1900, 12, 31)),
        ({"lt": date(1900, 12, 31)}, date(1900, 9, 21), date(1900, 12, 30)),
        ({"le": date.max}, date(9999, 9, 22), date.max),
        ({"ge": date.min}, date.min, date(1, 4, 11)),
        ({"ge": date(2020, 1, 1), "gt": date(2020, 1, 4), "le": date(2020, 1, 5)}, date(2020, 1, 5), date(2020, 1, 5)),
        ({"ge": date(2020, 1, 1), "le": date(2020, 1, 5), "lt": date(2020, 1, 2)}, date(2020, 1, 1), date(2020, 1, 1)),
    ),
)
def test_range_of_constrained_date(constraints: dict[str, date], start: date, end: date) -> None:
    model: type[Any] = make_dataclass("Model", [("value", Annotated[date, Interval(**constraints)])])
    factory = DataclassFactory.create_factory(model)

    values = [factory.build().value for _ in range(50)]

    assert min(values) >= start
    assert max(values) <= end


@pytest.mark.parametrize("constraint", ("ge", "le"))
def test_constrained_date_does_not_depend_on_today(constraint: str) -> None:
    class MyModel(BaseModel):
        value: condate(**{constraint: date(2020, 1, 1)})  # type: ignore

    factory = ModelFactory.create_factory(MyModel)
    factory.seed_random(1)
    expected = factory.build()

    class Later(datetime):
        @classmethod
        def now(cls, tz: Optional[tzinfo] = None) -> "Later":
            return cls(2050, 1, 1, tzinfo=tz)

    with patch("polyfactory.value_generators.constrained_dates.datetime", Later):
        factory.seed_random(1)
        assert factory.build() == expected
