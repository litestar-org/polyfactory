"""The code in this files is adapted from https://github.com/crdoconnor/xeger/blob/master/xeger/xeger.py.Which in turn
adapted it from https://bitbucket.org/leapfrogdevelopment/rstr/.

Copyright (C) 2015, Colm O'Connor
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
    * Redistributions of source code must retain the above copyright
      notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.
    * Neither the name of the Leapfrog Direct Response, LLC, including
      its subsidiaries and affiliates nor the names of its
      contributors, may be used to endorse or promote products derived
      from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL LEAPFROG DIRECT
RESPONSE, LLC, INCLUDING ITS SUBSIDIARIES AND AFFILIATES, BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR
BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE
OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN
IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""

from __future__ import annotations

import math
from itertools import chain
from re import Pattern
from string import ascii_letters, ascii_lowercase, ascii_uppercase, digits, printable, punctuation, whitespace
from typing import TYPE_CHECKING, Any

from polyfactory.exceptions import ParameterException

try:  # >=3.11
    from re._constants import MAXREPEAT  # type: ignore[import-not-found]
    from re._parser import SubPattern, parse  # type: ignore[import-not-found]
except ImportError:  # < 3.11
    from sre_constants import MAXREPEAT
    from sre_parse import (
        SubPattern,  # pylint: disable=deprecated-module
        parse,
    )

if TYPE_CHECKING:
    from collections.abc import Sequence
    from random import Random

LengthBounds = tuple[int, "int | None"]

_START_ANCHORS = {"at_beginning", "at_beginning_string"}
_END_ANCHORS = {"at_end", "at_end_string"}
_GROUPREF_MAX_ATTEMPTS = 32

_alphabets = {
    "printable": printable,
    "letters": ascii_letters,
    "uppercase": ascii_uppercase,
    "lowercase": ascii_lowercase,
    "digits": digits,
    "punctuation": punctuation,
    "nondigits": ascii_letters + punctuation,
    "nonletters": digits + punctuation,
    "whitespace": whitespace,
    "nonwhitespace": printable.strip(),
    "normal": ascii_letters + digits + " ",
    "word": ascii_letters + digits + "_",
    "nonword": "".join(set(printable).difference(ascii_letters + digits + "_")),
    "postalsafe": ascii_letters + digits + " .-#/",
    "urlsafe": ascii_letters + digits + "-._~",
    "domainsafe": ascii_letters + digits + "-",
}

_categories = {
    "category_digit": _alphabets["digits"],
    "category_not_digit": _alphabets["nondigits"],
    "category_space": _alphabets["whitespace"],
    "category_not_space": _alphabets["nonwhitespace"],
    "category_word": _alphabets["word"],
    "category_not_word": _alphabets["nonword"],
}


class RegexFactory:
    """Factory for regexes."""

    def __init__(self, random: Random, limit: int = 10) -> None:
        """Create a RegexFactory"""
        self._limit = limit
        self._cache: dict[str, Any] = {}
        self._random = random

        self._cases = {
            "literal": chr,
            "not_literal": lambda x: self._random.choice(printable.replace(chr(x), "")),
            "at": lambda x: "",
            "in": self._handle_in,
            "any": lambda x: self._random.choice(printable.replace("\n", "")),
            "range": lambda x: [chr(i) for i in range(x[0], x[1] + 1)],
            "category": lambda x: _categories[str(x).lower()],
            "branch": lambda x: "".join(self._handle_state(i) for i in self._random.choice(x[1])),
            "subpattern": self._handle_group,
            "assert": lambda x: "".join(self._handle_state(i) for i in x[1]),
            "assert_not": lambda x: "",
            "groupref": lambda x: self._cache[x],
            "min_repeat": lambda x: self._handle_repeat(*x),
            "max_repeat": lambda x: self._handle_repeat(*x),
            "negate": lambda x: [False],
        }

    def __call__(
        self,
        string_or_regex: str | Pattern,
        min_length: int | None = None,
        max_length: int | None = None,
    ) -> str:
        """Generate a string matching a regex.

        :param string_or_regex: A string or pattern.
        :param min_length: Optional minimum length for the generated string.
        :param max_length: Optional maximum length for the generated string.

        :return: The generated string.
        """
        pattern = string_or_regex.pattern if isinstance(string_or_regex, Pattern) else string_or_regex
        parsed = parse(pattern)
        try:
            if min_length is None and max_length is None:
                return self._build_string(parsed)  # pyright: ignore[reportArgumentType]

            target_min = min_length or 0
            target_max = max_length
            group_bounds: dict[int, LengthBounds] = {}
            ast_min, ast_max = self._subpattern_bounds(parsed, group_bounds)  # pyright: ignore[reportArgumentType]

            if (target_max is not None and ast_min > target_max) or (ast_max is not None and ast_max < target_min):
                msg = f"Pattern {pattern!r} cannot satisfy length bounds [{target_min}, {target_max}]"
                raise ParameterException(msg)

            clamped_min = max(target_min, ast_min)
            clamped_max = _min_bound(target_max, ast_max)
            has_groupref = self._contains_groupref(parsed)  # pyright: ignore[reportArgumentType]
            attempts = _GROUPREF_MAX_ATTEMPTS if has_groupref else 1

            for _ in range(attempts):
                self._cache.clear()
                result = self._build_bounded_sequence(
                    list(parsed),  # pyright: ignore[reportArgumentType]
                    clamped_min,
                    clamped_max,
                    group_bounds,
                )
                if len(result) >= target_min and (target_max is None or len(result) <= target_max):
                    return result

            msg = f"Pattern {pattern!r} failed to satisfy length bounds [{target_min}, {target_max}]"
            raise ParameterException(msg)
        finally:
            self._cache.clear()

    @classmethod
    def get_length_bounds(cls, string_or_regex: str | Pattern) -> tuple[LengthBounds, bool, bool]:
        """Return ``((min_len, max_len), is_start_anchored, is_end_anchored)`` for a pattern."""
        pattern = string_or_regex.pattern if isinstance(string_or_regex, Pattern) else string_or_regex
        parsed = parse(pattern)
        bounds = cls._subpattern_bounds(parsed, {})  # pyright: ignore[reportArgumentType]
        return (
            bounds,
            cls._is_start_anchored(parsed),  # pyright: ignore[reportArgumentType]
            cls._is_end_anchored(parsed),  # pyright: ignore[reportArgumentType]
        )

    @classmethod
    def _is_start_anchored(cls, states: Sequence[Any]) -> bool:
        for state in states:
            opcode, value = state
            op = str(opcode).lower()
            if op == "at":
                if str(value).lower() in _START_ANCHORS:
                    return True
                continue
            if op == "subpattern":
                return cls._is_start_anchored(value[3])
            if op == "branch":
                return bool(value[1]) and all(cls._is_start_anchored(branch) for branch in value[1])
            return False
        return False

    @classmethod
    def _is_end_anchored(cls, states: Sequence[Any]) -> bool:
        for state in reversed(states):
            opcode, value = state
            op = str(opcode).lower()
            if op == "at":
                if str(value).lower() in _END_ANCHORS:
                    return True
                continue
            if op == "subpattern":
                return cls._is_end_anchored(value[3])
            if op == "branch":
                return bool(value[1]) and all(cls._is_end_anchored(branch) for branch in value[1])
            return False
        return False

    @classmethod
    def _contains_groupref(cls, states: Sequence[Any]) -> bool:
        for opcode, value in states:
            op = str(opcode).lower()
            if op == "groupref":
                return True
            if op == "subpattern" and cls._contains_groupref(value[3]):
                return True
            if op == "assert" and cls._contains_groupref(value[1]):
                return True
            if op == "branch" and any(cls._contains_groupref(branch) for branch in value[1]):
                return True
            if op in {"min_repeat", "max_repeat"} and cls._contains_groupref(value[2]):
                return True
        return False

    @classmethod
    def _subpattern_bounds(cls, states: Sequence[Any], group_bounds: dict[int, LengthBounds]) -> LengthBounds:
        total_min = 0
        total_max: int | None = 0
        for state in states:
            s_min, s_max = cls._state_bounds(state, group_bounds)
            total_min += s_min
            total_max = None if (total_max is None or s_max is None) else total_max + s_max
        return (total_min, total_max)

    @classmethod
    def _state_bounds(cls, state: tuple[Any, Any], group_bounds: dict[int, LengthBounds]) -> LengthBounds:
        opcode, value = state
        op = str(opcode).lower()
        bounds: LengthBounds = (0, None)
        if op in {"literal", "not_literal", "in", "any", "category"}:
            bounds = (1, 1)
        elif op in {"at", "assert_not"}:
            bounds = (0, 0)
        elif op == "assert":
            bounds = cls._subpattern_bounds(value[1], group_bounds)
        elif op == "subpattern":
            bounds = cls._subpattern_bounds(value[3], group_bounds)
            if value[0]:
                group_bounds[value[0]] = bounds
        elif op == "branch":
            bounds = cls._branch_bounds(value[1], group_bounds)
        elif op in {"min_repeat", "max_repeat"}:
            bounds = cls._repeat_bounds(value[0], value[1], value[2], group_bounds)
        elif op == "groupref":
            bounds = group_bounds.get(value, (0, None))
        return bounds

    @classmethod
    def _branch_bounds(cls, branches: Sequence[Any], group_bounds: dict[int, LengthBounds]) -> LengthBounds:
        branch_bounds = [cls._subpattern_bounds(branch, group_bounds) for branch in branches]
        min_len = min(lo for lo, _ in branch_bounds)
        max_len = (
            None if any(hi is None for _, hi in branch_bounds) else max(hi for _, hi in branch_bounds if hi is not None)
        )
        return (min_len, max_len)

    @classmethod
    def _repeat_bounds(
        cls,
        start_range: int,
        end_range: Any,
        subpattern: SubPattern,
        group_bounds: dict[int, LengthBounds],
    ) -> LengthBounds:
        sub_min, sub_max = cls._subpattern_bounds(subpattern, group_bounds)  # pyright: ignore[reportArgumentType]
        rep_min = start_range * sub_min
        if sub_max == 0:
            return (rep_min, 0)
        if int(end_range) >= int(MAXREPEAT) or sub_max is None:
            return (rep_min, None)
        return (rep_min, int(end_range) * sub_max)

    def _build_bounded_sequence(
        self,
        states: Sequence[Any],
        rem_min: int,
        rem_max: int | None,
        group_bounds: dict[int, LengthBounds],
    ) -> str:
        if not states:
            return ""
        bounds_list = [self._state_bounds(state, group_bounds) for state in states]
        n = len(states)
        suffix_min = [0] * (n + 1)
        suffix_max: list[int | None] = [0] * (n + 1)
        for i in range(n - 1, -1, -1):
            s_min, s_max = bounds_list[i]
            suffix_min[i] = suffix_min[i + 1] + s_min
            rest_max = suffix_max[i + 1]
            suffix_max[i] = None if (s_max is None or rest_max is None) else s_max + rest_max

        parts: list[str] = []
        for i, state in enumerate(states):
            s_min, s_max = bounds_list[i]
            rest_min = suffix_min[i + 1]
            rest_max = suffix_max[i + 1]
            lo = s_min if rest_max is None else max(s_min, rem_min - rest_max)
            hi = s_max if rem_max is None else _min_bound(s_max, rem_max - rest_min)
            piece = self._build_bounded_state(state, lo, hi, group_bounds)
            piece_len = len(piece)
            rem_min = max(0, rem_min - piece_len)
            if rem_max is not None:
                rem_max = max(0, rem_max - piece_len)
            parts.append(piece)
        return "".join(parts)

    def _build_bounded_state(
        self,
        state: tuple[Any, Any],
        lo: int,
        hi: int | None,
        group_bounds: dict[int, LengthBounds],
    ) -> str:
        opcode, value = state
        op = str(opcode).lower()
        if op == "subpattern":
            result = self._build_bounded_sequence(value[3], lo, hi, group_bounds)
            if value[0]:
                self._cache[value[0]] = result
            return result
        if op == "assert":
            return self._build_bounded_sequence(value[1], lo, hi, group_bounds)
        if op == "branch":
            feasible: list[tuple[Sequence[Any], LengthBounds]] = []
            for branch in value[1]:
                b_bounds = self._subpattern_bounds(branch, group_bounds)
                b_min, b_max = b_bounds
                if (b_max is None or b_max >= lo) and (hi is None or b_min <= hi):
                    feasible.append((branch, b_bounds))
            chosen, (b_min, b_max) = self._random.choice(feasible)
            return self._build_bounded_sequence(chosen, max(lo, b_min), _min_bound(hi, b_max), group_bounds)
        if op in {"min_repeat", "max_repeat"}:
            return self._build_bounded_repeat(value[0], value[1], value[2], lo, hi, group_bounds)
        return str(self._handle_state(state))

    def _build_bounded_repeat(
        self,
        start_range: int,
        end_range: Any,
        subpattern: SubPattern,
        lo: int,
        hi: int | None,
        group_bounds: dict[int, LengthBounds],
    ) -> str:
        sub_min, sub_max = self._subpattern_bounds(subpattern, group_bounds)  # pyright: ignore[reportArgumentType]
        is_unbounded = int(end_range) >= int(MAXREPEAT)
        if sub_max == 0:
            effective_end = min(int(end_range), self._limit) if is_unbounded else int(end_range)
            count = self._random.randint(start_range, max(start_range, effective_end))
            return "".join(self._build_string(subpattern) for _ in range(count))

        k_min = start_range if sub_max is None else max(start_range, math.ceil(lo / sub_max))
        k_max = int(end_range) if (hi is None or sub_min == 0) else min(int(end_range), hi // sub_min)
        if is_unbounded:
            k_max = min(k_max, max(self._limit, k_min + self._limit))
        elif sub_min == 0 and hi is not None:
            k_max = min(k_max, max(self._limit, k_min + hi + self._limit))

        count = self._random.randint(k_min, max(k_min, k_max))
        if sub_min == sub_max:
            return "".join(
                self._build_bounded_sequence(subpattern, sub_min, sub_min, group_bounds)  # pyright: ignore[reportArgumentType]
                for _ in range(count)
            )
        repeated = [("subpattern", (None, 0, 0, subpattern))] * count
        return self._build_bounded_sequence(repeated, lo, hi, group_bounds)

    def _build_string(self, parsed: SubPattern) -> str:
        return "".join([self._handle_state(state) for state in parsed])  # pyright:ignore[reportArgumentType,reportCallIssue]

    def _handle_state(self, state: tuple[SubPattern, tuple[Any, ...]]) -> Any:
        opcode, value = state
        return self._cases[str(opcode).lower()](value)  # type: ignore[no-untyped-call]

    def _handle_group(self, value: tuple[Any, ...]) -> str:
        result = "".join(self._handle_state(i) for i in value[3])
        if value[0]:
            self._cache[value[0]] = result
        return result

    def _handle_in(self, value: tuple[Any, ...]) -> Any:
        candidates = list(chain(*(self._handle_state(i) for i in value)))
        if candidates and candidates[0] is False:
            candidates = list(set(printable).difference(candidates[1:]))
            return self._random.choice(candidates)
        return self._random.choice(candidates)

    def _handle_repeat(self, start_range: int, end_range: Any, value: SubPattern) -> str:
        end_range = min(end_range, self._limit)

        result = [
            "".join(self._handle_state(v) for v in value)  # pyright: ignore[reportCallIssue,reportArgumentType]
            for _ in range(self._random.randint(start_range, max(start_range, end_range)))
        ]
        return "".join(result)


def _min_bound(a: int | None, b: int | None) -> int | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)
