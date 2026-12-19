"""kview.output — cikti/hata yardimcilari (JSON, --human).

Author: Selim Keskin
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _out(data: Any, a) -> int:
    if getattr(a, "human", False):
        _print_human(data)
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    return 0


def _print_human(obj: Any, indent: int = 0) -> None:
    pad = "  " * indent
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                print(f"{pad}{k}:")
                _print_human(v, indent + 1)
            else:
                print(f"{pad}{k}: {v}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, (dict, list)):
                print(f"{pad}[{i}]")
                _print_human(item, indent + 1)
            else:
                print(f"{pad}- {item}")
    else:
        print(f"{pad}{obj}")


def _err(msg: str, a) -> int:
    print(json.dumps({"hata": msg}, ensure_ascii=False), file=sys.stderr)
    if getattr(a, "human", False):
        print(f"HATA: {msg}", file=sys.stderr)
    return 1


def _cap(seq: list, limit: int) -> list:
    """limit <= 0 means unlimited; otherwise the first `limit` items (--limit 0 supported)."""
    return seq if limit <= 0 else seq[:limit]


def _norm_rel(project: Path, path: str) -> str:
    p = Path(path)
    if p.is_absolute():
        try:
            return str(p.relative_to(project))
        except ValueError:
            return path
    return path
