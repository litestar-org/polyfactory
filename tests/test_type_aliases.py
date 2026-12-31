from collections.abc import Mapping
from dataclasses import dataclass, make_dataclass
from types import ModuleType
from typing import Any, Callable, Optional, Union

import pytest
from typing_extensions import TypeAliasType

from polyfactory.factories import DataclassFactory
from tests.test_recursive_models import requires_recursive_aliases


def build_values(annotation: Any, count: int) -> list[Any]:
    factory: Any = DataclassFactory.create_factory(make_dataclass("Model", [("value", annotation)]))
    factory.seed_random(1)
    return [factory.build().value for _ in range(count)]


def test_union_alias_in_union_has_same_odds() -> None:
    alias = TypeAliasType("alias", Optional[int])

    assert build_values(Union[alias, str], 20) == build_values(Union[int, None, str], 20)


NESTED_ALIASES = """
from __future__ import annotations
from dataclasses import dataclass
from typing import Annotated, Optional, Union
from annotated_types import Len

type Expression = Add | Literal

@dataclass
class Literal:
    value: int

@dataclass
class Add:
    many: list[Expression]
    named: dict[str, Expression]
    pair: tuple[Expression, Expression]
    not_empty: Annotated[list[Expression], Len(1, 2)]

type InOptional = int | list[Optional[InOptional]]
type InUnion = int | tuple[Union[InUnion, str], int]
type InPipe = int | dict[str, InPipe | None]

type Number = int | tuple[str, Sum]
type Product = Number | tuple[str, Product, Number] | tuple[str, Sum, Sum]
type Sum = Product | tuple[str, Sum, Product] | tuple[str, Product, Product]
"""


@requires_recursive_aliases
def test_alias_is_used_again_inside_model(create_module: Callable[[str], ModuleType]) -> None:
    module = create_module(NESTED_ALIASES)

    results = [value for value in build_values(module.Expression, 20) if isinstance(value, module.Add)]

    assert results
    for result in results:
        for values in (result.many, result.named.values(), result.pair, result.not_empty):
            assert {type(value) for value in values} == {module.Literal}


@requires_recursive_aliases
def test_aliases_that_use_each_other(create_module: Callable[[str], ModuleType]) -> None:
    values = build_values(create_module(NESTED_ALIASES).Sum, 50)

    assert {type(value) for value in values} == {int, tuple}


@requires_recursive_aliases
@pytest.mark.parametrize("name", ["InOptional", "InUnion", "InPipe", "Sum"])
def test_coverage_of_alias_inside_union_in_itself(create_module: Callable[[str], ModuleType], name: str) -> None:
    module = create_module(NESTED_ALIASES)
    factory: Any = DataclassFactory.create_factory(make_dataclass("Model", [("value", getattr(module, name))]))

    values = [result.value for result in factory.coverage()]

    assert int in {type(value) for value in values}


@dataclass
class Item:
    value: int


def test_alias_of_model_in_list_accepts_values() -> None:
    alias = TypeAliasType("alias", Item)
    factory: Any = DataclassFactory.create_factory(make_dataclass("Model", [("items", list[alias])]))

    assert factory.build(items=[{"value": 1}, {"value": 2}]).items == [Item(1), Item(2)]


def test_provider_is_used_for_type_with_alias_inside() -> None:
    alias = TypeAliasType("alias", int)

    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", list[alias])])

        @classmethod
        def get_provider_map(cls) -> Mapping[Any, Callable[[], Any]]:  # type: ignore[override]
            return {**super().get_provider_map(), list[int]: lambda: [1, 2, 3]}

    assert Factory.build().value == [1, 2, 3]


@dataclass
class Node:
    callback: Optional[Callable[[int], int]]
    types: "list[type[Node]]"


class NodeFactory(DataclassFactory[Node]):
    @classmethod
    def get_provider_map(cls) -> Mapping[Any, Callable[[], Any]]:  # type: ignore[override]
        return {**super().get_provider_map(), Callable[[int], int]: lambda: abs, type[Node]: lambda: Node}


def test_type_that_only_mentions_model_is_built() -> None:
    results = [NodeFactory.build() for _ in range(20)]

    assert {result.callback for result in results} == {abs, None}
    assert all(result.types == [Node] for result in results)
