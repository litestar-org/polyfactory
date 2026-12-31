from __future__ import annotations

from collections.abc import Hashable, Mapping
from dataclasses import asdict
from typing import TYPE_CHECKING, Any, Literal, TypedDict, cast

from typing_extensions import deprecated, get_args, get_origin

from polyfactory.constants import TYPE_MAPPING
from polyfactory.utils.deprecation import check_for_deprecated_parameters
from polyfactory.utils.helpers import (
    get_annotation_metadata,
    is_dataclass_instance,
    unwrap_annotated,
    unwrap_new_type,
    unwrap_to_type,
)
from polyfactory.utils.normalize_type import normalize_type
from polyfactory.utils.predicates import is_annotated, is_optional, is_type_alias, is_union
from polyfactory.utils.types import NoneType

if TYPE_CHECKING:
    import datetime
    from collections.abc import Sequence
    from decimal import Decimal
    from random import Random
    from re import Pattern

    from typing_extensions import NotRequired, Self, Unpack


class Null:
    """Sentinel class for empty values"""


class UrlConstraints(TypedDict):
    max_length: NotRequired[int]
    allowed_schemes: NotRequired[list[str]]
    host_required: NotRequired[bool]
    default_host: NotRequired[str]
    default_port: NotRequired[int]
    default_path: NotRequired[str]


class Constraints(TypedDict):
    """Metadata regarding a type constraints, if any"""

    allow_inf_nan: NotRequired[bool]
    decimal_places: NotRequired[int]
    ge: NotRequired[int | float | Decimal]
    gt: NotRequired[int | float | Decimal]
    item_type: NotRequired[Any]
    le: NotRequired[int | float | Decimal]
    lower_case: NotRequired[bool]
    lt: NotRequired[int | float | Decimal]
    max_digits: NotRequired[int]
    max_length: NotRequired[int]
    min_length: NotRequired[int]
    multiple_of: NotRequired[int | float | Decimal]
    path_type: NotRequired[Literal["file", "dir", "new"]]
    pattern: NotRequired[str | Pattern]
    tz: NotRequired[datetime.tzinfo]
    unique_items: NotRequired[bool]
    upper_case: NotRequired[bool]
    url: NotRequired[UrlConstraints]
    uuid_version: NotRequired[Literal[1, 3, 4, 5]]


class FieldMetaChanges(TypedDict, total=False):
    """The attributes that :meth:`FieldMeta.replace` can change."""

    annotation: Any
    constraints: Constraints | None
    default: Any
    examples: list[Any] | None
    name: str
    required: bool


_CHILDREN_INFO = (
    "Use 'FieldMeta.from_type' with their constraints in the annotation instead, e.g. 'list[Annotated[int, Gt(1)]]'"
)


