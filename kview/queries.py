"""kview.queries — sembol/call-graph sorgu yardimcilari.

Author: Selim Keskin
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ClassInfo, FileMap, Symbol


def _doc_of(files: Dict[str, FileMap], dosya: str, n: int = 80) -> str:
    """Module docstring preview (empty string when the file is not in the map)."""
    fm = files.get(dosya)
    return (fm.docstring if fm else "")[:n]


def _iter_symbols(files: Dict[str, FileMap]):
    for path, fm in files.items():
        for f in fm.functions:
            yield f
        for m in fm.method_symbols:
            yield m


def _find_symbol(files: Dict[str, FileMap], name: str) -> List[Symbol]:
    out: List[Symbol] = []
    for s in _iter_symbols(files):
        if s.name == name or s.name == name.split(".")[-1]:
            out.append(s)
    return out


def _find_class(files: Dict[str, FileMap], name: str) -> List[ClassInfo]:
    out: List[ClassInfo] = []
    for fm in files.values():
        for c in list(fm.classes) + list(fm.nested_classes):
            if c.name == name:
                out.append(c)
    return out


def _rel_to_module(root: Path, rel: str) -> str:
    return (
        rel[:-3].replace(os.sep, ".")
        if rel.endswith(".py")
        else rel.replace(os.sep, ".")
    )


def _detect_entrypoints(files: Dict[str, FileMap]) -> List[Dict[str, Any]]:
    """Entrypoints: (1) AST-detected __main__ block (primary), (2) main/run/cli/app + CLI decorators."""
    out: List[Dict[str, Any]] = []
    seen_main: set = set()
    for path, fm in files.items():
        # 1) __main__ block (AST) — the most reliable entrypoint signal
        if fm.main_block:
            seen_main.add(path)
            out.append(
                {
                    "dosya": path,
                    "tur": "__main__",
                    "satir": fm.main_block["satir"],
                    "cagrilar": fm.main_block["cagrilar"],
                }
            )
        # 2) main/run/cli/app functions + CLI decorators (for files without __main__)
        for f in fm.functions:
            if f.name in ("main", "run", "cli", "app") or any(
                "argparse" in d or "click" in d or "typer" in d for d in f.decorators
            ):
                if path not in seen_main:
                    out.append(
                        {"dosya": path, "tur": "fonk", "fonk": f.name, "satir": f.line}
                    )
    return out


def _symbol_at(files: Dict[str, FileMap], path: str, lineno: int) -> Optional[str]:
    """Label of the INNERMOST symbol containing the line (functions + methods)."""
    fm = files.get(path)
    if not fm:
        return None
    best: Optional[str] = None
    best_start = -1
    for f in list(fm.functions) + list(fm.method_symbols):
        if f.line and f.line <= lineno <= f.end_line and f.line > best_start:
            label = f"{f.class_name}.{f.name}" if f.class_name else f.name
            best, best_start = label, f.line
    return best


def _call_matches(calls: List[str], name: str) -> bool:
    """Full-name match: bare 'f' or dotted-tail 'x.y.f'."""
    suf = f".{name}"
    return any(c == name or c.endswith(suf) for c in calls)


def _all_symbols(files: Dict[str, FileMap]) -> List[Symbol]:
    """All symbols: module functions + methods + nested (call-graph edges)."""
    out: List[Symbol] = []
    for fm in files.values():
        out.extend(fm.functions)
        out.extend(fm.method_symbols)
        out.extend(fm.nested_symbols)
    return out


def _all_callers(files: Dict[str, FileMap], name: str) -> List[Dict[str, Any]]:
    """Find who calls a name: module functions + methods + nested (full call graph)."""
    hits: List[Dict[str, Any]] = []
    for s in _all_symbols(files):
        if _call_matches(s.calls, name) and s.name != name:
            hits.append(
                {
                    "dosya": s.file,
                    "fonk": f"{s.class_name}.{s.name}" if s.class_name else s.name,
                    "satir": s.line,
                }
            )
    return hits


def _import_targets(
    mod: str, level: int, imp_file: str, files: Dict[str, FileMap]
) -> List[str]:
    """Resolve an import to file paths (fall back to a package-level approximation)."""
    cands: List[str] = []
    if mod:
        if level:
            # relative: from .sub import X — the target lives inside the package of imp_file
            parts = imp_file.split("/")
            base = "/".join(parts[:-1])
            rel = f"{base}/{mod}" if base else mod
        else:
            rel = mod
        rel = rel.replace(".", "/")
        # Note: the a/__init__.py edge is NOT added for dotted imports — a package
        # runtime artifact would pollute every cycle report (explicit targets only).
        cands = [f"{rel}.py", f"{rel}/__init__.py"]
    elif level:
        # from . import X (empty module, level>0): target = the package of imp_file
        parts = imp_file.split("/")
        if len(parts) > 1 or imp_file == "__init__.py":
            base = "/".join(parts[:-1])
            if base:
                cands.append(f"{base}/__init__.py")
    # return the full resolution when found
    found = [c for c in cands if c in files]
    if found:
        return found
    # cozulmedi: GENUIN package importlarda (mod = "agents" ve agents/ package) approx
    if mod and not level and "." not in mod and f"{mod}/__init__.py" in files:
        return [p for p in files if p.startswith(f"{mod}/") and p != imp_file]
    return []
