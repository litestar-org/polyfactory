from __future__ import annotations

import contextlib
import inspect
from typing import Any, Callable

from polyfactory import PostGenerated


class post_generated:  # noqa: N801
    """Descriptor class for wrapping a classmethod into a ``PostGenerated`` field."""

    __slots__ = ("cache", "method")

    def __init__(self, method: Callable | classmethod) -> None:
        if not isinstance(method, classmethod):
            msg = "post_generated decorator can only be used on classmethods"
            raise TypeError(msg)
        self.method = method
        self.cache: dict[type, PostGenerated] = {}

    def __get__(self, obj: Any, objtype: type) -> PostGenerated:
        with contextlib.suppress(KeyError):
            return self.cache[objtype]
        fn = self.method.__func__  # pyright: ignore[reportFunctionMemberAccess]
        spec = inspect.getfullargspec(fn)
        fn_args = spec.args[1:]

        def new_fn(name: str, values: dict[str, Any]) -> Any:  # noqa: ARG001  - investigate @guacs
            return fn(objtype, **{arg: values[arg] for arg in fn_args if arg in values})

        field = PostGenerated(new_fn)
        field.depends_on = tuple(fn_args[: len(fn_args) - len(spec.defaults or ())])
        return self.cache.setdefault(objtype, field)
