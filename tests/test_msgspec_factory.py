import datetime as dt
import sys
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, Generic, NewType, Optional, TypeVar, Union
from uuid import UUID

import msgspec
import pytest
from msgspec import Meta, Struct, structs

from polyfactory.exceptions import ParameterException
from polyfactory.factories.msgspec_factory import MsgspecFactory


def test_is_supported_type() -> None:
    class Foo(Struct): ...

    assert MsgspecFactory.is_supported_type(Foo) is True


def test_is_supported_type_without_struct() -> None:
    class Foo: ...

    assert MsgspecFactory.is_supported_type(Foo) is False


def test_with_basic_types_without_constraints() -> None:
    class Foo(Struct):
        bool_field: bool
        int_field: int
        float_field: float
        str_field: str
        bytse_field: bytes
        bytearray_field: bytearray
        tuple_field: tuple[int, str]
        tuple_with_variadic_args: tuple[int, ...]
        list_field: list[int]
        dict_field: dict[str, int]
        datetime_field: dt.datetime
        date_field: dt.date
        time_field: dt.time
        uuid_field: UUID
        decimal_field: Decimal
        any_type: Any

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()
    foo_dict = structs.asdict(foo)

    validated_foo = msgspec.convert(foo_dict, type=Foo)
    assert foo == validated_foo


def test_other_basic_types() -> None:
    # These types are tested separately since they can't be validated
    # using `convert`.
    # REFERENCE: https://github.com/jcrist/msgspec/issues/417

    class SampleEnum(Enum):
        FOO = "foo"
        BAR = "bar"

    class Foo(Struct):
        set_field: set[int]
        frozenset_field: frozenset[int]
        enum_type: SampleEnum

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()

    assert isinstance(foo.set_field, set)
    assert isinstance(foo.frozenset_field, frozenset)
    assert isinstance(foo.enum_type, SampleEnum)


def test_with_nested_struct() -> None:
    class Foo(Struct):
        int_field: int

    class Bar(Struct):
        int_field: int
        foo_field: Foo

    class BarFactory(MsgspecFactory[Bar]):
        __model__ = Bar

    bar = BarFactory.build()
    bar_dict = structs.asdict(bar)
    bar_dict["foo_field"] = structs.asdict(bar_dict["foo_field"])

    validated_bar = msgspec.convert(bar_dict, type=Bar)
    assert validated_bar == bar


def test_with_new_type() -> None:
    UnixName = NewType("UnixName", str)

    class User(Struct):
        name: UnixName
        groups: list[UnixName]
        constrained_name: Annotated[UnixName, Meta(min_length=20)]

    class UserFactory(MsgspecFactory[User]):
        __model__ = User

    user = UserFactory.build()
    user_dict = structs.asdict(user)

    validated_user = msgspec.convert(user_dict, type=User)
    assert user == validated_user


def test_msgspec_types() -> None:
    class Foo(Struct):
        unset: msgspec.UnsetType
        ext: msgspec.msgpack.Ext
        raw: msgspec.Raw

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()

    assert foo.unset == msgspec.UNSET
    assert isinstance(foo.ext, msgspec.msgpack.Ext)


@pytest.mark.skipif(sys.version_info < (3, 9), reason="flaky in 3.8")
def test_with_constraints() -> None:
    class Foo(Struct):
        int_field: Annotated[int, msgspec.Meta(ge=10, le=500, multiple_of=2)]
        float_field: Annotated[float, msgspec.Meta(ge=10, le=500, multiple_of=2)]
        str_field: Annotated[str, msgspec.Meta(min_length=100, max_length=500, pattern=r"\w")]
        bytes_field: Annotated[bytes, msgspec.Meta(min_length=100, max_length=500)]
        tuple_field: Annotated[tuple[int, ...], msgspec.Meta(min_length=10, max_length=100)]
        list_field: Annotated[list[int], msgspec.Meta(min_length=10, max_length=100)]

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()
    foo_dict = structs.asdict(foo)

    validated_foo = msgspec.convert(foo_dict, type=Foo)
    assert foo == validated_foo


