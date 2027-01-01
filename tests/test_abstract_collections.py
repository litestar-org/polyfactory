from collections import abc
from dataclasses import make_dataclass
from typing import Annotated, Any

import pytest
from annotated_types import Len

from polyfactory.factories import DataclassFactory


@pytest.mark.parametrize("randomize", (True, False))
@pytest.mark.parametrize("constraints", ([], [Len(2, 2)]))
@pytest.mark.parametrize(
    ("annotation", "expected"),
    (
        (abc.Collection[int], list),
        (abc.MutableSequence[int], list),
        (abc.MutableSet[int], set),
        (abc.MutableMapping[int, int], dict),
    ),
)
def test_abstract_collections(annotation: Any, expected: type, constraints: list[Any], randomize: bool) -> None:
    class Factory(DataclassFactory[Any]):
        __model__ = make_dataclass("Model", [("value", Annotated[(annotation, "metadata", *constraints)])])
        __randomize_collection_length__ = randomize
        __min_collection_length__ = 1

    for value in (Factory.build().value, next(iter(Factory.coverage())).value):
        assert len(value) == 2 if constraints else value
        assert type(value) is expected
