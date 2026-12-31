from __future__ import annotations

import datetime as dt  # Keep the real class available if the module's datetime is patched.
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faker import Faker


def handle_constrained_date(
    faker: Faker,
    ge: date | None = None,
    gt: date | None = None,
    le: date | None = None,
    lt: date | None = None,
    tz: tzinfo | bool | None = timezone.utc,
) -> date:
    """Generates a date value fulfilling the expected constraints.

    :param faker: An instance of faker.
    :param lt: Less than value.
    :param le: Less than or equal value.
    :param gt: Greater than value.
    :param ge: Greater than or equal value.
    :param tz: A timezone. When a boolean is passed (as used by ``msgspec.Meta``),
        ``True`` maps to ``timezone.utc`` (timezone-aware) and ``False`` maps to
        ``None`` (timezone-naive), matching the semantics of ``msgspec.Meta(tz=...)``.

    :returns: A date instance.
    """
    if isinstance(tz, bool):
        tz = timezone.utc if tz else None

    start_date = datetime.now(tz=tz).date() - timedelta(days=100)
    if ge:
        start_date = ge
    elif gt:
        start_date = gt + timedelta(days=1)

    end_date = datetime.now(tz=tz).date() + timedelta(days=100)
    if le:
        end_date = le
    elif lt:
        end_date = lt - timedelta(days=1)

    return faker.date_between(start_date=start_date, end_date=end_date)


def _resolve_datetime_tz(
    tz: tzinfo | bool | None,
    bounds: tuple[date | datetime | None, ...],
) -> tzinfo | None:
    if isinstance(tz, bool):
        return timezone.utc if tz else None
    if tz is not None:
        return tz
    for bound in bounds:
        if isinstance(bound, dt.datetime) and bound.tzinfo is not None:
            return bound.tzinfo
    return None


def _coerce_datetime(value: date | datetime, tz: tzinfo | None) -> datetime:
    if not isinstance(value, dt.datetime):
        return dt.datetime(value.year, value.month, value.day, tzinfo=tz)
    if tz is None:
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if value.tzinfo is None:
        return value.replace(tzinfo=tz)
    return value.astimezone(tz)


def handle_constrained_datetime(
    faker: Faker,
    ge: date | datetime | None = None,
    gt: date | datetime | None = None,
    le: date | datetime | None = None,
    lt: date | datetime | None = None,
    tz: tzinfo | bool | None = None,
) -> datetime:
    """Generates a datetime value fulfilling the expected constraints.

    :param faker: An instance of faker.
    :param lt: Less than value.
    :param le: Less than or equal value.
    :param gt: Greater than value.
    :param ge: Greater than or equal value.
    :param tz: A timezone. When a boolean is passed (as used by ``msgspec.Meta``),
        ``True`` maps to ``timezone.utc`` (timezone-aware) and ``False`` maps to
        ``None`` (timezone-naive), matching the semantics of ``msgspec.Meta(tz=...)``.
        When omitted, the timezone is inferred from timezone-aware bounds. If no
        bound is timezone-aware, the generated datetime is naive.

    :returns: A datetime instance.
    """
    effective_tz = _resolve_datetime_tz(tz, (ge, gt, le, lt))
    now = datetime.now(tz=effective_tz)

    lower_bounds: list[datetime] = []
    if ge is not None:
        lower_bounds.append(_coerce_datetime(ge, effective_tz))
    if gt is not None:
        lower_bounds.append(_coerce_datetime(gt, effective_tz) + timedelta(microseconds=1))

    upper_bounds: list[datetime] = []
    if le is not None:
        upper_bounds.append(_coerce_datetime(le, effective_tz))
    if lt is not None:
        upper_bounds.append(_coerce_datetime(lt, effective_tz) - timedelta(microseconds=1))

    start = max(lower_bounds) if lower_bounds else now - timedelta(days=100)
    end = min(upper_bounds) if upper_bounds else now + timedelta(days=100)

    if start > end:
        if lower_bounds and not upper_bounds:
            end = start + timedelta(days=100)
        elif upper_bounds and not lower_bounds:
            start = end - timedelta(days=100)
        else:
            msg = "empty range for constrained datetime generation"
            raise ValueError(msg)

    value = faker.date_time_between(start_date=start, end_date=end, tzinfo=effective_tz)

    # Faker truncates datetime bounds to whole seconds, so enforce exact boundaries.
    return min(max(value, start), end)
