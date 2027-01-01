from collections.abc import Iterator
from dataclasses import dataclass, make_dataclass
from enum import Enum
from typing import Annotated, Any, Callable, Generic, Literal, NewType, Optional, TypeVar

import msgspec
import pytest
from annotated_types import Gt, MinLen

from pydantic import Json, SecretStr, create_model

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.exceptions import ParameterException
from polyfactory.factories import BaseFactory, DataclassFactory
from polyfactory.factories.msgspec_factory import MsgspecFactory
from polyfactory.factories.pydantic_factory import _IS_PYDANTIC_V1, ModelFactory

T = TypeVar("T")
UserId = NewType("UserId", str)


class Color(Enum):
    RED = "red"
    BLUE = "blue"


class Box(Generic[T]):
    def __init__(self, item: Any = None) -> None:
        self.item = item


class NoDefault:
    def __init__(self, required: int) -> None: ...


@pytest.fixture(autouse=True)
def restore_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(BaseFactory, "_providers", dict(BaseFactory._providers))


def create_dataclass_factory(annotation: Any) -> type[BaseFactory[Any]]:
    return DataclassFactory.create_factory(make_dataclass("Model", [("value", annotation)]))


def create_pydantic_factory(annotation: Any) -> type[BaseFactory[Any]]:
    return ModelFactory.create_factory(create_model("Model", value=(annotation, ...)))


def get_values(factory: type[BaseFactory[Any]]) -> Iterator[Any]:
    yield factory.build().value
    for instance in factory.coverage():
        yield instance.value


@pytest.mark.parametrize(
    "provider_type, annotation, value",
    [
        (int, int, 7),
        (int, Annotated[int, Gt(5)], 7),
        (int, Optional[Annotated[int, Gt(5)]], 7),
        (str, Annotated[str, MinLen(5)], "provided"),
        (Color, Color, Color.BLUE),
        (Literal["a", "b"], Literal["a", "b"], "b"),
        (list[int], Annotated[list[int], MinLen(2)], [7, 7]),
        (list, list[int], [7, 7]),
    ],
)
@pytest.mark.parametrize("create_factory", [create_dataclass_factory, create_pydantic_factory])
def test_field_provider_is_used(
    create_factory: Callable[[Any], type[BaseFactory[Any]]], provider_type: Any, annotation: Any, value: Any
) -> None:
    BaseFactory.add_provider(provider_type, FieldProvider(lambda _: value))

    assert [v for v in get_values(create_factory(annotation)) if v is not None]
    assert all(v == value for v in get_values(create_factory(annotation)) if v is not None)


@pytest.mark.parametrize(
    "provider_type, annotation",
    [
        (int, Annotated[int, Gt(5)]),
        (Color, Color),
        (Literal["a", "b"], Literal["a", "b"]),
        (list, list[int]),
    ],
)
def test_provider_without_field_is_not_used(provider_type: Any, annotation: Any) -> None:
    BaseFactory.add_provider(provider_type, lambda: "provided")

    assert "provided" not in list(get_values(create_dataclass_factory(annotation)))


@pytest.mark.parametrize(
    "provider_type, specific_type", [(str, UserId), (list, list[int]), (int, Annotated[int, "metadata"])]
)
def test_more_specific_provider_comes_first(provider_type: Any, specific_type: Any) -> None:
    BaseFactory.add_provider(provider_type, FieldProvider(lambda _: "field provider"))
    BaseFactory.add_provider(specific_type, lambda: "specific")

    assert set(get_values(create_dataclass_factory(specific_type))) == {"specific"}


def test_field_provider_with_metadata_that_cannot_be_hashed() -> None:
    BaseFactory.add_provider(int, FieldProvider(lambda info: info.field_meta.constraints))

    assert list(get_values(create_dataclass_factory(Annotated[int, {"gt": 2}]))) == [{"gt": 2}, {"gt": 2}]


def test_provider_info() -> None:
    @dataclass
    class Child:
        name: str

    @dataclass
    class Parent:
        name: str
        child: Child

    def provide_string(info: ProviderInfo) -> str:
        return f"{info.model.__name__}.{info.field_meta.name} {info.random.random()} {info.faker.name()}"

    class CustomFactory(DataclassFactory[T]):
        __is_base_factory__ = True

        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {**super().get_provider_map(), str: FieldProvider(provide_string)}

    class ParentFactory(CustomFactory[Parent]):
        __random_seed__ = 1

    parent = ParentFactory.build()
    assert parent.name.startswith("Parent.name ")
    assert parent.child.name.startswith("Child.name ")

    ParentFactory.seed_random(1)
    assert ParentFactory.build() == parent


