"""Fixture core modulu: sinif + fonk + metot + nested + sabit + env.

Author: Selim Keskin
"""

import os
from typing import Any, Dict, List

MAX_RETRY = 3
API_KEY = os.environ.get("FIXTURE_API_KEY", "")


class BaseItem:
    """Base class (inheritance test)."""


class Item(BaseItem):
    """A simple data class."""

    def __init__(self, name: str, value: int = 0) -> None:
        self.name = name
        self.value = value

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict."""
        return {"name": self.name, "value": self.value}

    def nested_helper(self) -> int:
        """Method with a visible nested helper."""

        def _ikili(x: int) -> int:
            return x * 2

        return _ikili(self.value)


class NestedOnly:
    """A class containing only a nested class."""

    class Inner:
        """Inner class."""

        def run(self) -> str:
            return "inner"


def create_item(name: str) -> Item:
    """Item factory function."""
    return Item(name)


def call_helper(a: int, b: int) -> int:
    """Addition helper."""
    return a + b


def call_other(x: int) -> int:
    """Function calling call_helper (call-graph test)."""
    return call_helper(x, 1)


def standalone(x: List[str]) -> int:
    """Function that neither calls nor is called (dead-code candidate)."""
    return len(x)


def entrypoint() -> None:
    """Main entry (entrypoint test)."""
    call_other(1)


if __name__ == "__main__":
    entrypoint()
