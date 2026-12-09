from random import Random

from polyfactory.value_generators.primitives import create_random_string


def test_create_random_string_is_not_empty_without_constraints() -> None:
    random = Random(0)

    for _ in range(100):
        value = create_random_string(random)
        assert 4 <= len(value) <= 6


def test_create_random_string_respects_max_length() -> None:
    random = Random(0)

    for max_length in (0, 1, 2, 10):
        for _ in range(50):
            value = create_random_string(random, max_length=max_length)
            assert len(value) <= max_length


def test_create_random_string_respects_min_length() -> None:
    random = Random(0)

    for _ in range(50):
        value = create_random_string(random, min_length=10)
        assert len(value) >= 10
