from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Generic, TypeVar, cast

from typing_extensions import ParamSpec

from polyfactory.exceptions import ParameterException
from polyfactory.field_meta import Null

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence


class CoverageContainerBase(ABC):
    """Base class for coverage container implementations.

    A coverage container is a wrapper providing values for a particular field. Coverage containers return field values and
    track a "done" state to indicate that all coverage examples have been generated.
    """

    @abstractmethod
    def next_value(self) -> Any:
        """Provide the next value"""
        ...

    @abstractmethod
    def is_done(self) -> bool:
        """Indicate if this container has provided every coverage example it has"""
        ...


T = TypeVar("T")


class CoverageContainer(CoverageContainerBase, Generic[T]):
    """A coverage container that wraps a collection of values.

    When calling ``next_value()`` a greater number of times than the length of the given collection will cause duplicate
    examples to be returned (wraps around).

    If there are any coverage containers within the given collection, the values from those containers are essentially merged
    into the parent container.
    """

    def __init__(self, instances: Iterable[T]) -> None:
        self._pos = 0
        self._instances = list(instances)
        if not self._instances:
            msg = "CoverageContainer must have at least one instance"
            raise ValueError(msg)

    def next_value(self) -> T:
        value = self._instances[self._pos % len(self._instances)]
        if isinstance(value, CoverageContainerBase):
            result = value.next_value()
            if value.is_done():
                # Only move onto the next instance if the sub-container is done
                self._pos += 1
            return cast("T", result)

        self._pos += 1
        return value

    def is_done(self) -> bool:
        return self._pos >= len(self._instances)

    def __repr__(self) -> str:
        return f"CoverageContainer(instances={self._instances}, is_done={self.is_done()})"


P = ParamSpec("P")


class CoverageContainerCallable(CoverageContainerBase, Generic[T]):
    """A coverage container that wraps a callable.

    When calling ``next_value()`` the wrapped callable is called to provide a value.
    """

    def __init__(self, func: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> None:
        self._func = func
        self._args = args
        self._kwargs = kwargs

    def next_value(self) -> T:
        try:
            return self._func(*self._args, **self._kwargs)
        except ParameterException:
            raise
        except Exception as e:
            msg = (
                f"Could not create a value with {self._func!r}: {e!r}"
                "\n\nIf this is a type that isn't supported, extend the providers map or add a factory function for it."
            )
            raise ParameterException(msg) from e

    def is_done(self) -> bool:
        return True


class CoverageCollection(CoverageContainerBase):
    """A coverage container for a collection made from the next value of every item.

    ``CoverageContainer`` gives one of its items at a time instead.
    """

    def __init__(self, items: Sequence[CoverageContainerBase], create: Callable[[list[Any]], Any]) -> None:
        """Initialize the container.

        :param items: The containers of the items.
        :param create: Creates the collection from the items' values.
        """
        self._items = items
        self._create = create

    def next_value(self) -> Any:
        return self._create([item.next_value() for item in self._items])

    def is_done(self) -> bool:
        return all(item.is_done() for item in self._items)


def resolve_kwargs_coverage(kwargs: dict[str, Any]) -> Iterator[dict[str, Any]]:
    containers = {name: value for name, value in kwargs.items() if isinstance(value, CoverageContainerBase)}
    done = False
    while not done:
        resolved = {name: containers[name].next_value() if name in containers else kwargs[name] for name in kwargs}
        done = all(container.is_done() for container in containers.values())
        yield {name: value for name, value in resolved.items() if value is not Null}