@pytest.mark.skipif(sys.version_info < (3, 9), reason="flaky in 3.8")
def test_dict_constraints() -> None:
    class Foo(Struct):
        dict_field: Annotated[dict[str, int], msgspec.Meta(min_length=1)]

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()
    foo_dict = structs.asdict(foo)

    validated_foo = msgspec.convert(foo_dict, type=Foo)
    assert foo == validated_foo


@pytest.mark.skipif(sys.version_info < (3, 9), reason="flaky in 3.8")
@pytest.mark.parametrize("t", (dt.datetime, dt.time))
def test_datetime_constraints(t: Union[type[dt.datetime], type[dt.time]]) -> None:
    class Foo(Struct):
        date_field: Annotated[t, msgspec.Meta(tz=True)]  # type: ignore[valid-type]

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    if t is dt.datetime:
        result = FooFactory.build()
        assert result.date_field is not None
    else:
        with pytest.raises(ParameterException):
            _ = FooFactory.build()


def test_inheritance() -> None:
    class Foo(Struct):
        int_field: int

    class Bar(Foo):
        pass

    class BarFactory(MsgspecFactory[Bar]):
        __model__ = Bar

    bar = BarFactory.build()
    bar_dict = structs.asdict(bar)

    validated_bar = msgspec.convert(bar_dict, type=Bar)
    assert validated_bar == bar


def test_inheritance_with_generics() -> None:
    T = TypeVar("T")

    class Foo(Struct, Generic[T]):
        int_field: int
        generic_field: T

    class Bar(Foo[str]):
        pass

    class BarFactory(MsgspecFactory[Bar]):
        __model__ = Bar

    bar = BarFactory.build()
    bar_dict = structs.asdict(bar)

    validated_bar = msgspec.convert(bar_dict, type=Bar)
    assert validated_bar == bar


def test_sequence_with_constrained_item_types() -> None:
    ConstrainedInt = Annotated[int, Meta(ge=100, le=200)]

    class Foo(Struct):
        list_field: list[ConstrainedInt]
        tuple_field: tuple[ConstrainedInt]
        variable_tuple_field: tuple[ConstrainedInt, ...]
        set_field: set[ConstrainedInt]

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()
    validated_foo = msgspec.convert(structs.asdict(foo), Foo)

    assert validated_foo == foo


def test_mapping_with_constrained_item_types() -> None:
    ConstrainedInt = Annotated[int, Meta(ge=100, le=200)]
    ConstrainedStr = Annotated[str, Meta(min_length=1, max_length=3)]

    class Foo(Struct):
        dict_field = dict[ConstrainedStr, ConstrainedInt]

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo

    foo = FooFactory.build()
    validated_foo = msgspec.convert(structs.asdict(foo), Foo)

    assert validated_foo == foo


def test_use_default_with_callable_default() -> None:
    class Foo(Struct):
        default_field: int = msgspec.field(default_factory=lambda: 10)

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo
        __use_defaults__ = True

    foo = FooFactory.build()

    assert foo.default_field == 10


def test_use_default_with_non_callable_default() -> None:
    class Foo(Struct):
        default_field: int = 10

    class FooFactory(MsgspecFactory[Foo]):
        __model__ = Foo
        __use_defaults__ = True

    foo = FooFactory.build()

    assert foo.default_field == 10


def test_union_types() -> None:
    class A(Struct):
        a: Union[list[str], int]
        b: Union[str, list[int]]
        c: list[Union[tuple[int, int], float]]

    AFactory = MsgspecFactory.create_factory(A)

    a = AFactory.build()
    assert msgspec.convert(structs.asdict(a), A) == a


def test_collection_unions_with_models() -> None:
    class A(Struct):
        a: int

    class B(Struct):
        a: str

    class C(Struct):
        a: Union[list[A], str]
        b: list[Union[A, int]]

    CFactory = MsgspecFactory.create_factory(C)

    c = CFactory.build()
    assert msgspec.convert(structs.asdict(c), C) == c


