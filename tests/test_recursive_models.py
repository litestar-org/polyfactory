from __future__ import annotations

import sys
import textwrap
from collections.abc import Iterable
from dataclasses import dataclass, field, make_dataclass
from types import ModuleType
from typing import Annotated, Any, Callable, Literal, NewType, Optional, TypeVar, Union

import pytest
from annotated_types import Len

from pydantic import BaseModel, Field
from pydantic import __version__ as pydantic_version

from polyfactory.exceptions import ParameterException
from polyfactory.factories.base import BaseFactory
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

    (covered,) = factory.coverage()
    assert covered.child is covered, "Default is not used"
    assert isinstance(covered.union_child, int)
    assert covered.optional_child is None
    assert covered.list_child == []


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


def test_coverage_of_recursive_pydantic_models() -> None:
    (result,) = ModelFactory.create_factory(PydanticNode).coverage()

    assert result.child is _Sentinel, "Default is not used"  # type: ignore[comparison-overlap]
    assert isinstance(result.union_child, int)
    assert result.optional_union_child is None
    assert result.optional_child is None
    assert result.list_child == []
    assert result.recursive_key == {}
    assert result.recursive_value == {}


@dataclass
class Employee:
    level: Literal[1, 2]
    team: Union[Team, None]  # noqa: UP007


@dataclass
class Team:
    size: Literal[3, 4]
    lead: Employee = field(default=None)  # type: ignore[assignment]


def test_coverage_of_models_that_contain_each_other() -> None:
    assert list(DataclassFactory.create_factory(Employee).coverage()) == [
        Employee(level=1, team=Team(size=3)),
        Employee(level=2, team=Team(size=4)),
        Employee(level=1, team=None),
    ]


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


@dataclass
class NodeWithLength:
    value: int
    children: Annotated[list[NodeWithLength], Len(2, 2)]
    optional_child: Optional[NodeWithLength]  # noqa: UP045
    optional_children: Optional[Annotated[list[NodeWithLength], Len(1, 1)]] = None  # noqa: UP045


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize(
    "parameters, expected",
    (
        ([{"value": -1}], [-1, 1]),
        ([{"value": -1}, {"value": -2}], [-1, -2]),
        ([{"value": -1}, {"value": -2}, {"value": -3}], [-1, -2]),
    ),
)
def test_build_parameters_of_recursive_model(
    parameters: list[dict[str, int]], expected: list[int], randomize: bool
) -> None:
    factory = DataclassFactory.create_factory(
        NodeWithLength, __randomize_collection_length__=randomize, _extra_providers={int: lambda: 1}
    )

    result = factory.build(
        children=parameters, optional_child={"children": parameters}, optional_children=[{"value": -4}]
    )

    assert result.children == [NodeWithLength(value, [], None) for value in expected]
    assert result.optional_child == NodeWithLength(1, result.children, None)
    assert result.optional_children == [NodeWithLength(-4, [], None)]


def test_coverage_with_build_parameters_of_recursive_model() -> None:
    factory = DataclassFactory.create_factory(NodeWithLength, _extra_providers={int: lambda: 1})

    results = list(factory.coverage(children=[], optional_child={"value": -1, "children": []}))

    assert results == [NodeWithLength(1, [], NodeWithLength(-1, [], None)), NodeWithLength(1, [], None)]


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


@dataclass
class NodeWithMetadata:
    list_child: list[Annotated[NodeWithMetadata, "metadata"]]
    tuple_child: tuple[Annotated[NodeWithMetadata, "metadata"], ...]
    set_child: set[Annotated[NodeWithMetadata, "metadata"]]
    dict_child: dict[str, Annotated[NodeWithMetadata, "metadata"]]
    new_type_child: list[NewTypeWithMetadata]


NewTypeWithMetadata = NewType("NewTypeWithMetadata", Annotated[NodeWithMetadata, "metadata"])


class PydanticNodeWithMetadata(BaseModel):
    tuple_child: tuple[Annotated[PydanticNodeWithMetadata, "metadata"], ...]
    dict_child: dict[str, Annotated[PydanticNodeWithMetadata, "metadata"]]


def test_recursive_model_with_metadata() -> None:
    factory = DataclassFactory.create_factory(NodeWithMetadata)
    expected = NodeWithMetadata([], (), set(), {}, [])

    assert factory.build() == expected
    assert list(factory.coverage()) == [expected]


def test_recursive_pydantic_model_with_metadata() -> None:
    factory = ModelFactory.create_factory(PydanticNodeWithMetadata)
    expected = PydanticNodeWithMetadata(tuple_child=(), dict_child={})

    assert factory.build() == expected
    assert list(factory.coverage()) == [expected]


