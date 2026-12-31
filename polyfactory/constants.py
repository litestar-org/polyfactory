from __future__ import annotations

from collections import abc, defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from random import Random
from typing import (
    Union,
)

try:
    from types import UnionType
except ImportError:
    UnionType = Union  # type: ignore[misc,assignment]


# Mapping of type annotations into concrete types.
TYPE_MAPPING = {
    defaultdict: defaultdict,
    deque: deque,
    dict: dict,
    frozenset: frozenset,
    Iterable: list,
    list: list,
    Mapping: dict,
    Sequence: list,
    set: set,
    tuple: tuple,
    abc.Collection: list,
    abc.Iterable: list,
    abc.Mapping: dict,
    abc.MutableMapping: dict,
    abc.MutableSequence: list,
    abc.MutableSet: set,
    abc.Sequence: list,
    abc.Set: set,
    UnionType: Union,
}


DEFAULT_RANDOM = Random()
RANDOMIZE_COLLECTION_LENGTH = False
MIN_COLLECTION_LENGTH = 0
MAX_COLLECTION_LENGTH = 5
