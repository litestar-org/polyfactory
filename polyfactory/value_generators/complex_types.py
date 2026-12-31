from __future__ import annotations

from collections.abc import Mapping, MutableMapping, MutableSequence, MutableSet
from collections.abc import Set as AbstractSet
from functools import partial
from inspect import isabstract
from typing import TYPE_CHECKING, Any, Tuple, get_args  # noqa: UP035

from polyfactory.utils.helpers import can_avoid_recursion, get_collection_type, unwrap_annotation
from polyfactory.utils.model_coverage import CoverageCollection, CoverageContainer
from polyfactory.value_generators.constrained_collections import (
    handle_constrained_collection,
    handle_constrained_mapping,
)

if TYPE_CHECKING:
    from polyfactory.factories.base import BaseFactory, BuildContext
    from polyfactory.field_meta import FieldMeta


def _create_collection(container_type: type, items: Any) -> Any:
    """Create a collection with the given items.

    One that can be changed is created empty and then filled, and any other is created from the items.
    """
    if isabstract(container_type):
        container_type = get_collection_type(container_type)

    if type(items) is container_type:
        return items
    if not issubclass(container_type, (MutableMapping, MutableSequence, MutableSet)):
        return container_type(items)  # type: ignore[call-arg]

    container = container_type()
    if isinstance(container, MutableMapping):
        for key, value in items.items():
            container[key] = value
    elif isinstance(container, MutableSequence):
        container.extend(items)
    else:
        for item in items:
            container.add(item)
    return container


def _get_item_field_metas(field_meta: FieldMeta) -> list[FieldMeta]:
    return [child for child in field_meta.children or [] if child.annotation != Ellipsis]


def _generate_item_for_each_type(
    field_meta: FieldMeta,
    container_type: type,
    factory: type[BaseFactory[Any]],
    field_build_parameters: Any | None,
    build_context: BuildContext | None,
) -> Any:
    def get_value(child_meta: FieldMeta) -> Any:
        return factory.get_field_value(
            child_meta, field_build_parameters=field_build_parameters, build_context=build_context
        )

    children = _get_item_field_metas(field_meta)
    if issubclass(container_type, Mapping):
        return {get_value(key): get_value(value) for key, value in zip(children[::2], children[1::2])}
    return [get_value(child) for child in children]


def _can_build_items(field_meta: FieldMeta, build_context: BuildContext | None) -> bool:
    """Whether the items can be built. If not, the collection is left empty."""
    seen_models = build_context["seen_models"] if build_context else set()
    return all(can_avoid_recursion(child, seen_models) for child in field_meta.children or ())


def _has_type_for_each_item(field_meta: FieldMeta, container_type: type) -> bool:
    """Whether the length can't change, as in ``tuple[int, str]``."""
    if not issubclass(container_type, tuple):
        return False
    annotation = unwrap_annotation(field_meta.type)
    return annotation not in (tuple, Tuple) and get_args(annotation)[-1:] != (Ellipsis,)  # noqa: UP006


def _get_missing_item_field_meta(field_meta: FieldMeta) -> FieldMeta:
    """Get the field meta of the items of a collection without children.

    A bare collection has none, as it can have any items. Nor does ``List[None]``, as they leave out ``None``.
    """
    item_type, *_ = get_args(unwrap_annotation(field_meta.type)) or (Any,)
    return field_meta.from_type(item_type, name=field_meta.name)


def handle_collection_type(
    field_meta: FieldMeta,
    container_type: type,
    factory: type[BaseFactory[Any]],
    field_build_parameters: Any | None = None,
    build_context: BuildContext | None = None,
    *,
    min_items: int | None = None,
    max_items: int | None = None,
    unique_items: bool = False,
) -> Any:
    """Handle generation of container types recursively.

    Without ``min_items`` and ``max_items``, there is one item for each type argument. With them, a custom class becomes a
    plain collection, except for a tuple with a type for each item.

    :param container_type: A type that can accept type arguments.
    :param factory: A factory.
    :param field_meta: A field meta instance.
    :param field_build_parameters: Any build parameters passed to the factory as kwarg values.
    :param build_context: BuildContext data for current build.
    :param min_items: Minimal number of items. There can be fewer if there aren't enough unique values.
    :param max_items: Maximal number of items.
    :param unique_items: Whether the items should be unique.

    :returns: A built result.
    """
    items: Any
    if not _can_build_items(field_meta, build_context):
        return _create_collection(container_type, {} if issubclass(container_type, Mapping) else [])

    has_length = min_items is not None or max_items is not None
    is_item_for_each_type = not has_length or _has_type_for_each_item(field_meta, container_type)
    if not is_item_for_each_type:
        # The class of a collection with a length isn't kept.
        container_type = get_collection_type(container_type)

    if is_item_for_each_type:
        items = _generate_item_for_each_type(field_meta, container_type, factory, field_build_parameters, build_context)
    elif issubclass(container_type, Mapping):
        items = handle_constrained_mapping(
            factory=factory,
            field_meta=field_meta,
            min_items=min_items,
            max_items=max_items,
            field_build_parameters=field_build_parameters,
            build_context=build_context,
        )
    else:
        item = field_meta.children[0] if field_meta.children else _get_missing_item_field_meta(field_meta)
        items_type: type[Any] = set if issubclass(container_type, AbstractSet) else list
        items = handle_constrained_collection(
            collection_type=items_type,
            factory=factory,
            field_meta=item,
            item_type=item.annotation,
            min_items=min_items,
            max_items=max_items,
            unique_items=unique_items,
            field_build_parameters=field_build_parameters,
            build_context=build_context,
        )

    return _create_collection(container_type, items)


def handle_collection_type_coverage(
    field_meta: FieldMeta,
    container_type: type,
    factory: type[BaseFactory[Any]],
    build_context: BuildContext | None = None,
) -> Any:
    """Handle coverage generation of container types recursively.

    :param container_type: A type that can accept type arguments.
    :param factory: A factory.
    :param field_meta: A field meta instance.

    :returns: An unresolved built result.
    """

    def cover(child_meta: FieldMeta) -> CoverageContainer[Any]:
        return CoverageContainer(factory.get_field_value_coverage(child_meta, build_context=build_context))

    children = _get_item_field_metas(field_meta) if _can_build_items(field_meta, build_context) else []

    if issubclass(container_type, Mapping):
        # The value goes first, so that seeded results stay the same.
        pairs = [
            CoverageCollection([cover(value), cover(key)], tuple) for key, value in zip(children[::2], children[1::2])
        ]
        return CoverageCollection(
            pairs, lambda items: _create_collection(container_type, {key: value for value, key in items})
        )

    if issubclass(container_type, tuple):
        return CoverageCollection([cover(child) for child in children], partial(_create_collection, container_type))

    # Every value goes in the same collection.
    values = [
        CoverageContainer([value])
        for child in children
        for value in factory.get_field_value_coverage(child, build_context=build_context)
    ]
    return CoverageCollection(values, partial(_create_collection, container_type))
