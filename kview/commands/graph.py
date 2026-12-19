"""kview.commands.graph — deps, imported-by, callers, callees, call-tree, cycle.

Author: Selim Keskin
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from ..models import FileMap
from ..output import _cap, _err, _out
from ..queries import _all_callers, _find_symbol, _import_targets, _rel_to_module


def cmd_deps(a, files: Dict[str, FileMap]) -> int:
    mod = a.module
    # dosya yolu, modul adi (noktali) veya package adi (pkg -> pkg/__init__.py)
    target = None
    mod_path = mod.replace(".", os.sep)
    for path in files:
        if (
            path == mod
            or path == f"{mod_path}.py"
            or path == f"{mod_path}/__init__.py"
            or _rel_to_module(a.project, path) == mod
        ):
            target = path
            break
    if not target:
        return _err(f"module/file not found: {mod}", a)
    fm = files[target]
    return _out(
        {
            "modul": target,
            "ic_import": fm.imports_internal,
            "dis_import": fm.imports_external,
            "import_detay": fm.imports,
        },
        a,
    )


def cmd_imported_by(a, files: Dict[str, FileMap]) -> int:
    mod = a.module
    base = mod.split(".")[0]
    hits = []
    for path, fm in files.items():
        for m in fm.imports_internal:
            top = m.lstrip(".").split(".")[0]
            if top == base or m == mod:
                hits.append({"dosya": path, "import": m})
    return _out(
        {
            "modul": mod,
            "import_edilen_dosya": len(hits),
            "sonuclar": _cap(hits, a.limit),
        },
        a,
    )


def cmd_callers(a, files: Dict[str, FileMap]) -> int:
    hits = _all_callers(files, a.name)
    return _out(
        {"fonk": a.name, "cagiran": len(hits), "sonuclar": _cap(hits, a.limit)}, a
    )


def cmd_callees(a, files: Dict[str, FileMap]) -> int:
    found = _find_symbol(files, a.name)
    if not found:
        return _err(f"function not found: {a.name}", a)
    s = found[0]
    return _out(
        {
            "fonk": a.name,
            "dosya": s.file,
            "satir": s.line,
            "neyi_cagiriyor": _cap(s.calls, a.limit),
        },
        a,
    )


def cmd_call_tree(a, files: Dict[str, FileMap]) -> int:
    if not _find_symbol(files, a.name):
        return _err(f"function not found: {a.name}", a)
    # BFS downward (resolution from the last segment; labels keep the full name)
    visited = {a.name}
    queue = [(a.name, 0)]
    tree: List[Dict[str, Any]] = []
    while queue:
        cur, depth = queue.pop(0)
        if depth > a.derinlik:
            continue
        syms = _find_symbol(files, cur)
        calls = syms[0].calls if syms else []
        for c in calls:
            bare = c.rsplit(".", 1)[-1]
            if bare not in visited:
                visited.add(bare)
                tree.append({"fonk": c, "derinlik": depth + 1})
                queue.append((bare, depth + 1))
    return _out({"kok": a.name, "agac": _cap(tree, a.limit)}, a)


def cmd_cycle(a, files: Dict[str, FileMap]) -> int:
    """Circular imports: FULL module resolution (approximate only if unresolved)."""
    graph: Dict[str, List[str]] = {}
    for path, fm in files.items():
        targets: set = set()
        for imp in fm.imports:
            targets.update(
                _import_targets(
                    imp.get("module", ""), int(imp.get("level") or 0), path, files
                )
            )
        graph[path] = sorted(t for t in targets if t != path)
    # DFS cycle
    cycles = []
    visited: set = set()
    stack: List[str] = []

    def dfs(node: str) -> None:
        if node in visited:
            return
        visited.add(node)
        stack.append(node)
        for nb in graph.get(node, []):
            if nb in stack:
                cycles.append(stack[stack.index(nb) :] + [nb])
            elif nb in graph:
                dfs(nb)
        stack.pop()

    for n in graph:
        dfs(n)
    return _out({"dongu": len(cycles), "donguler": _cap(cycles, a.limit)}, a)