def test_constrained_union_types() -> None:
    class A(Struct):
        a: Union[Annotated[list[str], Meta(min_length=10)], Annotated[int, Meta(ge=1000)]]
        b: Union[list[Annotated[str, Meta(min_length=20)]], int]
        c: Optional[Annotated[int, Meta(ge=1000)]]
        d: Union[Annotated[list[int], Meta(min_length=100)], Annotated[str, Meta(min_length=100)]]
        e: Optional[Union[Annotated[list[int], Meta(min_length=100)], Annotated[str, Meta(min_length=100)]]]
        f: Optional[Union[Annotated[list[int], Meta(min_length=100)], str]]

    AFactory = MsgspecFactory.create_factory(A, __allow_none_optionals__=False)

    a = AFactory.build()
    assert msgspec.convert(structs.asdict(a), A) == a


@pytest.mark.parametrize("allow_none", (True, False))
def test_optional_type(allow_none: bool) -> None:
    class A(Struct):
        a: Union[str, None]
        b: Optional[str]
        c: Optional[Union[str, int, list[int]]]

    class AFactory(MsgspecFactory[A]):
        __model__ = A

        __allow_none_optionals__ = allow_none

    a = AFactory.build()
    assert msgspec.convert(structs.asdict(a), A) == a


@pytest.mark.parametrize("allow_unset", (True, False))
def test_allow_unset(allow_unset: bool) -> None:
    class A(Struct):
        a: Union[str, msgspec.UnsetType]
        b: msgspec.UnsetType = msgspec.UNSET

    AFactory = MsgspecFactory.create_factory(A, __allow_unset__=allow_unset)

    instances = AFactory.batch(100)
    if allow_unset:
        assert any(isinstance(instance.a, msgspec.UnsetType) for instance in instances)
    else:
        assert all(isinstance(instance.a, str) for instance in instances)
    assert all(instance.b is msgspec.UNSET for instance in instances)


@pytest.mark.parametrize("allow_unset", (True, False))
def test_allow_unset_coverage(allow_unset: bool) -> None:
    class A(Struct):
        value: Union[str, msgspec.UnsetType]

    factory = MsgspecFactory.create_factory(A, __allow_unset__=allow_unset)
    values = [instance.value for instance in factory.coverage()]

    assert any(isinstance(value, str) for value in values)
    assert any(value is msgspec.UNSET for value in values) is allow_unset


def test_disallow_unset_preserves_optional_none_in_coverage() -> None:
    class A(Struct):
        value: Union[str, None, msgspec.UnsetType]

    factory = MsgspecFactory.create_factory(A, __allow_unset__=False)
    values = [instance.value for instance in factory.coverage()]

    assert None in values
    assert any(isinstance(value, str) for value in values)
    assert msgspec.UNSET not in values


def test_disallow_unset_in_nested_union() -> None:
    class A(Struct):
        items: list[Union[str, msgspec.UnsetType]]

    factory = MsgspecFactory.create_factory(A, __allow_unset__=False, __randomize_collection_length__=False)
    factory.seed_random(19)
    for instances in (factory.batch(20), list(factory.coverage())):
        assert instances
        assert all(instance.items and all(isinstance(item, str) for item in instance.items) for instance in instances)


class RecursiveUnsetStruct(Struct):
    child: Union["RecursiveUnsetStruct", msgspec.UnsetType]


def test_disallow_unset_keeps_safe_recursive_terminal() -> None:
    factory = MsgspecFactory.create_factory(RecursiveUnsetStruct, __allow_unset__=False)

    assert factory.build().child is msgspec.UNSET


def test_allow_unset_keeps_fixed_tuple_and_annotated_union() -> None:
    class A(Struct):
        pair: tuple[str, msgspec.UnsetType]
        maybe: Annotated[Union[str, msgspec.UnsetType], "metadata"]

    AFactory = MsgspecFactory.create_factory(A, __allow_unset__=False)

    instances = AFactory.batch(20)
    assert all(len(instance.pair) == 2 and instance.pair[1] is msgspec.UNSET for instance in instances)
    assert all(isinstance(instance.maybe, str) for instance in instances)


def test_annotated_children() -> None:
    class A(Struct):
        a: dict[int, Annotated[str, Meta(min_length=20)]]
        b: list[Annotated[int, Meta(gt=1000)]]
        c: Annotated[list[Annotated[int, Meta(gt=1000)]], Meta(min_length=50)]
        d: dict[int, Annotated[list[Annotated[str, Meta(min_length=1)]], Meta(min_length=1)]]

    class AFactory(MsgspecFactory[A]):
        __model__ = A

    a = AFactory.build()
    assert msgspec.convert(structs.asdict(a), A) == a


