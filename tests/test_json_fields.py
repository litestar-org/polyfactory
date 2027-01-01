from enum import Enum
from typing import Any, List, Literal, Optional, Union  # noqa: UP035

import pytest

from pydantic import VERSION, BaseModel, Json, create_model

from polyfactory.factories.pydantic_factory import ModelFactory

pytestmark = pytest.mark.skipif(VERSION.startswith("1"), reason="only for Pydantic 2")


class Color(Enum):
    RED = "red"


class Item(BaseModel):
    value: int


class NestedJson(BaseModel):
    value: Json[int]


@pytest.mark.parametrize(
    "annotation",
    [
        Json[int],
        Json[Literal["a"]],  # type: ignore[misc]
        Json[Color],
        Json[Union[int, str]],  # type: ignore[misc]
        Json[Optional[int]],  # type: ignore[misc]
        Optional[Json[int]],
        Json[Item],
        Json[NestedJson],
        Json[list[Item]],
        list[Json[int]],
        dict[str, Json[Literal["a"]]],
        Union[Json[int], None, int],
        Optional[Json[list[int]]],
        list[Json[dict[str, int]]],
    ],
)
def test_json_field_is_valid(annotation: Any) -> None:
    # Creating the model validates the value.
    model = create_model("Model", value=(annotation, ...))
    factory = ModelFactory.create_factory(model)

    assert factory.batch(20)
    assert list(factory.coverage())


def test_json_field_with_model_inside_itself() -> None:
    class Node(BaseModel):
        value: int
        children: Json[List["Node"]]  # noqa: UP006

    factory = ModelFactory.create_factory(Node)

    assert factory.build().children == []
    assert [result.children for result in factory.coverage()] == [[]]


def test_json_field_of_ignored_type() -> None:
    class Model(BaseModel):
        value: Json[int]

    class Factory(ModelFactory[Model]):
        @classmethod
        def is_ignored_type(cls, value: Any) -> bool:
            return value is int

    assert Factory.build(factory_use_construct=True).value is None
