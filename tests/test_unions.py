from dataclasses import dataclass, make_dataclass
from enum import Enum
from typing import Annotated, Any, ForwardRef, Literal, NewType, Optional, Union

import msgspec
import pytest
from annotated_types import Ge, Le
from typing_extensions import TypeAliasType

from pydantic import VERSION, BaseModel, create_model

from polyfactory.factories import DataclassFactory
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.field_meta import FieldMeta


class Color(Enum):
    RED = "red"


@dataclass
class Item:
    value: int


MaybeInt = TypeAliasType("MaybeInt", Optional[int])
AliasOfMaybeInt = TypeAliasType("AliasOfMaybeInt", MaybeInt)
MaybeId = NewType("MaybeId", Optional[int])  # type: ignore[valid-newtype]
IntOrStr = NewType("IntOrStr", Union[int, str])  # type: ignore[valid-newtype]
Ints = NewType("Ints", list[int])

WRAPPED_OPTIONALS = [
    AliasOfMaybeInt,
    MaybeId,
    Annotated[Optional[int], "metadata"],
    Annotated[MaybeId, "metadata"],
    Optional[AliasOfMaybeInt],
    Optional[MaybeId],
    Optional[Annotated[Optional[int], "metadata"]],
    Optional[Annotated[Optional[MaybeInt], "metadata"]],
]


def _factory(annotation: Any, **config: Any) -> Any:
    factory: Any = DataclassFactory.create_factory(make_dataclass("Model", [("value", annotation)]), **config)
    factory.seed_random(1)
    return factory


def _types(factory: Any) -> set[type]:
    return {type(result.value) for result in factory.batch(200)}


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        (Union[Literal["a"], int, None], {str, int, type(None)}),
        (Union[Color, int, None], {Color, int, type(None)}),
        (Annotated[Union[int, str, None], "metadata"], {int, str, type(None)}),
        (Annotated[Optional[list[Item]], "metadata"], {list, type(None)}),
        (IntOrStr, {int, str}),
    ],
)
def test_every_member_is_built(annotation: Any, expected: set[type]) -> None:
    assert _types(_factory(annotation)) == expected


class PydanticItem(BaseModel):
    value: int


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        (Union[Literal["a"], int, None], {str, int, type(None)}),
        (Annotated[Optional[list[PydanticItem]], "metadata"], {list, type(None)}),
    ],
)
def test_every_member_is_built_pydantic(annotation: Any, expected: set[type]) -> None:
    model = create_model("Model", value=(annotation, ...))

    assert _types(ModelFactory.create_factory(model)) == expected


def test_new_type_of_collection_has_items() -> None:
    (item,) = _factory(Ints).build().value

    assert isinstance(item, int)


@pytest.mark.parametrize("annotation", WRAPPED_OPTIONALS)
def test_wrapped_optional_can_be_none(annotation: Any) -> None:
    assert _types(_factory(annotation)) == {int, type(None)}


@pytest.mark.parametrize("annotation", WRAPPED_OPTIONALS)
def test_wrapped_optional_is_not_none_if_disabled(annotation: Any) -> None:
    assert _types(_factory(annotation, __allow_none_optionals__=False)) == {int}


def test_examples_of_nested_optional_are_used() -> None:
    annotation = Optional[Annotated[Optional[int], msgspec.Meta(examples=[-1])]]

    values = {result.value for result in _factory(annotation, __use_examples__=True).batch(100)}

    assert values == {-1, None}


@dataclass
class Node:
    annotated: Annotated[Optional["Node"], "metadata"]
    member: Optional[Annotated["Node", "metadata"]]
    nested: Optional[Annotated[Optional["Node"], "metadata"]]
    new_type: "MaybeNode"
    union: Union[Annotated["Node", "metadata"], int]


MaybeNode = NewType("MaybeNode", Optional[Node])  # type: ignore[valid-newtype]


def test_recursive_model_in_union_is_left_out() -> None:
    node: Any = DataclassFactory.create_factory(Node, __allow_none_optionals__=False).build()

    assert (node.annotated, node.member, node.nested, node.new_type) == (None, None, None, None)
    assert isinstance(node.union, int)


class PydanticNode(BaseModel):
    child: Annotated[Optional["PydanticNode"], "metadata"]
    union: Union[Annotated["PydanticNode", "metadata"], int]


