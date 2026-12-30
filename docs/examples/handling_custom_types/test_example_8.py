from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.factories import DataclassFactory

T = TypeVar("T")


class Page(Generic[T]):
    def __init__(self, items: list[T], total: int) -> None:
        self.items = items
        self.total = total


@dataclass
class User:
    name: str


@dataclass
class Response:
    users: Page[User]
    scores: Page[int]


def provide_page(info: ProviderInfo) -> Page[Any]:
    # the type arguments are the children of the field, e.g. ``User`` for ``Page[User]``
    children = info.field_meta.children or []
    items = [info.create_value(children[0]) for _ in range(3)]
    return Page(items=items, total=len(items))


class ResponseFactory(DataclassFactory[Response]):
    @classmethod
    def get_provider_map(cls) -> dict[Any, Any]:
        return {**super().get_provider_map(), Page: FieldProvider(provide_page)}


def test_generic_type() -> None:
    response = ResponseFactory.build()
    assert all(isinstance(user, User) for user in response.users.items)
    assert all(isinstance(score, int) for score in response.scores.items)
    assert response.users.total == 3