def test_msgspec_datetime_tz_bool_handled() -> None:
    """Regression test for https://github.com/litestar-org/polyfactory/issues/768.

    When a msgspec Struct field uses ``Meta(tz=True)`` or ``Meta(tz=False)``,
    polyfactory should generate a valid value:
    - ``tz=True``  → timezone-aware datetime (tzinfo is not None)
    - ``tz=False`` → timezone-naive datetime (tzinfo is None)
    """

    class FooTrue(Struct):
        field: Annotated[dt.datetime, Meta(tz=True)]

    class FooFalse(Struct):
        field: Annotated[dt.datetime, Meta(tz=False)]

    class FactoryTrue(MsgspecFactory[FooTrue]):
        __model__ = FooTrue

    class FactoryFalse(MsgspecFactory[FooFalse]):
        __model__ = FooFalse

    result_true = FactoryTrue.build()
    assert result_true.field is not None

    result_false = FactoryFalse.build()
    assert result_false.field is not None


@pytest.mark.parametrize("use_examples", (True, False))
def test_use_examples(use_examples: bool) -> None:
    class Payment(Struct):
        amount: int
        currency: Annotated[str, Meta(examples=["USD", "EUR", "INR"])]

    class PaymentFactory(MsgspecFactory[Payment]):
        __use_examples__ = use_examples

    payment = PaymentFactory.build()
    # faker generates longer strings, so random values cannot match the examples
    assert (payment.currency in ["USD", "EUR", "INR"]) is use_examples


def test_use_examples_value_override() -> None:
    class Payment(Struct):
        currency: Annotated[str, Meta(examples=["USD", "EUR", "INR"])]

    class PaymentFactory(MsgspecFactory[Payment]):
        __use_examples__ = True

    assert PaymentFactory.build(currency="DKK").currency == "DKK"


def test_use_examples_in_nested_annotations() -> None:
    class A(Struct):
        optional: Optional[Annotated[int, Meta(examples=[1, 2])]]
        items: list[Annotated[int, Meta(gt=1000, examples=[1001, 1002])]]
        mapping: dict[Annotated[str, Meta(examples=["a", "b"])], Annotated[int, Meta(examples=[3, 4])]]

    class AFactory(MsgspecFactory[A]):
        __use_examples__ = True
        __allow_none_optionals__ = False

    a = AFactory.build()
    assert a.optional in (1, 2)
    assert a.items
    assert set(a.items) <= {1001, 1002}
    assert a.mapping
    assert set(a.mapping) <= {"a", "b"}
    assert set(a.mapping.values()) <= {3, 4}


def test_use_examples_in_nested_struct() -> None:
    class Inner(Struct):
        value: Annotated[int, Meta(examples=[1, 2])]

    class Outer(Struct):
        inner: Inner
        inners: list[Inner]

    class OuterFactory(MsgspecFactory[Outer]):
        __use_examples__ = True

    outer = OuterFactory.build()
    assert outer.inner.value in (1, 2)
    assert outer.inners
    assert {inner.value for inner in outer.inners} <= {1, 2}


def test_use_examples_coverage() -> None:
    class A(Struct):
        name: Annotated[str, Meta(examples=["a", "b", "c"])]
        number: Optional[Union[Annotated[int, Meta(examples=[1, 2])], Annotated[float, Meta(examples=[3.5])]]]
        items: list[int]
        outer_most: Annotated[
            Union[Annotated[int, Meta(examples=[1, 2])], Annotated[str, Meta(examples=["x"])]],
            Meta(examples=[6, 7]),
        ]

    class AFactory(MsgspecFactory[A]):
        __use_examples__ = True

    instances = list(AFactory.coverage())
    assert {instance.name for instance in instances} == {"a", "b", "c"}
    assert {instance.number for instance in instances} == {1, 2, 3.5, None}
    assert {instance.outer_most for instance in instances} == {6, 7}
    for instance in instances:
        assert msgspec.convert(structs.asdict(instance), A) == instance
