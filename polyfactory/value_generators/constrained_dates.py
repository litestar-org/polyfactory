from __future__ import annotations

from datetime import date, datetime, timezone, tzinfo
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faker import Faker

DEFAULT_RANGE_IN_DAYS = 100


def handle_constrained_date(
    faker: Faker,
    ge: date | None = None,
    gt: date | None = None,
    le: date | None = None,
    lt: date | None = None,
    tz: tzinfo | bool | None = timezone.utc,
) -> date:
    """Generates a date value fulfilling the expected constraints.

    With a bound on one side only, the date is within 100 days of it. Without any, it is within 100 days of today.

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

    # As numbers of days, so that dates and datetimes can be compared.
    lower_bounds = [bound.toordinal() + days for bound, days in ((ge, 0), (gt, 1)) if bound]
    upper_bounds = [bound.toordinal() - days for bound, days in ((le, 0), (lt, 1)) if bound]
    if not lower_bounds and not upper_bounds:
        today = datetime.now(tz=tz).toordinal()
        lower_bounds, upper_bounds = [today - DEFAULT_RANGE_IN_DAYS], [today + DEFAULT_RANGE_IN_DAYS]

    start = max(lower_bounds) if lower_bounds else min(upper_bounds) - DEFAULT_RANGE_IN_DAYS
    end = min(upper_bounds) if upper_bounds else start + DEFAULT_RANGE_IN_DAYS
    return faker.date_between(
        # Faker can fail for the first and last dates that Python supports.
        start_date=date.fromordinal(max(start, date.min.toordinal() + 1)),
        end_date=date.fromordinal(min(end, date.max.toordinal() - 1)),
    )
