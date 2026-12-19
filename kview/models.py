"""kview.models — veri modelleri (Symbol, ClassInfo, FileMap).

Author: Selim Keskin
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Symbol:
    """A function or method."""

    name: str
    kind: str  # func | method | async
    file: str  # relative path
    line: int
    end_line: int
    signature: str
    params: List[str]
    docstring: str
    decorators: List[str]
    returns: Optional[str] = None
    calls: List[str] = field(default_factory=list)
    class_name: Optional[str] = None


@dataclass
class ClassInfo:
    name: str
    file: str
    line: int
    end_line: int
    docstring: str
    bases: List[str]
    methods: List[str]
    attributes: List[str]
    decorators: List[str]


@dataclass
class FileMap:
    path: str
    lines: int
    docstring: str
    imports: List[Dict[str, Any]]
    imports_internal: List[str]
    imports_external: List[str]
    globals: List[str]
    classes: List[ClassInfo]
    functions: List[Symbol]
    errors: Optional[str] = None
    constants: List[Dict[str, Any]] = field(default_factory=list)
    env_vars: List[Dict[str, Any]] = field(default_factory=list)
    method_symbols: List[Symbol] = field(default_factory=list)
    nested_symbols: List[Symbol] = field(default_factory=list)
    nested_classes: List[ClassInfo] = field(default_factory=list)
    all_names: List[str] = field(default_factory=list)
    main_block: Optional[Dict[str, Any]] = None
