from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from enum import EnumMeta
from typing import TYPE_CHECKING, Any, Callable, Literal, TypeVar, get_args, get_origin

from polyfactory.exceptions import ParameterException

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Sequence
    from random import Random

    from polyfactory.factories.base import BaseFactory, BuildContext
    from polyfactory.field_meta import FieldMeta

T = TypeVar("T", list, tuple, set, frozenset, deque)


def _until_full(collection: Collection[Any], length: int) -> Iterator[int]:
    """Yield the current length of a collection until it is full, or until giving up because there aren't enough unique values.

    100 attempts for each item are plenty to find every value, unless some are very rare.
    """
    for _ in range(length * 100):
        if len(collection) >= length:
            return
        yield len(collection)


def _get_random_length(
    random: Random, min_items: int | None, max_items: int | None, max_unique_items: int | None = None
) -> int:
    min_items = abs(min_items if min_items is not None else (max_items or 0))
    max_items = abs(max_items) if max_items is not None else min_items

    if max_items < min_items:
        msg = "max_items must be larger or equal to min_items"
        raise ParameterException(msg)

    if max_unique_items is not None:
        min_items, max_items = min(min_items, max_unique_items), min(max_items, max_unique_items)
    return random.randint(min_items, max_items)


def _count_possible_values(annotation: Any) -> int | None:
    if get_origin(annotation) is Literal:
        return len(get_args(annotation))
    return len(annotation) if isinstance(annotation, EnumMeta) else None


def get_item_parameters(field_build_parameters: Mapping[str, Any] | Sequence[Any] | None, index: int) -> Any:
    """Get the build parameters of one item: a mapping is for every item, and a sequence has one for each."""
    if not field_build_parameters:
        return None
    if isinstance(field_build_parameters, Mapping):
        return field_build_parameters
    return field_build_parameters[index] if index < len(field_build_parameters) else None


def handle_constrained_collection(
    collection_type: Callable[..., T],
    factory: type[BaseFactory[Any]],
    field_meta: FieldMeta,
    item_type: Any,
    max_items: int | None = None,
    min_items: int | None = None,
    unique_items: bool = False,
    field_build_parameters: Any | None = None,
    build_context: BuildContext | None = None,
) -> T:
    """Generate a constrained list or set.

    :param collection_type: A type that can accept type arguments.
    :param factory: A factory.
    :param field_meta: A field meta instance.
    :param item_type: Type of the collection items.
    :param max_items: Maximal number of items.
    :param min_items: Minimal number of items. There can be fewer if there aren't enough unique values.
    :param unique_items: Whether the items should be unique.
    :param field_build_parameters: Any build parameters: a mapping for every item, or a sequence with one for each item.
    :param build_context: BuildContext data for current build.

    :returns: A collection value.
    """
    build_context = factory._get_build_context(build_context)
    if not field_build_parameters and field_meta.annotation in build_context["seen_models"]:
        return collection_type()

    unique_items = unique_items or collection_type in (frozenset, set)
    max_unique_items = _count_possible_values(field_meta.annotation) if unique_items else None
    collection: set[Any] | list[Any] = set() if unique_items else []
    add_item = collection.add if isinstance(collection, set) else collection.append
    try:
        length = _get_random_length(factory.__random__, min_items, max_items, max_unique_items)
        for index in _until_full(collection, length):
            item_parameters = get_item_parameters(field_build_parameters, index)
            add_item(
                factory.get_field_value(field_meta, field_build_parameters=item_parameters, build_context=build_context)
            )
        return collection_type(collection)
    except TypeError as e:
        msg = f"cannot generate a constrained collection of type {item_type}: {e}"
        raise ParameterException(msg) from e


def handle_constrained_mapping(
    factory: type[BaseFactory[Any]],
    field_meta: FieldMeta,
    max_items: int | None = None,
    min_items: int | None = None,
    field_build_parameters: Any | None = None,
    build_context: BuildContext | None = None,
) -> Mapping[Any, Any]:
    """Generate a constrained mapping.

    :param factory: A factory.
    :param field_meta: A field meta instance.
    :param max_items: Maximal number of items.
    :param min_items: Minimal number of items. There can be fewer if there aren't enough unique values.
    :param field_build_parameters: Any build parameters, used for every key and every value.
    :param build_context: BuildContext data for current build.

    :returns: A mapping instance.
    """
    build_context = factory._get_build_context(build_context)
    children = field_meta.children
    if not children or any(child.annotation in build_context["seen_models"] for child in children):
        return {}

    key_field_meta = children[0]
    # A `Counter` only has the type of its keys.
    value_field_meta = children[1] if len(children) > 1 else field_meta.from_type(int, name=field_meta.name)
    collection: dict[Any, Any] = {}
    length = _get_random_length(factory.__random__, min_items, max_items)
    for _ in _until_full(collection, length):
        key = factory.get_field_value(
            key_field_meta, field_build_parameters=field_build_parameters, build_context=build_context
        )
        collection[key] = factory.get_field_value(
            value_field_meta, field_build_parameters=field_build_parameters, build_context=build_context
        )
    return collection
