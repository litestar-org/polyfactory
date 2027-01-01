"""Collections are built as the class they are annotated with."""

from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import Iterator, Mapping, MutableMapping, MutableSequence, Sequence
from dataclasses import dataclass, make_dataclass
from types import MappingProxyType
from typing import Annotated, Any, Generic, Literal, TypeVar, cast, get_origin

import pytest
from annotated_types import Len

from polyfactory.exceptions import ParameterException
from polyfactory.factories import DataclassFactory

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


@dataclass
class Item:
    x: int


class DictWithDefaults(dict[K, V], Generic[K, V]):
    def __init__(self) -> None:
        super().__init__()
        self.update(cast("Any", {"version": 1}))


class Pair(list[Any], Generic[K, V]): ...


class CustomSet(set[T], Generic[T]): ...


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


class ListWithRequiredArgument(list[T], Generic[T]):
    def __init__(self, name: str) -> None:
        super().__init__()


def build_value(annotation: Any, **config: Any) -> Any:
    model = make_dataclass("Model", [("value", annotation)])
    return DataclassFactory.create_factory(model, **config).build().value


@pytest.mark.parametrize(
    "annotation, length",
    (
        (DictWithDefaults[str, int], 2),
        (Pair[int, str], 2),
        (CustomFrozenSet[int], 1),
        (ReadOnlyMapping[str, int], 1),
        (MappingProxyType[str, int], 1),
    ),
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


def test_nested_read_only_mappings() -> None:
    value = build_value(ReadOnlyMapping[str, MappingProxyType[str, int]])

    (inner,) = value.values()
    assert type(value) is ReadOnlyMapping
    assert type(inner) is MappingProxyType
    assert [(type(key), type(item)) for key, item in inner.items()] == [(str, int)]


@pytest.mark.parametrize("mapping_type", (ReadOnlyMapping, MappingProxyType))
def test_coverage_of_read_only_mapping(mapping_type: Any) -> None:
    model = make_dataclass("Model", [("value", mapping_type[Literal["a", "b"], Literal[1, 2]])])

    values: list[Any] = list(DataclassFactory.create_factory(model).coverage())

    assert [dict(value.value) for value in values] == [{"a": 1}, {"b": 2}]


RANDOM_LENGTH = {
    "__randomize_collection_length__": True,
    "__min_collection_length__": 2,
    "__max_collection_length__": 2,
}


@pytest.mark.parametrize(
    "annotation, expected_type",
    (
        (deque[int], deque),
        (OrderedDict[str, int], OrderedDict),
        (Counter[str], Counter),
        (defaultdict[str, int], defaultdict),
        (Pair[int, str], Pair),
        (CustomSet[int], CustomSet),
        (CustomFrozenSet[int], CustomFrozenSet),
        (ReadOnlyMapping[str, int], ReadOnlyMapping),
        (MutableMapping[str, int], dict),
        (MutableSequence[int], list),
        (Sequence[int], list),
    ),
)
def test_collection_with_length_keeps_its_type(annotation: Any, expected_type: type) -> None:
    values: list[Any] = [
        build_value(Annotated[annotation, Len(2, 2)]),
        build_value(annotation, **RANDOM_LENGTH),
    ]
    for value in values:
        assert len(value) == 2
        assert type(value) is expected_type


def test_collection_that_cannot_be_created() -> None:
    with pytest.raises(ParameterException, match="missing 1 required positional argument"):
        build_value(Annotated[ListWithRequiredArgument[int], Len(2)])
