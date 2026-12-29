from __future__ import annotations

import copy
import warnings
from typing import Annotated, Any, Union

import pytest
from annotated_types import Gt, MinLen

from polyfactory.factories.pydantic_factory import PydanticFieldMeta
from polyfactory.field_meta import FieldMeta


def test_replace_returns_changed_copy() -> None:
    field_meta = FieldMeta.from_type(int, name="a", default=1, constraints={"gt": 1}, examples=[2], required=False)

    replaced = field_meta.replace(name="b", default=3)

    assert (field_meta.name, field_meta.default) == ("a", 1)
    assert (replaced.name, replaced.default) == ("b", 3)
    assert replaced.annotation is int
    assert replaced.constraints == {"gt": 1}
    assert replaced.examples == [2]
    assert replaced.required is False


def test_replace_annotation_updates_type_args_and_children() -> None:
    field_meta = FieldMeta.from_type(list[int], name="a", constraints={"min_length": 2})
    assert field_meta.type_args == (int,)

    replaced = field_meta.replace(annotation=list[Annotated[str, MinLen(3)]])

    assert replaced.constraints == {"min_length": 2}
    assert replaced.type_args == (Annotated[str, MinLen(3)],)
    assert replaced.children
    assert replaced.children[0].constraints == {"min_length": 3}
    assert field_meta.children
    assert field_meta.children[0].annotation is int


@pytest.mark.parametrize(("constraints", "expected"), [({}, {}), (None, {"gt": 1}), ({"lt": 5}, {"lt": 5})])
def test_replace_constraints(constraints: Any, expected: Any) -> None:
    field_meta = FieldMeta.from_type(Annotated[Union[int, float], Gt(1)], name="a")

    replaced = field_meta.replace(constraints=constraints)

    assert replaced.constraints == expected
    assert replaced.children
    assert [child.constraints or {} for child in replaced.children] == [expected, expected]


def test_replace_unknown_attribute() -> None:
    with pytest.raises(TypeError, match="unknown"):
        FieldMeta.from_type(int).replace(unknown=1)  # type: ignore[call-arg]


@pytest.mark.parametrize("attribute", ["annotation", "constraints", "default", "examples", "name", "required"])
def test_setting_attribute_is_deprecated(attribute: str) -> None:
    field_meta = FieldMeta.from_type(int, name="a")

    with pytest.warns(DeprecationWarning, match=f"FieldMeta.{attribute}") as record:
        setattr(field_meta, attribute, None)

    assert record[0].filename == __file__
    assert getattr(field_meta, attribute) is None


def test_giving_children_is_deprecated() -> None:
    children = [FieldMeta.from_type(int)]

    assigned = FieldMeta.from_type(list[int])

    with pytest.warns(DeprecationWarning, match="children") as record:
        pydantic = PydanticFieldMeta(name="a", annotation=list, children=children)
        created = FieldMeta(name="a", annotation=list, children=children)
        parsed = FieldMeta.from_type(list[int], children=children)
        assigned.children = children

    assert [warning.filename for warning in record] == [__file__] * 4
    assert pydantic.children is created.children is parsed.children is assigned.children is children


def test_creating_and_copying_does_not_warn() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        field_meta = FieldMeta.from_type(Annotated[Union[list[int], str], MinLen(1)], name="a")
        copied = copy.copy(field_meta)
        deep_copied = copy.deepcopy(field_meta)

    assert copied.children is field_meta.children
    assert deep_copied.annotation == field_meta.annotation


@pytest.mark.parametrize("changes", [{"name": "b"}, {"default": None}, {"constraints": {"min_length": 2}}])
def test_replace_keeps_children(changes: Any) -> None:
    # Not every child can be created from the annotation, e.g. those of Pydantic v1 constrained types.
    field_meta = FieldMeta.from_type(list[int], name="a")
    field_meta._children = [FieldMeta.from_type(int, constraints={"gt": 5})]

    assert field_meta.replace(**changes).children is field_meta.children


def test_subclass_with_own_children_and_class_default() -> None:
    class CustomFieldMeta(FieldMeta):
        examples = None

        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.children = [FieldMeta.from_type(str)]

    with pytest.warns(DeprecationWarning) as record:
        field_meta = CustomFieldMeta.from_type(list[int])

    assert ["children" in str(warning.message) for warning in record] == [True]
    assert field_meta.children
    assert field_meta.children[0].annotation is str
