from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Generic, TypeVar

import pytest
from faker import Faker

from pydantic import BaseModel

from polyfactory.exceptions import ParameterException
from polyfactory.factories.base import BaseFactory
from polyfactory.factories.dataclass_factory import DataclassFactory
from polyfactory.factories.pydantic_factory import ModelFactory


def test_provider_map() -> None:
    provider_map = BaseFactory.get_provider_map()
    provider_map.pop(Any)

    for type_, handler in provider_map.items():
        value = handler()
        assert isinstance(value, type_)


def test_provider_map_with_any() -> None:
    @dataclass
    class Foo:
        foo: Any

    class FooFactory(DataclassFactory[Foo]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            provider_map = super().get_provider_map()
            provider_map[Any] = lambda: "any"

            return provider_map

    foo = FooFactory.build()

    assert foo.foo == "any"

    coverage_result = list(FooFactory.coverage())
    assert all(result.foo == "any" for result in coverage_result)


def test_provider_map_with_typevar() -> None:
    T = TypeVar("T")

    @dataclass
    class Foo(Generic[T]):
        foo: T

    class FooFactory(DataclassFactory[Foo]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            provider_map = super().get_provider_map()
            provider_map[T] = lambda: "any"

            return provider_map

    foo = FooFactory.build()
    assert foo.foo == "any"

    coverage_result = list(FooFactory.coverage())
    assert all(result.foo == "any" for result in coverage_result)


def test_provider_map_takes_priority_over_factory_type() -> None:
    """Custom providers should take precedence over built-in factory type resolution."""

    @dataclass
    class Inner:
        value: str

    @dataclass
    class Outer:
        inner: Inner

    sentinel = Inner(value="from_provider")

    class OuterFactory(DataclassFactory[Outer]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {Inner: lambda: sentinel, **super().get_provider_map()}

    assert OuterFactory.build().inner is sentinel
    assert all(result.inner is sentinel for result in OuterFactory.coverage())


def test_provider_map_takes_priority_over_pydantic_factory_type() -> None:
    """Custom providers should take precedence for Pydantic model fields."""

    class InnerModel(BaseModel):
        value: str

    class OuterModel(BaseModel):
        inner: InnerModel

    class OuterFactory(ModelFactory[OuterModel]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {InnerModel: lambda: InnerModel(value="from_provider"), **super().get_provider_map()}

    assert OuterFactory.build().inner.value == "from_provider"
    assert all(result.inner.value == "from_provider" for result in OuterFactory.coverage())


def test_add_custom_provider() -> None:
    class CustomType:
        def __init__(self, _: Any) -> None:
            pass

    @dataclass
    class Foo:
        foo: CustomType

    FooFactory = DataclassFactory.create_factory(Foo)

    with pytest.raises(ParameterException):
        FooFactory.build()

    BaseFactory.add_provider(CustomType, lambda: CustomType("custom"))

    # after adding the provider, nothing should raise!
    assert FooFactory.build()


def test_provider_map_is_built_once_per_build() -> None:
    @dataclass
    class Foo:
        a: int
        b: list[int]

    calls = 0

    class FooFactory(DataclassFactory[Foo]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            nonlocal calls
            calls += 1
            return super().get_provider_map()

    FooFactory.build()
    assert calls == 1

    list(FooFactory.coverage())
    assert calls == 2


def test_nested_factory_uses_its_own_provider_map() -> None:
    @dataclass
    class Inner:
        b: int

    @dataclass
    class Outer:
        a: int
        inner: Inner

    class InnerFactory(DataclassFactory[Inner]):
        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {**super().get_provider_map(), int: lambda: 2}

    class OuterFactory(DataclassFactory[Outer]):
        inner = InnerFactory

        @classmethod
        def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
            return {**super().get_provider_map(), int: lambda: 1}

    outer = OuterFactory.build()

    assert outer.a == 1
    assert outer.inner.b == 2


def test_built_in_providers_use_new_random_and_faker() -> None:
    class Model(BaseModel):
        random_value: bytes
        faker_value: int

    class Factory(ModelFactory[Model]): ...

    Factory.build()

    Factory.seed_random(1)
    expected = Factory.build()
    assert Factory.build() != expected
    Factory.seed_random(1)
    assert Factory.build() == expected

    Factory.__faker__ = Faker()
    Factory.__faker__.seed_instance(2)
    expected = Factory.build()
    Factory.__faker__ = Faker()
    Factory.__faker__.seed_instance(2)
    assert Factory.build().faker_value == expected.faker_value


def test_first_build_while_datetime_is_replaced() -> None:
    """Libraries such as freezegun replace ``datetime`` in every module for a while."""

    @dataclass
    class Model:
        created: datetime
        day: date

    class ModelFactory(DataclassFactory[Model]): ...

    class FakeDatetime(datetime): ...

    class FakeDate(date): ...

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("polyfactory.factories.base.datetime", FakeDatetime)
        monkeypatch.setattr("polyfactory.factories.base.date", FakeDate)
        with pytest.raises(ParameterException):
            ModelFactory.build()

    result = ModelFactory.build()
    assert isinstance(result.created, datetime)
    assert isinstance(result.day, date)
