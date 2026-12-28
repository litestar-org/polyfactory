from __future__ import annotations

from inspect import isclass
from typing import TYPE_CHECKING, Any, Callable, ClassVar, Generic, TypeVar, get_args, get_type_hints

from polyfactory.exceptions import MissingDependencyException
from polyfactory.factories.base import BaseFactory
from polyfactory.field_meta import FieldMeta, Null
from polyfactory.utils.predicates import is_annotated, is_union
from polyfactory.value_generators.constrained_numbers import handle_constrained_int
from polyfactory.value_generators.primitives import create_random_bytes

if TYPE_CHECKING:
    from typing_extensions import TypeGuard

try:
    import msgspec
    from msgspec.structs import fields
except ImportError as e:
    msg = "msgspec is not installed"
    raise MissingDependencyException(msg) from e

T = TypeVar("T", bound=msgspec.Struct)


class MsgspecFactory(BaseFactory[T], Generic[T]):
    """Base factory for msgspec Structs."""

    __is_base_factory__ = True
    __allow_unset__: ClassVar[bool] = True
    """Whether ``msgspec.UNSET`` may be generated for fields typed ``X | msgspec.UnsetType``."""
    __config_keys__ = (
        *BaseFactory.__config_keys__,
        "__allow_unset__",
    )

    @classmethod
    def get_provider_map(cls) -> dict[Any, Callable[[], Any]]:
        def get_msgpack_ext() -> msgspec.msgpack.Ext:
            code = handle_constrained_int(cls.__random__, ge=-128, le=127)
            data = create_random_bytes(cls.__random__)
            return msgspec.msgpack.Ext(code, data)

        msgspec_provider_map = {msgspec.UnsetType: lambda: msgspec.UNSET, msgspec.msgpack.Ext: get_msgpack_ext}

        provider_map = super().get_provider_map()
        provider_map.update(msgspec_provider_map)

        return provider_map

    @classmethod
    def is_supported_type(cls, value: Any) -> TypeGuard[type[T]]:
        return isclass(value) and hasattr(value, "__struct_fields__")

    @classmethod
    def get_model_fields(cls) -> list[FieldMeta]:
        fields_meta: list[FieldMeta] = []

        type_hints = get_type_hints(cls.__model__, include_extras=True)
        for field in fields(cls.__model__):
            annotation = type_hints[field.name]
            if field.default is not msgspec.NODEFAULT:
                default_value = field.default
            elif field.default_factory is not msgspec.NODEFAULT:
                default_value = field.default_factory()
            else:
                default_value = Null

            fields_meta.append(
                cls._without_unset(
                    FieldMeta.from_type(
                        annotation=annotation,
                        name=field.name,
                        default=default_value,
                    ),
                ),
            )
        return fields_meta

    @classmethod
    def _without_unset(cls, field_meta: FieldMeta) -> FieldMeta:
        """Drop ``msgspec.UnsetType`` from a union's children when ``__allow_unset__`` is false.

        A field typed only ``msgspec.UnsetType`` keeps it, so it still generates ``UNSET``.
        """
        annotation = field_meta.annotation
        if is_annotated(annotation):
            annotation = get_args(annotation)[0]
        if cls.__allow_unset__ or not field_meta.children or not is_union(annotation):
            return field_meta

        children = [child for child in field_meta.children if child.annotation is not msgspec.UnsetType]
        if children:
            field_meta.children = children
        return field_meta