@dataclass
class Node:
    box: Box[Optional["Node"]]


def test_field_provider_creates_nested_values() -> None:
    def provide_box(info: ProviderInfo) -> Box[Any]:
        assert info.field_meta.children
        item = info.create_value(info.field_meta.children[0])
        return Box(item)

    BaseFactory.add_provider(Box, FieldProvider(provide_box))

    assert isinstance(create_dataclass_factory(Box[int]).build().value.item, int)
    # `Node` is not created again inside itself, as the build context is passed on.
    assert DataclassFactory.create_factory(Node).build().box.item is None


@dataclass
class Item:
    name: str


@pytest.mark.parametrize(
    "provider_type, annotation, is_valid",
    [
        (int, int, lambda value: isinstance(value, int)),
        (int, Annotated[int, Gt(5)], lambda value: value > 5),
        (str, Annotated[str, MinLen(30)], lambda value: len(value) >= 30),
        (Color, Color, lambda value: value in Color),
        (Literal["a", "b"], Literal["a", "b"], lambda value: value in {"a", "b"}),
        (list, list[int], lambda value: isinstance(value[0], int)),
        (Item, Item, lambda value: isinstance(value, Item)),
    ],
)
@pytest.mark.parametrize("create_factory", [create_dataclass_factory, create_pydantic_factory])
def test_create_default(
    create_factory: Callable[[Any], type[BaseFactory[Any]]],
    provider_type: Any,
    annotation: Any,
    is_valid: Callable[[Any], bool],
) -> None:
    BaseFactory.add_provider(provider_type, FieldProvider(lambda info: info.create_default()))

    assert all(is_valid(value) for value in get_values(create_factory(annotation)))


def test_create_default_keeps_field_providers_of_items() -> None:
    BaseFactory.add_provider(list, FieldProvider(lambda info: info.create_default()))
    BaseFactory.add_provider(int, FieldProvider(lambda _: 7))

    assert list(get_values(create_dataclass_factory(list[int]))) == [[7], [7]]


def test_create_default_for_type_of_library() -> None:
    BaseFactory.add_provider(SecretStr, FieldProvider(lambda info: info.create_default()))

    assert all(isinstance(value, SecretStr) for value in get_values(create_pydantic_factory(SecretStr)))


def test_create_default_for_type_of_msgspec() -> None:
    class Model(msgspec.Struct):
        value: msgspec.msgpack.Ext

    BaseFactory.add_provider(msgspec.msgpack.Ext, FieldProvider(lambda info: info.create_default()))

    assert isinstance(MsgspecFactory.create_factory(Model).build().value, msgspec.msgpack.Ext)


def test_create_default_uses_provider_of_parent_factory() -> None:
    class CustomFactory(DataclassFactory[T]):
        __is_base_factory__ = True

        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {**super().get_provider_map(), NoDefault: lambda: NoDefault(1), str: lambda: "custom"}

    @dataclass
    class Model:
        custom_type: NoDefault
        text: str

    class ModelWithFieldProviders(CustomFactory[Model]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            create_default = FieldProvider(lambda info: info.create_default())
            return {**super().get_provider_map(), NoDefault: create_default, str: create_default}

    for instance in (ModelWithFieldProviders.build(), *ModelWithFieldProviders.coverage()):
        assert isinstance(instance.custom_type, NoDefault)
        assert instance.text == "custom"


def test_create_default_for_type_without_default() -> None:
    BaseFactory.add_provider(NoDefault, FieldProvider(lambda info: info.create_default()))

    with pytest.raises(ParameterException, match="Unsupported type"):
        create_dataclass_factory(NoDefault).build()


@pytest.mark.skipif(_IS_PYDANTIC_V1, reason="only for Pydantic v2")
def test_field_provider_for_type_inside_json() -> None:
    BaseFactory.add_provider(int, FieldProvider(lambda _: 7))

    assert list(get_values(create_pydantic_factory(Json[Annotated[int, Gt(5)]]))) == [7, 7]


def test_field_provider_as_factory_field() -> None:
    @dataclass
    class Model:
        value: int

    class Factory(DataclassFactory[Model]):
        value = FieldProvider(lambda _: 1)

    with pytest.raises(ParameterException, match="can only be used in a provider map"):
        Factory.build()
    with pytest.raises(ParameterException, match="can only be used in a provider map"):
        next(iter(Factory.coverage()))
