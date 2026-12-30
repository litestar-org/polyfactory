from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import is_dataclass
from typing import Annotated, Any

from typing_extensions import get_args, get_origin

from polyfactory.constants import TYPE_MAPPING
from polyfactory.utils.normalize_type import normalize_type
from polyfactory.utils.predicates import (
    is_annotated,
    is_new_type,
    is_optional,
    is_safe_subclass,
    is_type_alias,
    is_union,
)
from polyfactory.utils.types import NoneType


def unwrap_new_type(annotation: Any) -> Any:
    """Return base type if given annotation is a type derived with NewType, otherwise annotation.

    :param annotation: A type annotation, possibly one created using 'types.NewType'

    :returns: The unwrapped annotation.
    """
    while is_new_type(annotation):
        annotation = annotation.__supertype__

    return annotation


def unwrap_optional(annotation: Any) -> Any:
    """Unwraps optional union types - recursively.

    :param annotation: A type annotation, possibly an optional union.

    :returns: A type annotation
    """
    while is_optional(annotation):
        annotation = next(arg for arg in get_args(annotation) if arg not in (NoneType, None))
    return annotation


def unwrap_annotation(annotation: Any) -> Any:
    """Unwraps an annotation.

    :param annotation: A type annotation.

    :returns: The unwrapped annotation.

    """
    while is_optional(annotation) or is_new_type(annotation) or is_annotated(annotation) or is_type_alias(annotation):
        if is_new_type(annotation):
            annotation = unwrap_new_type(annotation)
        elif is_optional(annotation):
            annotation = unwrap_optional(annotation)
        elif is_annotated(annotation):
            annotation = unwrap_annotated(annotation)[0]
        elif is_type_alias(annotation):
            annotation = annotation.__value__

    return annotation


def unwrap_to_type(annotation: Any) -> Any:
    """Look through NewTypes, ``Annotated`` and type aliases. Unlike ``unwrap_annotation``, this keeps ``Optional``.

    :param annotation: A type annotation.

    :returns: The type it stands for.
    """
    # A shortcut for classes, as most fields are.
    while not isinstance(annotation, type):
        origin = get_origin(annotation)
        if origin is Annotated:
            annotation = get_args(annotation)[0]
        elif is_type_alias(origin) or is_type_alias(annotation):
            annotation = normalize_type(annotation)
        elif is_new_type(annotation):
            annotation = unwrap_new_type(annotation)
        else:
            break
    return annotation


def flatten_annotation(annotation: Any) -> list[Any]:
    """Flattens an annotation into an array of possible types. For example:

    * Union[str, int] → [str, int]
    * Optional[str] → [str, None]
    * Union[str, Optional[int]] → [str, int, None]
    * NewType('UserId', int) → [int]
    * TypeAliasType('Alias', int) → [int]

    :param annotation: A type annotation.

    :returns: The flattened annotations.
    """
    annotation = unwrap_to_type(annotation)
    if not is_union(annotation):
        return [annotation]

    flat = []
    for arg in get_args(annotation):
        flat.extend(flatten_annotation(arg))

    return flat


def unwrap_args(annotation: Any) -> tuple[Any, ...]:
    """Unwrap the annotation and return any type args.

    :param annotation: A type annotation

    :returns: A tuple of type args.

    """
    return get_args(unwrap_annotation(annotation=annotation))


def unwrap_annotated(annotation: Any) -> tuple[Any, list[Any]]:
    """Unwrap an annotated type and return a tuple of type args and optional metadata.

    :param annotation: An annotated type annotation
    :param random: An instance of random.Random.

    :returns: A tuple of type args.

    """
    args = [arg for arg in get_args(annotation) if arg is not None]
    return unwrap_annotation(args[0]), args[1:]


def normalize_annotation(annotation: Any) -> Any:
    """Normalize an annotation.

    :param annotation: A type annotation.

    :returns: A normalized type annotation.

    """
    if is_new_type(annotation):
        annotation = unwrap_new_type(annotation)

    if is_annotated(annotation):
        annotation = unwrap_annotated(annotation)[0]

    # we have to maintain compatibility with the older non-subscriptable typings.

    origin = get_origin(annotation) or annotation

    if origin in TYPE_MAPPING:
        origin = TYPE_MAPPING[origin]

    if args := get_args(annotation):
        args = tuple(normalize_annotation(arg) for arg in args)
        return origin[args] if origin is not type else annotation

    return origin


def get_annotation_metadata(annotation: Any) -> Sequence[Any]:
    """Get the metadata in the annotation, including any inside NewTypes and type aliases.

    :param annotation: A type annotation.

    :returns: The metadata. The outermost comes last, so that it takes priority.
    """
    if is_annotated(annotation):
        inner, *metadata = get_args(annotation)
        return [*get_annotation_metadata(inner), *metadata]

    if is_new_type(annotation) or is_type_alias(annotation) or is_type_alias(get_origin(annotation)):
        return get_annotation_metadata(normalize_type(unwrap_new_type(annotation)))

    return []


def get_for_type(mapping: Mapping[Any, Any], annotation: Any, default: Any = None) -> Any:
    """Get the value for an annotation, or the default if it can't be hashed, e.g. ``Annotated[int, {"gt": 1}]``.

    ``isinstance(annotation, Hashable)`` doesn't tell, as it is true even if the metadata can't be hashed.
    """
    try:
        return mapping.get(annotation, default)
    except TypeError:
        return default


def get_collection_type(annotation: Any) -> type[list | tuple | set | frozenset | dict | deque]:  # noqa: PLR0911
    """Get the collection type from the annotation.

    :param annotation: A type annotation.

    :returns: The collection type.
    """

    if is_safe_subclass(annotation, list):
        return list
    if is_safe_subclass(annotation, Mapping):
        return dict
    if is_safe_subclass(annotation, tuple):
        return tuple
    if is_safe_subclass(annotation, set):
        return set
    if is_safe_subclass(annotation, frozenset):
        return frozenset
    if is_safe_subclass(annotation, deque):
        return deque
    if is_safe_subclass(annotation, Sequence):
        return list

    msg = f"Unknown collection type - {annotation}"
    raise ValueError(msg)


def is_dataclass_instance(obj: Any) -> bool:
    return is_dataclass(obj) and not isinstance(obj, type)
