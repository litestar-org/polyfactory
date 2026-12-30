"""Where ``Annotated`` constraints apply: through optionals, unions, aliases, NewTypes and collections.

Each case constrains an ``int`` to 100-105 and checks every generated ``int`` respects it, in ``build`` and in
``coverage``.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Iterator
from dataclasses import make_dataclass
from typing import Annotated, Any, Callable, NewType, Optional, Union

import pytest
from annotated_types import Ge, Le
from typing_extensions import TypeAliasType

from pydantic import create_model

from polyfactory.factories import DataclassFactory
from polyfactory.factories.base import BaseFactory
from polyfactory.factories.pydantic_factory import ModelFactory
from tests.test_pydantic_factory import IS_PYDANTIC_V1

ConstrainedInt = Annotated[int, Ge(100), Le(105)]
ConstrainedAlias = TypeAliasType("ConstrainedAlias", ConstrainedInt)
ConstrainedNewType = NewType("ConstrainedNewType", ConstrainedInt)
# A type with a dict as its metadata can't be hashed.
UnhashableInt = Annotated[int, {"ge": 100, "le": 105}]


def _collect_ints(values: Iterable[Any]) -> Iterator[int]:
    """Yield the ints among ``values``, including those in lists and the values of dicts."""
    for value in values:
        if isinstance(value, list):
            yield from _collect_ints(value)
        elif isinstance(value, dict):
            yield from _collect_ints(value.values())
        elif isinstance(value, int):
            yield value


def _dataclass_factory(annotation: Any) -> type[BaseFactory[Any]]:
    return DataclassFactory.create_factory(make_dataclass("Model", [("value", annotation)]))


def _pydantic_factory(annotation: Any) -> type[BaseFactory[Any]]:
    return ModelFactory.create_factory(create_model("Model", value=(annotation, ...)))


@pytest.mark.parametrize(
    "create_factory",
    (
        pytest.param(_dataclass_factory, id="dataclass"),
        pytest.param(
            _pydantic_factory,
            id="pydantic",
            marks=pytest.mark.skipif(IS_PYDANTIC_V1, reason="pydantic v1 builds fields from ModelField"),
        ),
    ),
)
@pytest.mark.parametrize(
    "annotation",
    (
        pytest.param(ConstrainedInt, id="annotated"),
        pytest.param(Optional[ConstrainedInt], id="optional_annotated"),
        pytest.param(Annotated[Optional[int], Ge(100), Le(105)], id="annotated_optional"),
        pytest.param(Union[ConstrainedInt, str], id="union_with_annotated_member"),
        pytest.param(ConstrainedAlias, id="type_alias"),
        pytest.param(ConstrainedNewType, id="new_type"),
        pytest.param(list[ConstrainedInt], id="list_items"),
        pytest.param(Optional[list[ConstrainedInt]], id="optional_list_items"),
        pytest.param(list[UnhashableInt], id="unhashable_list_items"),
        pytest.param(dict[str, UnhashableInt], id="unhashable_dict_values"),
        pytest.param(list[dict[str, UnhashableInt]], id="unhashable_nested"),
        pytest.param(Annotated[list[UnhashableInt], {"min_length": 1}], id="unhashable_constrained_list"),
        pytest.param(Annotated[dict[str, UnhashableInt], {"min_length": 1}], id="unhashable_constrained_dict"),
    ),
)
def test_constraint_placement(create_factory: Callable[[Any], type[BaseFactory[Any]]], annotation: Any) -> None:
    factory = create_factory(annotation)

    built = list(_collect_ints(factory.build().value for _ in range(100)))
    assert built
    assert all(100 <= value <= 105 for value in built)

    covered = list(_collect_ints(instance.value for instance in factory.coverage()))
    assert covered
    assert all(100 <= value <= 105 for value in covered)


def test_constraints_on_union_apply_to_each_member() -> None:
    factory = _dataclass_factory(Annotated[Union[int, str], Ge(100), Le(105)])

    assert all(100 <= value <= 105 for value in _collect_ints(factory.build().value for _ in range(100)))


@pytest.mark.skipif(sys.version_info < (3, 11), reason="typing can't create a union of types that can't be hashed")
def test_unhashable_union_members() -> None:
    factory = _dataclass_factory(Union[UnhashableInt, Annotated[list[UnhashableInt], {"min_length": 2}]])

    for instance in [*(factory.build() for _ in range(100)), *factory.coverage()]:
        assert isinstance(instance.value, int) or len(instance.value) >= 2
        assert all(100 <= value <= 105 for value in _collect_ints([instance.value]))
