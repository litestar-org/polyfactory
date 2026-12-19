from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, TypeVar, Union

import pytest

from pydantic import BaseModel, Field
from pydantic import __version__ as pydantic_version

from polyfactory.factories.dataclass_factory import DataclassFactory
from polyfactory.factories.pydantic_factory import ModelFactory


class _Sentinel: ...


@dataclass
class Node:
    value: int
    union_child: Union[Node, int]  # noqa: UP007
    list_child: list[Node]
    optional_child: Union[Node, None]  # noqa: UP007
    child: Node = field(default=_Sentinel)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        # Emulate recursive models set by external init, e.g. ORM relationships
        if self.child is _Sentinel:  # type: ignore[comparison-overlap]
            self.child = self


def test_recursive_model() -> None:
    factory = DataclassFactory.create_factory(Node)

    result = factory.build()
    assert result.child is result, "Default is not used"
    assert isinstance(result.union_child, int)
    assert result.optional_child is None
    assert result.list_child == []

    assert factory.build(child={"child": None}).child.child is None


class PydanticNode(BaseModel):
    value: int
    union_child: Union[PydanticNode, int]  # noqa: UP007
    list_child: list[PydanticNode]
    optional_union_child: Union[PydanticNode, None]  # noqa: UP007
    optional_child: Union[PydanticNode, None]  # noqa: UP007
    child: PydanticNode = Field(default=_Sentinel)  # type: ignore[assignment]
    recursive_key: dict[PydanticNode, Any]
    recursive_value: dict[str, PydanticNode]


@pytest.mark.parametrize("factory_use_construct", (True, False))
def test_recursive_pydantic_models(factory_use_construct: bool) -> None:
    factory = ModelFactory.create_factory(PydanticNode)

    result = factory.build(factory_use_construct)
    assert result.child is _Sentinel, "Default is not used"  # type: ignore[comparison-overlap]
    assert isinstance(result.union_child, int)
    assert result.optional_union_child is None
    assert result.optional_child is None
    assert result.list_child == []
    assert result.recursive_key == {}
    assert result.recursive_value == {}


@dataclass
class Author:
    name: str
    books: list[Book]


_DEFAULT_AUTHOR = Author(name="default", books=[])


@dataclass
class Book:
    name: str
    author: Author = field(default_factory=lambda: _DEFAULT_AUTHOR)


def test_recursive_list_model() -> None:
    factory = DataclassFactory.create_factory(Author)
    assert factory.build().books[0].author is _DEFAULT_AUTHOR
    assert factory.build(books=[]).books == []

    book_factory = DataclassFactory.create_factory(Book)
    assert book_factory.build().author.books == []
    assert book_factory.build(author=None).author is None


@pytest.mark.skipif(pydantic_version.startswith("1"), reason="Pydantic v2+ is required for JsonValue")
def test_recursive_type_annotation() -> None:
    from pydantic import JsonValue  # noqa: PLC0415

    class RecursiveTypeModel(BaseModel):
        json_value: JsonValue

    factory = ModelFactory.create_factory(RecursiveTypeModel)
    results = factory.batch(50)

    valid_types = {int, str, bool, float, dict, list, type(None)}

    assert _get_types(result.json_value for result in results) == valid_types
    assert _get_types(result.json_value for result in factory.coverage()) == valid_types


RecursiveType = Union[list["RecursiveType"], int]


def test_recursive_model_with_forward_ref() -> None:
    @dataclass
    class RecursiveTypeModel:
        json_value: RecursiveType

    factory = DataclassFactory.create_factory(
        RecursiveTypeModel,
        __forward_references__={"RecursiveType": int},
    )
    results = factory.batch(50)

    valid_types = {int, list}

    assert _get_types(result.json_value for result in results) == valid_types
    assert _get_types(result.json_value for result in factory.coverage()) == valid_types


_T = TypeVar("_T")


def _get_types(items: Iterable[_T]) -> set[type[_T]]:
    return {type(item) for item in items}


@dataclass
class ExplicitDataclassNode:
    value: int
    child: Union[ExplicitDataclassNode, None] = None  # noqa: UP007


class ExplicitPydanticNode(BaseModel):
    value: int
    child: Union[ExplicitPydanticNode, None] = None  # noqa: UP007


