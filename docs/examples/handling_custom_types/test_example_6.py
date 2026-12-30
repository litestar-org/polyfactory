from dataclasses import dataclass
from enum import Enum
from typing import Any

from polyfactory import FieldProvider, ProviderInfo
from polyfactory.factories import DataclassFactory


class Status(Enum):
    ACTIVE = "active"
    INVITED = "invited"
    DELETED = "deleted"


@dataclass
class Account:
    status: Status
    history: list[Status]


def provide_status(info: ProviderInfo) -> Status:
    return info.random.choice([Status.ACTIVE, Status.INVITED])


class AccountFactory(DataclassFactory[Account]):
    @classmethod
    def get_provider_map(cls) -> dict[Any, Any]:
        return {**super().get_provider_map(), Status: FieldProvider(provide_status)}


def test_some_members_of_an_enum() -> None:
    for account in AccountFactory.batch(20):
        assert Status.DELETED not in {account.status, *account.history}
