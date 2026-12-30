from dataclasses import dataclass
from typing import Annotated, Any

from annotated_types import MaxLen

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.factories import DataclassFactory


@dataclass
class Person:
    email: str
    nickname: Annotated[str, MaxLen(5)]
    bio: str


class PersonFactory(DataclassFactory[Person]):
    @classmethod
    def get_provider_map(cls) -> dict[Any, Any]:
        def provide_string(info: ProviderInfo) -> Any:
            if info.field_meta.name == "email":
                return info.faker.email()
            return info.create_default()

        return {**super().get_provider_map(), str: FieldProvider(provide_string)}


def test_field_provider() -> None:
    person = PersonFactory.build()
    assert "@" in person.email
    assert len(person.nickname) <= 5
    assert isinstance(person.bio, str)
