# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


from itertools import groupby
from typing import Iterable, Iterator, TypeVar

T = TypeVar("T")


class VersionError(Exception):
    pass


class ParseException(Exception):
    pass


class _Common(object):
    __slots__ = ("__weakref__",)

    def __getstate__(self):
        state = getattr(self, "__dict__", {}).copy()
        for cls in type(self).__mro__:
            slots = cls.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            for name in slots:
                if name.startswith("__") and not name.endswith("__"):
                    cls_name = cls.__name__.lstrip("_")
                    if cls_name:
                        name = "_%s%s" % (cls_name, name)
                if name not in ("__dict__", "__weakref__") and hasattr(self, name):
                    state[name] = getattr(self, name)
        return state

    def __setstate__(self, state):
        if isinstance(state, tuple):
            dict_state, slot_state = state
            state = {}
            if dict_state:
                state.update(dict_state)
            if slot_state:
                state.update(slot_state)
        for name, value in state.items():
            setattr(self, name, value)

    def __str__(self) -> str:
        raise NotImplementedError

    def __ne__(self, other: object) -> bool:
        return not (self == other)

    def __repr__(self) -> str:
        return "%s(%r)" % (self.__class__.__name__, str(self))


def dedup(iterable: Iterable[T]) -> Iterator[T]:
    """Removes duplicates from a sorted sequence."""
    for e in groupby(iterable):
        yield e[0]