def test_explicit_recursive_dataclass_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = DataclassFactory.create_factory(ExplicitDataclassNode, value=1)
    monkeypatch.setattr(factory, "child", factory, raising=False)

    assert factory.build().child is None
    assert all(node.child is None for node in factory.batch(2))
    assert [node.child for node in factory.coverage()] == [None]

    supplied = factory.build(value=2, child=None)
    assert factory.build(child=supplied).child is supplied
    nested = factory.build(child={"value": 3})
    assert nested.child is not None
    assert nested.child.value == 3
    assert nested.child.child is None
    assert [node.child for node in factory.coverage(child={"value": 3})] == [nested.child]


def test_explicit_recursive_pydantic_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = ModelFactory.create_factory(ExplicitPydanticNode, value=1)
    monkeypatch.setattr(factory, "child", factory, raising=False)

    assert factory.build().child is None
    assert all(node.child is None for node in factory.batch(2))
    assert [node.child for node in factory.coverage()] == [None]


def test_explicit_recursive_dataclass_factory_distinct_child_factory() -> None:
    child_factory = DataclassFactory.create_factory(ExplicitDataclassNode, value=2, child=None)
    factory = DataclassFactory.create_factory(ExplicitDataclassNode, value=1, child=child_factory)
    expected = ExplicitDataclassNode(value=1, child=ExplicitDataclassNode(value=2))

    assert factory.build() == expected
    assert list(factory.coverage()) == [expected]


@dataclass
class ExplicitCollectionNode:
    children: list[ExplicitCollectionNode]


def test_explicit_recursive_dataclass_factory_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = DataclassFactory.create_factory(ExplicitCollectionNode)
    monkeypatch.setattr(factory, "children", factory, raising=False)

    assert factory.build().children == []
    assert [node.children for node in factory.coverage()] == [[]]

    nested = factory.build(children=[{}])
    assert nested.children == [ExplicitCollectionNode(children=[])]
    assert list(factory.coverage(children=[{}])) == [nested]


def test_explicit_recursive_dataclass_factory_default(monkeypatch: pytest.MonkeyPatch) -> None:
    book_factory = DataclassFactory.create_factory(Book, name="book")
    author_factory = DataclassFactory.create_factory(Author, name="author", books=book_factory)
    monkeypatch.setattr(book_factory, "author", author_factory, raising=False)

    assert author_factory.build(books=[{}]).books[0].author is _DEFAULT_AUTHOR
    assert [author.books[0].author for author in author_factory.coverage(books=[{}])] == [_DEFAULT_AUTHOR]


@dataclass
class ExplicitParent:
    left: ExplicitChild
    right: ExplicitChild


@dataclass
class ExplicitChild:
    value: int
    parent: Union[ExplicitParent, None] = None  # noqa: UP007


def test_explicit_recursive_dataclass_factory_siblings(monkeypatch: pytest.MonkeyPatch) -> None:
    child_factory = DataclassFactory.create_factory(ExplicitChild, value=7)
    parent_factory = DataclassFactory.create_factory(ExplicitParent, left=child_factory, right=child_factory)
    monkeypatch.setattr(child_factory, "parent", parent_factory, raising=False)

    for result in [parent_factory.build(), *parent_factory.coverage()]:
        assert result.left.value == result.right.value == 7
        assert result.left is not result.right
        assert result.left.parent is result.right.parent is None


def test_explicit_nested_factory_coverage_without_kwargs(monkeypatch: pytest.MonkeyPatch) -> None:
    def coverage(cls: type[DataclassFactory[ExplicitChild]]) -> Iterator[ExplicitChild]:
        yield ExplicitChild(value=17)

    child_factory = DataclassFactory.create_factory(ExplicitChild)
    monkeypatch.setattr(child_factory, "coverage", classmethod(coverage))
    parent_factory = DataclassFactory.create_factory(ExplicitParent, left=child_factory, right=ExplicitChild(value=2))

    expected = ExplicitParent(left=ExplicitChild(value=17), right=ExplicitChild(value=2))
    assert list(parent_factory.coverage()) == [expected]


def test_delegating_child_coverage_keeps_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    child_factory = DataclassFactory.create_factory(ExplicitChild, value=7)
    parent_factory = DataclassFactory.create_factory(ExplicitParent, left=child_factory, right=ExplicitChild(value=2))
    original = child_factory.coverage

    def coverage(cls: type[DataclassFactory[ExplicitChild]]) -> Iterator[ExplicitChild]:
        yield from original()

    monkeypatch.setattr(child_factory, "parent", parent_factory, raising=False)
    monkeypatch.setattr(child_factory, "coverage", classmethod(coverage))
    expected = ExplicitParent(left=ExplicitChild(value=7), right=ExplicitChild(value=2))
    assert list(parent_factory.coverage()) == [expected]
