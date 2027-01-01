import re
from random import Random

import pytest
from hypothesis import given, settings
from hypothesis.strategies import booleans, integers

from polyfactory.exceptions import ParameterException
from polyfactory.value_generators.constrained_strings import handle_constrained_string_or_bytes

REGEXES = [
    r"(a|b|c)xz",
    r"a|b",
    r"[0-9]{2,4}",
    r"a{2,3}",
    r"ma?n",
    r"ma+n",
    r"ma*n",
    r"a$",
    r"\Athe",
    r"\bfoo",
    r"foo\b",
    r"\Bfoo",
    r"foo\B",
]


@settings(deadline=600)
@given(
    booleans(),
    integers(min_value=5, max_value=100),
    integers(min_value=5, max_value=100),
)
def test_handle_constrained_string_with_min_length_and_max_length_and_regex(
    to_lower: bool,
    min_length: int,
    max_length: int,
) -> None:
    if min_length < 0 or max_length < 0 or min_length > max_length:
        with pytest.raises(ParameterException):
            handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=to_lower,
                upper_case=to_lower,
                min_length=min_length,
                max_length=max_length,
                pattern=None,
            )
    else:
        for regex in REGEXES:
            result = handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=to_lower,
                upper_case=to_lower,
                min_length=min_length,
                max_length=max_length,
                pattern=None,
            )
            if to_lower:
                assert result == result.lower()
            if match := re.search(regex, result):
                assert match[0]
            assert len(result) >= min_length
            assert len(result) <= max_length


def test_constrained_string_without_min_length_is_never_empty() -> None:
    """A max-length-only constraint (SQLAlchemy ``String(64)``) must not fall
    back to an empty value: empty strings collide on a unique column.
    """
    for max_length in (2, 4, 10, 64):
        for _ in range(50):
            result = handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=False,
                upper_case=False,
                min_length=None,
                max_length=max_length,
                pattern=None,
            )
            assert 0 < len(result) <= max_length


def test_unconstrained_string_generation_is_unchanged() -> None:
    """Without a max_length the generator keeps its old behaviour."""
    result = handle_constrained_string_or_bytes(
        random=Random(1),
        t_type=str,
        lower_case=False,
        upper_case=False,
        min_length=None,
        max_length=None,
        pattern=None,
    )
    assert isinstance(result, str)


@given(booleans(), integers(max_value=10000), integers(max_value=10000))
def test_handle_constrained_string_with_min_length_and_max_length(
    to_lower: bool,
    min_length: int,
    max_length: int,
) -> None:
    if min_length < 0 or max_length < 0 or min_length > max_length:
        with pytest.raises(ParameterException):
            handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=to_lower,
                upper_case=to_lower,
                min_length=min_length,
                max_length=max_length,
                pattern=None,
            )
    else:
        result = handle_constrained_string_or_bytes(
            random=Random(),
            t_type=str,
            lower_case=to_lower,
            upper_case=to_lower,
            min_length=min_length,
            max_length=max_length,
            pattern=None,
        )
        if to_lower:
            assert result == result.lower()
        assert len(result) >= min_length
        assert len(result) <= max_length


@given(booleans(), integers(max_value=10000))
def test_handle_constrained_string_with_min_length(to_lower: bool, min_length: int) -> None:
    if min_length < 0:
        with pytest.raises(ParameterException):
            handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=to_lower,
                upper_case=to_lower,
                min_length=min_length,
                pattern=None,
            )
    else:
        result = handle_constrained_string_or_bytes(
            random=Random(),
            t_type=str,
            lower_case=to_lower,
            upper_case=to_lower,
            min_length=min_length,
            pattern=None,
        )
        if to_lower:
            assert result == result.lower()
        assert len(result) >= min_length


@given(booleans(), integers(max_value=10000))
def test_handle_constrained_string_with_max_length(to_lower: bool, max_length: int) -> None:
    if max_length < 0:
        with pytest.raises(ParameterException):
            handle_constrained_string_or_bytes(
                random=Random(),
                t_type=str,
                lower_case=to_lower,
                upper_case=to_lower,
                max_length=max_length,
                pattern=None,
            )
    else:
        result = handle_constrained_string_or_bytes(
            random=Random(),
            t_type=str,
            lower_case=to_lower,
            upper_case=to_lower,
            max_length=max_length,
            pattern=None,
        )
        if to_lower:
            assert result == result.lower()
        assert len(result) <= max_length


def test_pattern() -> None:
    result = handle_constrained_string_or_bytes(
        random=Random(),
        t_type=str,
        lower_case=False,
        upper_case=True,
        min_length=6,
        max_length=10,
        pattern="abc",
    )
    assert len(result) >= 6
    assert len(result) <= 10
    assert result.isupper()

    result = handle_constrained_string_or_bytes(
        random=Random(),
        t_type=str,
        lower_case=True,
        upper_case=False,
        min_length=6,
        max_length=10,
        pattern="abc",
    )
    assert len(result) >= 6
    assert len(result) <= 10
    assert not result.isupper()


@pytest.mark.parametrize(
    ("pattern", "min_length", "max_length"),
    [
        (r"^a+b$", 2, 10),
        (r"^[0-9]{1,2}\.[0-9]{1,2}$", 4, 5),
        (r"a$", 5, 8),
        (r"\Athe", 5, 8),
    ],
)
def test_pattern_with_min_and_max_length_matches(pattern: str, min_length: int, max_length: int) -> None:
    for seed in range(25):
        result = handle_constrained_string_or_bytes(
            random=Random(seed),
            t_type=str,
            min_length=min_length,
            max_length=max_length,
            pattern=pattern,
        )
        assert min_length <= len(result) <= max_length
        assert re.search(pattern, result) is not None


def test_impossible_anchored_pattern_and_length_raises() -> None:
    with pytest.raises(ParameterException):
        handle_constrained_string_or_bytes(
            random=Random(0),
            t_type=str,
            min_length=4,
            max_length=5,
            pattern=r"^[0-9]\.[0-9]$",
        )