class FieldMeta:
    """Factory field metadata container. This class is used to store the data about a field of a factory's model."""

    __slots__ = (
        "__dict__",
        "_children",
        "annotation",
        "constraints",
        "default",
        "examples",
        "name",
        "random",
        "raw_annotation",
    )

    annotation: Any
    random: Random
    default: Any
    name: str
    constraints: Constraints | None
    examples: list[Any] | None
    raw_annotation: Any

    def __init__(
        self,
        *,
        name: str,
        annotation: Any,
        default: Any = Null,
        children: list[FieldMeta] | None = None,
        constraints: Constraints | None = None,
        examples: list[Any] | None = None,
        required: bool = True,
        raw_annotation: Any = Null,
    ) -> None:
        """Create a factory field metadata instance."""
        if children is not None:
            check_for_deprecated_parameters(
                "3.6", parameters=(("children", children),), removal_in="4.0", info=_CHILDREN_INFO
            )

        self.annotation = annotation
        # The annotation before normalize_type, so a provider registered for a type alias still matches.
        self.raw_annotation = annotation if raw_annotation is Null else raw_annotation
        self._children = children
        self.default = default
        self.name = name
        self.constraints = constraints
        self.examples = examples
        self.required = required

    @property
    def children(self) -> list[FieldMeta] | None:
        """The field metas of the annotation's type arguments, if any."""
        return self._children

    @children.setter
    @deprecated(
        "Setting 'FieldMeta.children' is deprecated since polyfactory 3.6 and will be an error in v4. "
        "Use 'FieldMeta.replace' with their constraints in the annotation instead, "
        "e.g. 'list[Annotated[int, Gt(1)]]'"
    )
    def children(self, children: list[FieldMeta] | None) -> None:
        self._children = children

    @property
    def type(self) -> Any:
        """The type inside any ``NewType``, ``Annotated`` and type alias. A union is kept whole."""
        return unwrap_to_type(self.annotation)

    @property
    def is_optional(self) -> bool:
        """Whether the value can be ``None``."""
        return is_optional(self.type)

    def __repr__(self) -> str:
        """Return a string representation of the field meta."""
        return f"FieldMeta(name={self.name!r}, annotation={self.annotation!r}, default={self.default!r}, children={self.children!r}, constraints={self.constraints!r})"

    @property
    def type_args(self) -> tuple[Any, ...]:
        """Return the normalized type args of the annotation, if any.

        :returns: a tuple of types.
        """
        return tuple(
            TYPE_MAPPING.get(arg, arg) if isinstance(arg, Hashable) else arg  # type: ignore[call-overload]
            for arg in get_args(self.type)
        )

    @classmethod
    def from_type(
        cls,
        annotation: Any,
        name: str = "",
        default: Any = Null,
        constraints: Constraints | None = None,
        children: list[FieldMeta] | None = None,
        required: bool = True,
        examples: list[Any] | None = None,
    ) -> Self:
        """Builder method to create a FieldMeta from a type annotation.

        :param annotation: A type annotation.
        :param name: Field name
        :param default: Default value, if any.
        :param constraints: A dictionary of constraints, if any. If ``None``, they are read from the annotation.
        :param children: Deprecated. Children are created from the annotation.
        :param examples: A list of example values, if any.

        :returns: A field meta instance.
        """
        if children is not None:
            check_for_deprecated_parameters(
                "3.6", parameters=(("children", children),), removal_in="4.0", info=_CHILDREN_INFO
            )

        raw_input = annotation
        annotation = normalize_type(annotation)
        # Only an alias differs from what it normalizes to, and only that is worth remembering.
        raw_annotation = raw_input if is_type_alias(raw_input) else annotation
        annotated = is_annotated(annotation)
        if metadata := get_annotation_metadata(annotation):
            if constraints is None:
                constraints = cls.parse_constraints(cls.get_constraints_metadata(annotation))
            if examples is None:
                examples = cls.parse_examples(metadata)

        # annotations can take many forms: Optional, an Annotated type, or anything with __args__
        # in order to normalize the annotation, we need to unwrap the annotation.
        if not annotated and (origin := get_origin(annotation)) and origin in TYPE_MAPPING:
            container = TYPE_MAPPING[origin]
            # `typing.List` without arguments has an origin, but is just `list`.
            annotation = container[get_args(annotation)] if hasattr(annotation, "__args__") else container  # type: ignore[index]

        field = cls(
            annotation=annotation,
            name=name,
            default=default,
            constraints=constraints,
            examples=examples,
            required=required,
            raw_annotation=raw_annotation,
        )

        children = children or field._children
        if not children and (type_args := field.type_args):
            # normalize_type unwraps type alias arguments inside unions (Optional[Alias] and, on 3.14+, Alias | None).
            # Keep the un-normalized arguments so each child retains raw_annotation for provider lookup.
            if is_union(raw_input):
                raw_args = tuple(
                    TYPE_MAPPING.get(arg, arg) if isinstance(arg, Hashable) else arg  # type: ignore[call-overload]
                    for arg in get_args(raw_input)
                )
                if len(raw_args) == len(type_args):
                    type_args = raw_args
            children = [
                cls.from_type(annotation=unwrap_new_type(arg), name=name) for arg in type_args if arg is not NoneType
            ]
            if constraints and is_union(field.type):
                # Constraints on a union apply to each of its members, under the member's own.
                children = [
                    cls.from_type(
                        annotation=child.raw_annotation,
                        name=name,
                        constraints={**constraints, **(child.constraints or {})},
                    )
                    for child in children
                ]
        field._children = children
        return field

    def replace(self, **changes: Unpack[FieldMetaChanges]) -> Self:
        """Create a copy of this field meta with some attributes changed.

        Constraints and examples are kept when only the annotation changes. Pass ``None`` to read them from the
        annotation, or ``constraints={}`` for no constraints.

        The copy is created with :meth:`from_type`, so subclasses with other attributes need to override this.

        :param changes: The attributes to change.

        :returns: A new field meta instance.
        """
        values = {name: getattr(self, name) for name in FieldMetaChanges.__annotations__}
        field = self.from_type(**{**values, **changes})
        # Only the annotation, and constraints on a union, affect the children.
        constrains_union = "constraints" in changes and is_union(self.type)
        if "annotation" not in changes:
            field.raw_annotation = self.raw_annotation
            if not constrains_union:
                field._children = self._children
        return field

    @classmethod
    def parse_constraints(cls, metadata: Sequence[Any]) -> "Constraints":
        constraints = {}

        for value in metadata:
            if is_annotated(value):
                _, inner_metadata = unwrap_annotated(value)
                constraints.update(cast("dict[str, Any]", cls.parse_constraints(metadata=inner_metadata)))
            elif func := getattr(value, "func", None):
                if func is str.islower:
                    constraints["lower_case"] = True
                elif func is str.isupper:
                    constraints["upper_case"] = True
                elif func is str.isascii:
                    constraints["pattern"] = "[[:ascii:]]"
                elif func is str.isdigit:
                    constraints["pattern"] = "[[:digit:]]"
            elif is_dataclass_instance(value) and (value_dict := asdict(value)) and ("allowed_schemes" in value_dict):
                constraints["url"] = {k: v for k, v in value_dict.items() if v is not None}
            # This is to support `Constraints`, but we can't do a isinstance with `Constraints` since isinstance
            # checks with `TypedDict` is not supported.
            elif isinstance(value, Mapping):
                constraints.update(value)
            else:
                constraints.update(
                    {
                        k: v
                        for k, v in {
                            "allow_inf_nan": getattr(value, "allow_inf_nan", None),
                            "decimal_places": getattr(value, "decimal_places", None),
                            "ge": getattr(value, "ge", None),
                            "gt": getattr(value, "gt", None),
                            "item_type": getattr(value, "item_type", None),
                            "le": getattr(value, "le", None),
                            "lower_case": getattr(value, "to_lower", None),
                            "lt": getattr(value, "lt", None),
                            "max_digits": getattr(value, "max_digits", None),
                            "max_length": getattr(value, "max_length", getattr(value, "max_length", None)),
                            "min_length": getattr(value, "min_length", getattr(value, "min_items", None)),
                            "multiple_of": getattr(value, "multiple_of", None),
                            "path_type": getattr(value, "path_type", None),
                            "pattern": getattr(value, "regex", getattr(value, "pattern", None)),
                            "tz": getattr(value, "tz", None),
                            "unique_items": getattr(value, "unique_items", None),
                            "upper_case": getattr(value, "to_upper", None),
                            "uuid_version": getattr(value, "uuid_version", None),
                        }.items()
                        if v is not None
                    },
                )
        return cast("Constraints", constraints)

    @classmethod
    def parse_examples(cls, metadata: Sequence[Any]) -> list[Any] | None:
        """Get the example values from the given annotation metadata.

        Any metadata object with a non-empty ``examples`` list attribute is supported,
        e.g. ``msgspec.Meta`` or ``pydantic.Field``. If several are given, the last one wins.

        :param metadata: A list of annotation metadata.

        :returns: A list of example values, if any.
        """
        examples = None
        for value in metadata:
            if isinstance(value_examples := getattr(value, "examples", None), list) and value_examples:
                examples = value_examples
        return examples

    @classmethod
    def get_constraints_metadata(cls, annotation: Any) -> Sequence[Any]:
        """Get the metadatas of the constraints from the given annotation.

        :param annotation: A type annotation.
        :param random: An instance of random.Random.

        :returns: A list of the metadata in the annotation.
        """

        return get_annotation_metadata(annotation)
