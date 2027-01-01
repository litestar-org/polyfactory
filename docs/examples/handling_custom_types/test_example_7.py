from dataclasses import dataclass
from typing import Annotated, Any

from annotated_types import MaxLen

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.factories import DataclassFactory


@dataclass
class Contact:
    name: Annotated[str, MaxLen(10)]
    company: str


def provide_name(info: ProviderInfo) -> str:
    constraints = info.field_meta.constraints or {}
    return info.faker.name()[: constraints.get("max_length")]


class ContactFactory(DataclassFactory[Contact]):
    @classmethod
    def get_provider_map(cls) -> dict[Any, Any]:
        return {**super().get_provider_map(), str: FieldProvider(provide_name)}


def test_value_that_fits_constraints() -> None:
    for contact in ContactFactory.batch(20):
        assert 0 < len(contact.name) <= 10
