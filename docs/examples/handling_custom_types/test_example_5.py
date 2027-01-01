from dataclasses import dataclass
from typing import Any

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.factories import DataclassFactory


@dataclass
class User:
    id: str
    team_id: str


def provide_id(info: ProviderInfo) -> Any:
    if not info.field_meta.name.endswith("id"):
        return info.create_default()
    prefix = info.field_meta.name.removesuffix("id") or f"{info.model.__name__.lower()}_"
    return f"{prefix}{info.random.randrange(10_000):04}"


class UserFactory(DataclassFactory[User]):
    @classmethod
    def get_provider_map(cls) -> dict[Any, Any]:
        return {**super().get_provider_map(), str: FieldProvider(provide_id)}


def test_prefixed_ids() -> None:
    user = UserFactory.build()
    assert user.id.startswith("user_")
    assert user.team_id.startswith("team_")
