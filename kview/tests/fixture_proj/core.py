"""Fixture core modulu: sinif + fonk + metot + nested + sabit + env.

Author: Selim Keskin
"""

import os
from typing import Any, Dict, List

MAX_RETRY = 3
API_KEY = os.environ.get("FIXTURE_API_KEY", "")


class BaseItem:
    """Taban sinif (kalitim testi)."""


class Item(BaseItem):
    """Basit bir veri sinifi."""

    def __init__(self, name: str, value: int = 0) -> None:
        self.name = name
        self.value = value

    def to_dict(self) -> Dict[str, Any]:
        """dict'e cevir."""
        return {"name": self.name, "value": self.value}

    def nested_helper(self) -> int:
        """Yuzeyde gorunen metot."""

        def _ikili(x: int) -> int:
            return x * 2

        return _ikili(self.value)


class NestedOnly:
    """Yalnizca ic icine gmis sinif iceren sinif."""

    class Inner:
        """Ic sinif."""

        def run(self) -> str:
            return "inner"


def create_item(name: str) -> Item:
    """Item factory fonksiyonu."""
    return Item(name)


def call_helper(a: int, b: int) -> int:
    """Toplama yardimcisi."""
    return a + b


def call_other(x: int) -> int:
    """call_helper'i cagiran fonk (call graph testi)."""
    return call_helper(x, 1)


def standalone(x: List[str]) -> int:
    """Hicbir yeri cagirmayan, hic cagrilmayan fonk (dead-code adayi)."""
    return len(x)


def entrypoint() -> None:
    """Ana giris (entrypoint testi)."""
    call_other(1)


if __name__ == "__main__":
    entrypoint()