RECURSIVE_ALIASES = textwrap.dedent(
    """
    from typing import Annotated, Literal, NewType

    from annotated_types import Len

    from pydantic import BaseModel, Field

    type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
    type Tree[T] = T | list[Tree[T]]
    type AsArgument = int | Tree[AsArgument]
    type Outer[T] = T | list[Inner[T]]
    type Inner[T] = dict[str, Outer[T]]
    type Node = tuple[str, list[Node]]
    type Linked = None | tuple[int, Linked]
    type Variadic = int | tuple[Variadic, ...]
    type NonEmpty = int | Annotated[list[NonEmpty], Len(1, 3)]
    type OptionalNonEmpty = tuple[int, Annotated[list[OptionalNonEmpty] | None, Len(1, 3)]]
    type NonEmptyMember = tuple[int, list[NonEmptyMember]] | Annotated[list[NonEmptyMember], Len(1, 3)]
    type Documented = Annotated[dict[str, Documented], "metadata"]
    type A = int | tuple[A, A] | tuple[B, B] | tuple[C, C]
    type B = tuple[A, A] | tuple[B, B] | tuple[C, C]
    type C = tuple[A, A] | tuple[B, B] | tuple[C, C]
    type Expression = tuple[Literal["not"], Expression] | tuple[Literal["value"], Atom]
    type Atom = int | tuple[Literal["("], Expression]
    type ThroughNewType = int | list[OfAlias]
    OfAlias = NewType("OfAlias", ThroughNewType)
    type ThroughModel = Model | list[ThroughModel]

    class Model(BaseModel):
        value: ThroughModel

    class Document(BaseModel):
        metadata: dict[str, Json] = Field(default_factory=dict)

    type Endless = tuple[int, Endless]
    type EndlessNonEmpty = Annotated[list[EndlessNonEmpty], Len(1, 3)]
    """
)

requires_recursive_aliases = pytest.mark.skipif(
    sys.version_info < (3, 12) or pydantic_version.startswith("1"),
    reason="PEP 695 requires Python 3.12+, and the values are validated with Pydantic v2",
)


@requires_recursive_aliases
def test_recursive_type_alias_with_base_factory(create_module: Callable[[str], ModuleType]) -> None:
    class CustomBaseFactory(ModelFactory[_TModel]):
        __is_base_factory__ = True

    class DocumentFactory(CustomBaseFactory[create_module(RECURSIVE_ALIASES).Document]):  # type: ignore[misc]
        __random_seed__ = 1

    values = [value for document in DocumentFactory.batch(200) for value in document.metadata.values()]

    assert _get_types(values) == {type(None), bool, int, float, str, list, dict}


@requires_recursive_aliases
@pytest.mark.parametrize("randomize_collection_length", [False, True])
@pytest.mark.parametrize(
    "annotation, expected_types",
    [
        ("Json", {type(None), bool, int, float, str, list, dict}),
        ("Tree[int]", {int, list}),
        ("Tree[Tree[int]]", {int, list}),
        ("AsArgument", {int, list}),
        ("Outer[int]", {int, list}),
        ("Node", {tuple}),
        ("Linked", {type(None)}),
        ("Variadic", {int, tuple}),
        ("NonEmpty", {int}),
        ("OptionalNonEmpty", {tuple}),
        ("NonEmptyMember", {tuple}),
        ("Documented", {dict}),
        ("A", {int}),
        ("Expression", {tuple}),
        ("ThroughNewType", {int, list}),
    ],
)
def test_recursive_type_alias(
    create_module: Callable[[str], ModuleType],
    annotation: str,
    expected_types: set[type],
    randomize_collection_length: bool,
) -> None:
    from pydantic import TypeAdapter  # noqa: PLC0415

    alias = eval(annotation, vars(create_module(RECURSIVE_ALIASES)))
    factory: type[BaseFactory[Any]] = DataclassFactory.create_factory(
        make_dataclass("Example", [("value", alias)]),
        __random_seed__=1,
        __randomize_collection_length__=randomize_collection_length,
        __min_collection_length__=1,
        __max_collection_length__=3,
    )

    adapter: TypeAdapter[Any] = TypeAdapter(alias)
    for results in (factory.batch(100), list(factory.coverage())):
        assert _get_types(result.value for result in results) == expected_types
        for result in results:
            adapter.validate_python(result.value)


@requires_recursive_aliases
def test_recursive_type_alias_through_model(create_module: Callable[[str], ModuleType]) -> None:
    module = create_module(RECURSIVE_ALIASES)

    assert isinstance(ModelFactory.create_factory(module.Model).build().value, list)


@requires_recursive_aliases
@pytest.mark.parametrize("alias", ["Endless", "EndlessNonEmpty"])
def test_recursive_type_alias_without_values(create_module: Callable[[str], ModuleType], alias: str) -> None:
    factory: type[BaseFactory[Any]] = DataclassFactory.create_factory(
        make_dataclass("Example", [("value", getattr(create_module(RECURSIVE_ALIASES), alias))])
    )

    with pytest.raises(ParameterException, match="always contains itself"):
        factory.build()
    with pytest.raises(ParameterException, match="always contains itself"):
        list(factory.coverage())


_T = TypeVar("_T")
_TModel = TypeVar("_TModel", bound=BaseModel)


def _get_types(items: Iterable[_T]) -> set[type[_T]]:
    return {type(item) for item in items}
