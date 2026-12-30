"""Collections have to stay the same for custom classes, overridden methods and build parameters."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, make_dataclass
from typing import Annotated, Any, Generic, Literal, TypeVar, cast

import pytest
from annotated_types import Len

from polyfactory.factories import DataclassFactory
from polyfactory.field_meta import FieldMeta

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


@dataclass(frozen=True)
class Item:
    x: int


class DictWithDefaults(dict[K, V], Generic[K, V]):
    def __init__(self) -> None:
        super().__init__()
        self.update(cast("Any", {"version": 1}))


class ListWithExtend(list[T], Generic[T]):
    def extend(self, items: Any) -> None:
        super().extend(cast("Any", ["extended", *items]))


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


def test_custom_collections() -> None:
    assert len(build_value(DictWithDefaults[str, int])) == 2
    assert build_value(ListWithExtend[int])[0] == "extended"
    assert [type(value) for value in build_value(Pair[int, str])] == [int, str]
    assert type(build_value(CustomFrozenSet[int])) is CustomFrozenSet
    assert type(build_value(ReadOnlyMapping[str, int])) is ReadOnlyMapping


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize(
    "annotation",
    (
        list[int],
        set[int],
        frozenset[int],
        tuple[int, str],
        tuple[int, ...],
        dict[str, int],
        Annotated[dict[str, int], Len(2)],
    ),
)
def test_get_field_value_overridden_with_keyword_arguments(annotation: Any, randomize: bool) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", annotation)])
        __randomize_collection_length__ = randomize
        __min_collection_length__ = 1

        @classmethod
        def get_field_value(cls, field_meta: FieldMeta, **kwargs: Any) -> Any:  # type: ignore[override]
            return super().get_field_value(field_meta, **kwargs)

    assert Factory.build().value


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize(
    "annotation", (list[Annotated[Item, "x"]], set[Item], frozenset[Item], tuple[Item, ...], tuple[Item, Item])
)
def test_build_parameters_for_every_item(annotation: Any, randomize: bool) -> None:
    class Factory(DataclassFactory[Item]):
        __randomize_collection_length__ = randomize
        __min_collection_length__ = 2

    value = Factory.get_field_value(FieldMeta.from_type(annotation), field_build_parameters={"x": -1})

    assert set(value) == {Item(-1)}


@pytest.mark.parametrize("annotation", (set[Item], Annotated[list[Item], Len(2, 2)]))
def test_build_parameters_for_each_item(annotation: Any) -> None:
    class Factory(DataclassFactory[Item]):
        __randomize_collection_length__ = True
        __min_collection_length__ = 2
        __max_collection_length__ = 2

    value = Factory.get_field_value(FieldMeta.from_type(annotation), field_build_parameters=[{"x": -1}, {"x": -2}])

    assert set(value) == {Item(-1), Item(-2)}


@pytest.mark.parametrize("annotation", (list[list[Item]], dict[str, list[Item]]))
def test_build_parameters_for_nested_list(annotation: Any) -> None:
    value: Any = DataclassFactory.get_field_value(FieldMeta.from_type(annotation), field_build_parameters=[{"x": -1}])

    assert list(value.values() if isinstance(value, dict) else value) == [[Item(-1)]]


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize("annotation", (dict[str, Item], Annotated[dict[str, Item], Len(2)]))
def test_build_parameters_from_overridden_extract(annotation: Any, randomize: bool) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", annotation)])
        __randomize_collection_length__ = randomize
        __min_collection_length__ = 1

        @classmethod
        def extract_field_build_parameters(cls, field_meta: FieldMeta, build_args: dict[str, Any]) -> Any:
            if isinstance(build_args.get(field_meta.name), Mapping):
                return build_args.pop(field_meta.name)
            return super().extract_field_build_parameters(field_meta, build_args)

    value = Factory.build(value={"x": -1}).value

    assert set(value.values()) == {Item(-1)}


@pytest.mark.parametrize("constraints", ({"unique_items": True}, {"min_length": None, "max_length": None}))
@pytest.mark.parametrize("annotation", (list[int], set[int], dict[str, int]))
def test_constraints_without_a_length(annotation: Any, constraints: dict[str, Any]) -> None:
    assert len(build_value(Annotated[annotation, constraints])) == 1


def test_coverage_of_read_only_mapping() -> None:
    model = make_dataclass("Model", [("value", ReadOnlyMapping[Literal["a", "b"], Literal[1, 2]])])

    values: list[Any] = list(DataclassFactory.create_factory(model).coverage())

    assert [dict(value.value) for value in values] == [{"a": 1}, {"b": 2}]
