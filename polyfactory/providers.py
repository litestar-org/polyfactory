from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

from polyfactory.exceptions import ParameterException
from polyfactory.utils.helpers import unwrap_annotation
from polyfactory.utils.predicates import get_type_origin

if TYPE_CHECKING:
    from random import Random

    from faker import Faker

    from polyfactory.factories.base import BaseFactory, BuildContext
    from polyfactory.field_meta import FieldMeta

__all__ = ("FieldProvider", "ProviderInfo")


@dataclass(frozen=True)
class ProviderInfo:
    """What a :class:`FieldProvider` can use to create a value."""

    field_meta: FieldMeta
    """The field, with its name, type and constraints."""
    _factory: type[BaseFactory[Any]]
    _build_context: BuildContext

    @property
    def model(self) -> type[Any]:
        """The model that the field belongs to."""
        return self._factory.__model__  # pyright: ignore[reportGeneralTypeIssues]

    @property
    def random(self) -> Random:
        """The factory's random instance."""
        return self._factory.__random__

    @property
    def faker(self) -> Faker:
        """The factory's faker instance."""
        return self._factory.__faker__

    def create_default(self) -> Any:
        """Create the value that the field would have without any ``FieldProvider``, which respects its constraints."""
        return self._factory._create_default_value(self.field_meta, self._build_context)

    def create_value(self, field_meta: FieldMeta) -> Any:
        """Create a value for another field meta, such as one of ``field_meta.children``.

        :param field_meta: What to create a value for. Its own provider is used, if it has one.
        """
        return self._factory.get_field_value(field_meta, build_context=self._build_context)


class FieldProvider:
    """A provider that is given the field to create a value for.

    Unlike any other provider, it is also used for fields with constraints, literals, enums and types with arguments,
    such as ``Box[int]`` for a provider of ``Box``. It has to respect the constraints itself, or use
    :meth:`ProviderInfo.create_default`.
    """

    __slots__ = ("_fn",)

    def __init__(self, fn: Callable[[ProviderInfo], Any]) -> None:
        """Wrap a function.

        :param fn: A function that takes a :class:`ProviderInfo` and returns a value.
        """
        self._fn = fn

    def __call__(self) -> Any:
        """Raise an error, as there is no field. This allows it in a provider map, whose providers take no arguments."""
        msg = "A FieldProvider needs a field, so it can only be used in a provider map or with 'add_provider'"
        raise ParameterException(msg)


class ProviderMap(dict[Any, Callable[[], Any]]):
    """A factory's provider map for one build, which knows whether it has any :class:`FieldProvider`."""

    def __init__(self, provider_map: dict[Any, Callable[[], Any]]) -> None:
        super().__init__(provider_map)
        self.default_providers: dict[Any, Callable[[], Any]] | None = None
        self.has_field_providers = any(isinstance(provider, FieldProvider) for provider in self.values())

    def get_field_provider(self, field_meta: FieldMeta) -> FieldProvider | None:
        """Get the provider for a field's annotation, the type inside it or its origin, if it is a ``FieldProvider``."""
        type_ = unwrap_annotation(field_meta.type)
        for key in (field_meta.annotation, type_, get_type_origin(type_)):
            # Compared one by one, as an annotation with metadata such as `{"gt": 1}` can't be hashed.
            if provider := next((provider for provided, provider in self.items() if provided == key), None):
                return provider if isinstance(provider, FieldProvider) else None
        return None
