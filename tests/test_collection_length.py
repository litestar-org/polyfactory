from collections import abc
from dataclasses import make_dataclass
from enum import Enum
from typing import Annotated, Any, Literal, Optional, get_args

import pytest
from annotated_types import Len

from pydantic import BaseModel
from pydantic.dataclasses import dataclass

from polyfactory.factories import DataclassFactory
from polyfactory.factories.pydantic_factory import ModelFactory

MIN_MAX_PARAMETERS = ((10, 15), (20, 25), (30, 40), (40, 50))


@pytest.mark.parametrize("type_", (list[int], dict[int, int]))
@pytest.mark.parametrize("length", range(1, 10))
def test_annotated_type_collection_length(type_: type, length: int) -> None:
    class Foo(BaseModel):
        foo: Annotated[type_, Len(length)]  # type: ignore[valid-type]

    class FooFactory(ModelFactory):
        __model__ = Foo

    for _ in range(10):
        foo = FooFactory.build()
        assert len(foo.foo) == length, len(foo.foo)


@pytest.mark.parametrize("type_", (list, set))
@pytest.mark.parametrize(("min_val", "max_val"), MIN_MAX_PARAMETERS)
def test_collection_length_with_list(min_val: int, max_val: int, type_: type) -> None:
    @dataclass
    class Foo:
        foo: type_[int]  # type: ignore[valid-type]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo
        __randomize_collection_length__ = True
        __min_collection_length__ = min_val
        __max_collection_length__ = max_val

    foo = FooFactory.build()

    assert len(foo.foo) >= min_val, len(foo.foo)
    assert len(foo.foo) <= max_val, len(foo.foo)


def test_collection_length_with_set_collision() -> None:
    @dataclass
    class Foo:
        foo: set[int]

    provider_int_values_reversed = (list(range(9)) + list(range(7, 15)))[::-1]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo
        __randomize_collection_length__ = True
        __min_collection_length__ = 10
        __max_collection_length__ = 10

        @classmethod
        def get_provider_map(cls) -> dict[Any, Any]:
            providers_map = super().get_provider_map()
            providers_map[int] = lambda: provider_int_values_reversed.pop()
            return providers_map

    foo = FooFactory.build()

    assert len(foo.foo) >= 10, len(foo.foo)
    assert len(foo.foo) <= 15, len(foo.foo)


@pytest.mark.parametrize(("min_val", "max_val"), MIN_MAX_PARAMETERS)
def test_collection_length_with_tuple(min_val: int, max_val: int) -> None:
    @dataclass
    class Foo:
        foo: tuple[int, ...]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo
        __randomize_collection_length__ = True
        __min_collection_length__ = min_val
        __max_collection_length__ = max_val

    foo = FooFactory.build()

    assert len(foo.foo) >= min_val, len(foo.foo)
    assert len(foo.foo) <= max_val, len(foo.foo)


@pytest.mark.parametrize(("min_val", "max_val"), MIN_MAX_PARAMETERS)
def test_collection_length_with_dict(min_val: int, max_val: int) -> None:
    @dataclass
    class Foo:
        foo: dict[int, int]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo

        __randomize_collection_length__ = True
        __min_collection_length__ = min_val
        __max_collection_length__ = max_val

    foo = FooFactory.build()

    assert len(foo.foo) >= min_val, len(foo.foo)
    assert len(foo.foo) <= max_val, len(foo.foo)


@pytest.mark.parametrize(("min_val", "max_val"), MIN_MAX_PARAMETERS)
def test_collection_length_with_optional_not_allowed(min_val: int, max_val: int) -> None:
    @dataclass
    class Foo:
        foo: Optional[list[int]]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo

        __allow_none_optionals__ = False
        __randomize_collection_length__ = True
        __min_collection_length__ = min_val
        __max_collection_length__ = max_val

    foo = FooFactory.build()

    assert foo.foo is not None
    assert len(foo.foo) >= min_val, len(foo.foo)
    assert len(foo.foo) <= max_val, len(foo.foo)


@pytest.mark.parametrize(("min_val", "max_val"), MIN_MAX_PARAMETERS)
def test_collection_length_with_optional_allowed(min_val: int, max_val: int) -> None:
    @dataclass
    class Foo:
        foo: Optional[list[int]]

    class FooFactory(DataclassFactory[Foo]):
        __model__ = Foo

        __randomize_collection_length__ = True
        __min_collection_length__ = min_val
        __max_collection_length__ = max_val

    for _ in range(10):
        foo = FooFactory.build()

        if foo.foo is None:
            continue

        assert len(foo.foo) >= min_val, len(foo.foo)
        assert len(foo.foo) <= max_val, len(foo.foo)


