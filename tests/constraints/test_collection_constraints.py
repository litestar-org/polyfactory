from typing import Any

import pytest
from hypothesis import given
from hypothesis.strategies import integers

from polyfactory.exceptions import ParameterException
from polyfactory.factories.pydantic_factory import ModelFactory, PydanticFieldMeta
from polyfactory.value_generators.constrained_collections import handle_constrained_collection

all_collection_types = pytest.mark.parametrize("collection_type", (list, set, frozenset))
item_counts = integers(min_value=0, max_value=10)


def build_collection(collection_type: Any, item_type: Any = str, **constraints: Any) -> Any:
    return handle_constrained_collection(
        collection_type=collection_type,
        factory=ModelFactory,
        field_meta=PydanticFieldMeta.from_type(item_type, name="test"),
        item_type=item_type,
        **constraints,
    )


@all_collection_types
@given(min_items=item_counts, max_items=item_counts)
def test_min_items_and_max_items(collection_type: Any, min_items: int, max_items: int) -> None:
    if min_items > max_items:
        with pytest.raises(ParameterException):
            build_collection(collection_type, min_items=min_items, max_items=max_items)
        return

    result = build_collection(collection_type, min_items=min_items, max_items=max_items)

    assert type(result) is collection_type
    assert min_items <= len(result) <= max_items
    assert all(isinstance(item, str) for item in result)


@all_collection_types
@given(max_items=item_counts)
def test_max_items(collection_type: Any, max_items: int) -> None:
    assert len(build_collection(collection_type, max_items=max_items)) <= max_items


@all_collection_types
@given(min_items=item_counts)
def test_min_items(collection_type: Any, min_items: int) -> None:
    assert len(build_collection(collection_type, min_items=min_items)) >= min_items


@all_collection_types
@pytest.mark.parametrize("item_type", tuple(ModelFactory.get_provider_map()))
def test_item_types(collection_type: Any, item_type: Any) -> None:
    [item] = build_collection(list, item_type, min_items=1)
    if collection_type is not list and type(item).__hash__ is None:
        with pytest.raises(ParameterException, match="unhashable"):
            build_collection(collection_type, item_type, min_items=1)
        return

    result = build_collection(collection_type, item_type, min_items=1)

    assert type(result) is collection_type
    assert len(result) == 1


def test_unique_items() -> None:
    result = build_collection(list, bool, unique_items=True, min_items=2, max_items=2)

    assert sorted(result) == [False, True]
