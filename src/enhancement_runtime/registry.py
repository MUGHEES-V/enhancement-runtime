"""Where enhancements are registered by name."""

from __future__ import annotations

from .base import Enhancement
from .errors import RuntimeFailure


class Registry:
    def __init__(self) -> None:
        self._items: dict[str, type[Enhancement]] = {}

    def register(self, cls: type[Enhancement]) -> type[Enhancement]:
        """Register a class under cls.name. Also works as a class decorator."""
        name = getattr(cls, "name", None)
        if not isinstance(name, str) or not name:
            raise ValueError(f"{cls.__name__} needs a non-empty string `name`")
        if name in self._items:
            raise ValueError(f"an enhancement called {name!r} is already registered")
        self._items[name] = cls
        return cls

    def unregister(self, name: str) -> None:
        self._items.pop(name, None)

    def get(self, name: str) -> type[Enhancement]:
        try:
            return self._items[name]
        except KeyError:
            known = ", ".join(sorted(self._items)) or "none"
            raise RuntimeFailure(
                404, "unknown_enhancement", f"No enhancement called {name!r}. Known: {known}.", field="enhancement"
            ) from None

    def names(self) -> list[str]:
        return sorted(self._items)

    def describe(self) -> list[dict]:
        out = []
        for name in self.names():
            cls = self._items[name]
            out.append(
                {
                    "name": name,
                    "description": cls.description,
                    "params_schema": cls.Params.model_json_schema(),
                }
            )
        return out


default_registry = Registry()