@pytest.mark.parametrize("type_", (list, frozenset, set))
@pytest.mark.parametrize("min_items", (0, 2, 4))
@pytest.mark.parametrize("max_inc", (0, 1, 4))
def test_collection_length_with_literal(type_: type, min_items: int, max_inc: int) -> None:
    max_items = min_items + max_inc
    literal_type = Literal["Dog", "Cat", "Monkey"]

    @dataclass
    class MyModel:
        animal_collection: type_[literal_type]  # type: ignore[valid-type]

    class MyFactory(DataclassFactory):
        __model__ = MyModel
        __randomize_collection_length__ = True
        __min_collection_length__ = min_items
        __max_collection_length__ = max_items

    result = MyFactory.build()
    assert len(result.animal_collection) >= min(min_items, len(get_args(literal_type)))
    assert len(result.animal_collection) <= max_items


@pytest.mark.parametrize("type_", (list, frozenset, set))
@pytest.mark.parametrize("min_items", (0, 2, 4))
@pytest.mark.parametrize("max_inc", (0, 1, 4))
def test_collection_length_with_enum(type_: type, min_items: int, max_inc: int) -> None:
    max_items = min_items + max_inc

    class Animal(str, Enum):
        DOG = "Dog"
        CAT = "Cat"
        MONKEY = "Monkey"

    class MyModel(BaseModel):
        animal_collection: type_[Animal]  # type: ignore[valid-type]

    class MyFactory(ModelFactory):
        __model__ = MyModel
        __randomize_collection_length__ = True
        __min_collection_length__ = min_items
        __max_collection_length__ = max_items

    result = MyFactory.build()
    assert len(result.animal_collection) >= min(min_items, len(Animal))
    assert len(result.animal_collection) <= max_items


class TwoMembers(Enum):
    A = "a"
    B = "b"


@pytest.mark.parametrize("item_type", (bool, TwoMembers, Literal["a", "b"], Annotated[bool, "metadata"]))
@pytest.mark.parametrize("collection", ("set", "frozenset", "dict"))
def test_unique_collection_longer_than_possible_values(item_type: Any, collection: str) -> None:
    annotation = {"set": set[item_type], "frozenset": frozenset[item_type], "dict": dict[item_type, int]}[collection]

    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("random", annotation), ("constrained", Annotated[annotation, Len(3, 3)])])
        __randomize_collection_length__ = True
        __min_collection_length__ = 3
        __max_collection_length__ = 3

    result = Factory.build()

    assert len(result.random) == len(result.constrained) == 2


def test_optional_unique_items_can_include_none() -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", set[Optional[bool]])])
        __randomize_collection_length__ = True
        __min_collection_length__ = 3
        __max_collection_length__ = 3

    assert Factory.build().value == {True, False, None}


@pytest.mark.parametrize("annotation", (set[int], dict[int, int]))
def test_unique_collection_with_provider_returning_one_value(annotation: Any) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", annotation)])
        __randomize_collection_length__ = True
        __min_collection_length__ = 3
        __max_collection_length__ = 3

        @classmethod
        def get_provider_map(cls) -> dict[Any, Any]:
            return {**super().get_provider_map(), int: lambda: 1}

    assert len(Factory.build().value) == 1


@pytest.mark.parametrize("annotation", (set[int], dict[int, str]))
def test_unique_collection_accepts_more_repeats_when_it_has_more_values(annotation: Any) -> None:
    # 200 different values, then 15,000 repeats before the last one
    values = iter([*range(200), *([0] * 15_000), 200])

    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", Annotated[annotation, Len(201, 201)])])

        @classmethod
        def get_provider_map(cls) -> dict[Any, Any]:
            return {**super().get_provider_map(), int: lambda: next(values)}

    assert len(Factory.build().value) == 201


@pytest.mark.parametrize("item_type", (bool, TwoMembers, Literal["a", "b"], Annotated[bool, "metadata"]))
def test_dict_length_does_not_depend_on_key_type(item_type: Any) -> None:
    def lengths(key_type: Any) -> list[int]:
        class Factory(DataclassFactory[Any]):
            __model__ = make_dataclass("Model", [("value", Annotated[dict[key_type, int], Len(0, 4)])])

        result = []
        for seed in range(30):
            Factory.seed_random(seed)
            result.append(len(Factory.build().value))
        return result

    # Seeded builds have to stay the same, so the length is chosen first and only limited by running out of values.
    assert lengths(item_type) == [min(length, 2) for length in lengths(int)]


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize("constraints", ([], [Len(2, 2)]))
@pytest.mark.parametrize(
    ("annotation", "expected"),
    (
        (abc.Collection[int], list),
        (abc.MutableSequence[int], list),
        (abc.MutableSet[int], set),
        (abc.MutableMapping[int, int], dict),
    ),
)
def test_abstract_collections(annotation: Any, expected: type, constraints: list[Any], randomize: bool) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", Annotated[(annotation, "metadata", *constraints)])])
        __randomize_collection_length__ = randomize
        __min_collection_length__ = 1

    for value in (Factory.build().value, next(iter(Factory.coverage())).value):
        assert len(value) == 2 if constraints else value
        assert type(value) is expected