@pytest.mark.skipif(VERSION.startswith("1"), reason="v1 does not resolve forward references inside Annotated")
def test_recursive_pydantic_model_in_union_is_left_out() -> None:
    node = ModelFactory.create_factory(PydanticNode, __allow_none_optionals__=False).build()

    assert node.child is None
    assert isinstance(node.union, int)


def test_recursive_model_in_optional_without_children() -> None:
    class Factory(DataclassFactory[Item]):
        __allow_none_optionals__ = False

        @classmethod
        def get_model_fields(cls) -> list[FieldMeta]:
            return [FieldMeta(name="value", annotation=Optional[Item])]

    assert Factory.build().value is None


def _forward_reference_factory(field_meta: FieldMeta, target: Any) -> Any:
    class Factory(DataclassFactory[Item]):
        __forward_references__ = {"Later": target}

        @classmethod
        def get_model_fields(cls) -> list[FieldMeta]:
            return [field_meta]

    Factory.seed_random(1)
    return Factory


@pytest.mark.parametrize(
    ("annotation", "target", "expected"),
    [
        (ForwardRef("Later"), Union[int, str], {int, str}),
        (ForwardRef("Later"), Optional[int], {int, type(None)}),
        (Optional[ForwardRef("Later")], Item, {type(None)}),
        (Union[ForwardRef("Later"), int], Item, {int}),
    ],
)
def test_forward_reference_to_union_or_recursive_model(annotation: Any, target: Any, expected: set[type]) -> None:
    assert _types(_forward_reference_factory(FieldMeta.from_type(annotation, name="value"), target)) == expected


@pytest.mark.parametrize(
    ("annotation", "target", "expected"),
    [
        (ForwardRef("Later"), list[int], [[int]]),
        (list[ForwardRef("Later")], list[int], [[[int]]]),  # type: ignore[misc]
        (ForwardRef("Later"), Union[int, str], [int, str]),
        (Optional[ForwardRef("Later")], Union[int, str], [int, str, type(None)]),
    ],
)
def test_coverage_of_forward_reference(annotation: Any, target: Any, expected: list[Any]) -> None:
    def get_shape(value: Any) -> Any:
        return [get_shape(item) for item in value] if isinstance(value, list) else type(value)

    factory = _forward_reference_factory(FieldMeta.from_type(annotation, name="value"), target)

    assert [get_shape(result.value) for result in factory.coverage()] == expected


def test_forward_reference_keeps_constraints() -> None:
    field_meta = FieldMeta.from_type(Annotated[ForwardRef("Later"), Ge(5), Le(6)], name="value")

    assert {result.value for result in _forward_reference_factory(field_meta, int).batch(50)} == {5, 6}


@pytest.mark.parametrize(
    ("annotation", "expected"), [(int, int), (Ints, list[int]), *((a, Optional[int]) for a in WRAPPED_OPTIONALS[:4])]
)
def test_field_meta_type(annotation: Any, expected: Any) -> None:
    field_meta = FieldMeta.from_type(annotation)

    assert field_meta.type == expected
    assert field_meta.is_optional is (expected == Optional[int])


def test_replace_constraints_of_optional() -> None:
    field_meta = FieldMeta.from_type(Optional[int]).replace(constraints={"ge": 1})

    assert field_meta.children
    assert field_meta.children[0].constraints == {"ge": 1}


@dataclass
class Other:
    name: str


@dataclass
class Linked:
    value: int
    next: Optional["Linked"]


@dataclass
class LinkedOrOther:
    value: int
    next: Union["LinkedOrOther", Other, None]


def test_values_passed_for_optional_model_inside_itself() -> None:
    factory = DataclassFactory.create_factory(Linked)

    result = factory.build(next={"next": {"value": 3}})

    assert result.next
    assert result.next.next
    assert result.next.next.value == 3


def test_values_passed_for_another_model_in_union() -> None:
    factory = DataclassFactory.create_factory(LinkedOrOther)

    for _ in range(20):
        assert factory.build(next={"name": "a"}).next == Other("a")


def test_unknown_values_passed_for_optional_model_inside_itself() -> None:
    with pytest.raises(TypeError, match="unexpected keyword argument 'unknown'"):
        DataclassFactory.create_factory(Linked).build(next={"unknown": 3})
