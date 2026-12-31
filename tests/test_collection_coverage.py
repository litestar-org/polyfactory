"""``coverage`` gives every value of a collection, as the class it is annotated with."""

from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import Iterator, Mapping
from dataclasses import make_dataclass
from typing import Any, Generic, Literal, Optional, TypeVar, Union, get_origin

import pytest

from polyfactory.factories import DataclassFactory

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


class CustomFrozenSet(frozenset[T], Generic[T]): ...


class ReadOnlyMapping(Mapping[K, V]):
    def __init__(self, items: Any) -> None:
        self.items_: dict[K, V] = dict(items)

    def __getitem__(self, key: K) -> V:
        return self.items_[key]

    def __iter__(self) -> Iterator[K]:
        return iter(self.items_)

    def __len__(self) -> int:
        return len(self.items_)


def cover_values(annotation: Any) -> list[Any]:
    model = make_dataclass("Model", [("value", annotation)])
    instances: list[Any] = list(DataclassFactory.create_factory(model).coverage())
    return [instance.value for instance in instances]


@pytest.mark.parametrize(
    "annotation",
    (
        deque[int],
        OrderedDict[str, int],
        defaultdict[str, int],
        CustomFrozenSet[int],
        ReadOnlyMapping[str, int],
    ),
)
def test_collection_keeps_its_type(annotation: Any) -> None:
    (value,) = cover_values(annotation)

    assert type(value) is get_origin(annotation)
    assert len(value) == 1


def test_counter() -> None:
    # Its only type argument is the type of its keys, so there are no counts to give them.
    assert cover_values(Counter[Literal[1, 2]]) == [Counter()]


def test_nested_collections() -> None:
    values = cover_values(OrderedDict[str, deque[Literal[1, 2]]])

    assert [type(value) for value in values] == [OrderedDict, OrderedDict]
    assert [list(value.values()) for value in values] == [[deque([1])], [deque([2])]]


@pytest.mark.parametrize(
    "annotation, expected",
    (
        (Optional[tuple[Literal[1, 2, 3]]], [(1,), (2,), (3,), None]),
        (Union[Literal["a", "b"], tuple[Literal[1, 2, 3]]], ["a", "b", (1,), (2,), (3,)]),
        (Union[list[Literal[1, 2]], list[Literal["a", "b"]]], [[1], [2], ["a"], ["b"]]),
        (tuple[Union[tuple[Literal[1, 2]], Literal["a"]]], [((1,),), ((2,),), ("a",)]),
    ),
)
def test_collection_in_union(annotation: Any, expected: list[Any]) -> None:
    assert cover_values(annotation) == expected
