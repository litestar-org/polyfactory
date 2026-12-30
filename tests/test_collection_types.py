"""Collections are built as the class they are annotated with."""

from collections import deque
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, make_dataclass
from typing import Annotated, Any, Generic, Literal, TypeVar, cast, get_origin

import pytest
from annotated_types import Len

from polyfactory.factories import DataclassFactory

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


@dataclass
class Item:
    x: int


@dataclass
class Node:
    value: int
    children: "list[Node]"
    limited_children: "Annotated[list[Node], Len(1)]"


class DictWithDefaults(dict[K, V], Generic[K, V]):
    def __init__(self) -> None:
        super().__init__()
        self.update(cast("Any", {"version": 1}))


class Pair(list[Any], Generic[K, V]): ...


class CustomFrozenSet(frozenset[T], Generic[T]): ...


class ReadOnlyMapping(Mapping[K, V]):
    def __init__(self, items: Mapping[K, V]) -> None:
        self.items_ = dict(items)

    def __getitem__(self, key: K) -> V:
        return self.items_[key]

    def __iter__(self) -> Iterator[K]:
        return iter(self.items_)

    def __len__(self) -> int:
        return len(self.items_)


def build_value(annotation: Any, **config: Any) -> Any:
    model = make_dataclass("Model", [("value", annotation)])
    return DataclassFactory.create_factory(model, **config).build().value


@pytest.mark.parametrize(
    "annotation, length",
    ((DictWithDefaults[str, int], 2), (Pair[int, str], 2), (CustomFrozenSet[int], 1), (ReadOnlyMapping[str, int], 1)),
)
def test_custom_collection_keeps_its_type(annotation: Any, length: int) -> None:
    value = build_value(annotation)

    assert type(value) is get_origin(annotation)
    assert len(value) == length


@pytest.mark.parametrize("annotation", (list[Item], Annotated[list[Item], Len(2, 2)]))
@pytest.mark.parametrize("randomize", (True, False))
def test_build_parameters_for_each_item(annotation: Any, randomize: bool) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", annotation)])
        __randomize_collection_length__ = randomize

    assert Factory.build(value=[{"x": -1}, {"x": -2}]).value == [Item(-1), Item(-2)]


def test_coverage_of_read_only_mapping() -> None:
    model = make_dataclass("Model", [("value", ReadOnlyMapping[Literal["a", "b"], Literal[1, 2]])])

    values: list[Any] = list(DataclassFactory.create_factory(model).coverage())

    assert [dict(value.value) for value in values] == [{"a": 1}, {"b": 2}]


@pytest.mark.parametrize(
    "annotation, type_, length",
    ((list[Item], list, 3), (deque[Item], deque, 3), (tuple[Item, ...], tuple, 3), (tuple[Item], tuple, 1)),
)
def test_collection_of_models(annotation: Any, type_: Any, length: int) -> None:
    value = build_value(
        annotation,
        __randomize_collection_length__=True,
        __min_collection_length__=3,
        __max_collection_length__=3,
    )

    assert type(value) is type_
    assert len(value) == length
    assert all(isinstance(item, Item) for item in value)


@pytest.mark.parametrize("annotation, type_", ((list[Item], list), (deque[Item], deque), (tuple[Item], tuple)))
def test_build_parameters_keep_collection_type(annotation: Any, type_: Any) -> None:
    model = make_dataclass("Model", [("value", annotation)])

    assert DataclassFactory.create_factory(model).build(value=[{"x": -1}]).value == type_([Item(-1)])


@pytest.mark.parametrize("field_name", ("children", "limited_children"))
def test_build_parameters_for_recursive_model(field_name: str) -> None:
    result = DataclassFactory.create_factory(Node).build(**{field_name: [{"value": -1}]})

    assert [child.value for child in getattr(result, field_name)] == [-1]
