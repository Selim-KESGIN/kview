"""kview.parser — AST parser (rekursif scope; dosya -> FileMap).

Author: Selim Keskin
"""

from __future__ import annotations

import ast
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ClassInfo, FileMap, Symbol


def _unparse_safe(node: Optional[ast.expr]) -> Optional[str]:
    """Try to unparse an AST expression to text; return None on failure."""
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _call_target(f: ast.expr) -> Optional[str]:
    """Cagri hedefini TAM AD olarak dondur.

    - Name: 'detect_query_type'
    - Attribute (Name koklu): tam noktali zincir 'self.reranker.rerank'
    - Attribute (diger kok: fonk sonucu vb.): son attr 'rerank'
    """
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        parts: List[str] = []
        cur: ast.AST = f
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
            return ".".join(reversed(parts))
        return f.attr
    return None


def _env_name_from_node(n: ast.AST) -> Optional[str]:
    """Return the env var name for os.getenv('X') / os.environ.get('X') / os.environ['X']."""
    try:
        if isinstance(n, ast.Call):
            f = n.func
            if (
                isinstance(f, ast.Attribute)
                and f.attr == "getenv"
                and isinstance(f.value, ast.Name)
                and f.value.id == "os"
            ):
                if n.args and isinstance(n.args[0], ast.Constant):
                    v = n.args[0].value
                    if isinstance(v, str):
                        return v
            if (
                isinstance(f, ast.Attribute)
                and f.attr == "get"
                and isinstance(f.value, ast.Attribute)
                and f.value.attr == "environ"
                and isinstance(f.value.value, ast.Name)
                and f.value.value.id == "os"
            ):
                if n.args and isinstance(n.args[0], ast.Constant):
                    v = n.args[0].value
                    if isinstance(v, str):
                        return v
        if isinstance(n, ast.Subscript):
            base = n.value
            if (
                isinstance(base, ast.Attribute)
                and base.attr == "environ"
                and isinstance(base.value, ast.Name)
                and base.value.id == "os"
            ):
                sl = n.slice
                if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                    return sl.value
    except Exception:
        return None
    return None


def _make_symbol(
    node: ast.FunctionDef | ast.AsyncFunctionDef, rel: str, class_name: Optional[str]
) -> Symbol:
    """FunctionDef/AsyncFunctionDef -> full Symbol (module function or method)."""
    sig, params, ret = _sig_from_node(node)
    return Symbol(
        node.name,
        (
            "async"
            if isinstance(node, ast.AsyncFunctionDef)
            else ("method" if class_name else "func")
        ),
        rel,
        node.lineno,
        getattr(node, "end_lineno", node.lineno) or node.lineno,
        f"{node.name}{sig}",
        params,
        ast.get_docstring(node) or "",
        _decorator_names(node),
        ret,
        [],
        class_name,
    )


def _param_str(a: ast.arg, default: Optional[ast.expr] = None) -> str:
    """Single parameter text: name + annotation + default."""
    ann = f": {ast.unparse(a.annotation)}" if a.annotation else ""
    dflt = f" = {_unparse_safe(default)}" if default is not None else ""
    return f"{a.arg}{ann}{dflt}"


def _sig_from_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[str, List[str], Optional[str]]:
    """Signature, parameter list and return type (positional + kw-only defaults included)."""
    args = node.args
    params: List[str] = []
    # positional (posonly + args): defaults align with the last N arguments
    pos = list(args.posonlyargs) + list(args.args)
    defaults = args.defaults  # defaults align with the last N positional arguments
    offset = len(pos) - len(defaults)
    for idx, a in enumerate(pos):
        d = defaults[idx - offset] if idx >= offset else None
        params.append(_param_str(a, d))
    if args.vararg:
        ann = (
            f": {ast.unparse(args.vararg.annotation)}" if args.vararg.annotation else ""
        )
        params.append(f"*{args.vararg.arg}{ann}")
    # keyword-only: kw_defaults align with each kw-only arg (None = no default)
    for a, d in zip(args.kwonlyargs, args.kw_defaults or []):
        params.append(_param_str(a, d))
    if args.kwarg:
        ann = f": {ast.unparse(args.kwarg.annotation)}" if args.kwarg.annotation else ""
        params.append(f"**{args.kwarg.arg}{ann}")
    returns = ast.unparse(node.returns) if node.returns else None
    sig = f"({', '.join(params)})"
    if returns:
        sig += f" -> {returns}"
    return sig, params, returns


def _decorator_names(node: ast.AST) -> List[str]:
    out = []
    for d in getattr(node, "decorator_list", []):
        try:
            out.append(ast.unparse(d))
        except Exception:
            out.append("?")
    return out


def _resolve_import_module(alias: str) -> str:
    return alias


def _local_tops(root: Path) -> set:
    """All top-level module/package names in the project root (computed once)."""
    tops: set = set()
    for p in root.rglob("*.py"):
        try:
            rel = p.relative_to(root)
        except ValueError:
            continue
        tops.add(rel.parts[0] if len(rel.parts) > 1 else p.stem)
    try:
        for d in root.iterdir():
            if d.is_dir() and not d.name.startswith((".", "_")):
                tops.add(d.name)
    except Exception:
        pass
    tops.discard("__pycache__")
    return tops


def _parse_file(path: Path, root: Path, local_tops: set) -> FileMap:
    rel = str(path.relative_to(root))
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        return FileMap(rel, 0, "", [], [], [], [], [], [], errors=f"okuma: {e}")
    try:
        # silence warnings from the source file (invalid escapes etc.); keep stderr clean
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(src, filename=str(path))
    except SyntaxError as e:
        return FileMap(
            rel,
            len(src.splitlines()),
            "",
            [],
            [],
            [],
            [],
            [],
            [],
            errors=f"sintaks: {e}",
        )

    lines = len(src.splitlines())
    mod_doc = ast.get_docstring(tree) or ""

    imports: List[Dict[str, Any]] = []
    imports_internal: List[str] = []
    imports_external: List[str] = []
    top_funcs: List[Symbol] = []
    classes: List[ClassInfo] = []
    method_symbols: List[Symbol] = []
    nested_symbols: List[Symbol] = []
    nested_classes: List[ClassInfo] = []
    all_names: List[str] = []
    main_block: Optional[Dict[str, Any]] = None
    globals_: List[str] = []
    constants: List[Dict[str, Any]] = []
    calls_by_symbol: Dict[str, List[str]] = {}

    top_level_ids = {id(n) for n in tree.body}
    control_types = (
        ast.If,
        ast.Try,
        ast.For,
        ast.While,
        ast.With,
        ast.ExceptHandler,
        ast.Match,
    )

    def _is_internal(mod: str) -> bool:
        if not mod:
            return True  # relative import (from . import x)
        top = mod.lstrip(".").split(".")[0]
        return top in local_tops

    def _record_calls(prefix: str, node: ast.AST) -> None:
        adlar: List[str] = []
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                t = _call_target(n.func)
                if t:
                    adlar.append(t)
        if adlar:
            calls_by_symbol[f"{rel}::{prefix}"] = sorted(set(adlar))

    def _add_import(node: ast.Import | ast.ImportFrom) -> None:
        kosullu = id(node) not in top_level_ids
        if isinstance(node, ast.Import):
            for a in node.names:
                mod = a.name
                imports.append(
                    {
                        "type": "import",
                        "module": mod,
                        "names": [a.asname or a.name],
                        "satir": node.lineno,
                        "kosullu": kosullu,
                    }
                )
                (imports_internal if _is_internal(mod) else imports_external).append(
                    mod
                )
        else:
            mod = node.module or ""
            names = [a.name for a in node.names]
            imports.append(
                {
                    "type": "from",
                    "module": mod,
                    "names": names,
                    "level": node.level,
                    "satir": node.lineno,
                    "kosullu": kosullu,
                }
            )
            if mod:
                (imports_internal if _is_internal(mod) else imports_external).append(
                    mod
                )
            elif node.level:
                imports_internal.append(f".{'.' * node.level}")

    def _bases_of(node: ast.ClassDef) -> List[str]:
        bases: List[str] = []
        for b in node.bases:
            try:
                bases.append(ast.unparse(b))
            except Exception:
                bases.append("?")
        return bases

    def _handle_class(node: ast.ClassDef, top_level: bool) -> None:
        """Class + its direct methods + nested classes/conditional defs (recursive)."""
        methods: List[str] = []
        attrs: List[str] = []
        for m in node.body:
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.append(m.name)
                _record_calls(f"{node.name}.{m.name}", m)
                method_symbols.append(_make_symbol(m, rel, node.name))
                _walk_func_inner(m, node.name)
            elif isinstance(m, ast.ClassDef):
                _handle_class(m, False)  # nested class
            elif isinstance(m, ast.Assign):
                for t in m.targets:
                    if isinstance(t, ast.Name):
                        attrs.append(t.id)
            elif isinstance(m, ast.AnnAssign) and isinstance(m.target, ast.Name):
                attrs.append(m.target.id)
            elif isinstance(m, control_types):
                _walk_control(m, node.name)
            elif isinstance(m, (ast.Import, ast.ImportFrom)):
                _add_import(m)
        ci = ClassInfo(
            node.name,
            rel,
            node.lineno,
            getattr(node, "end_lineno", node.lineno),
            ast.get_docstring(node) or "",
            _bases_of(node),
            methods,
            attrs,
            _decorator_names(node),
        )
        (classes if top_level else nested_classes).append(ci)

    def _walk_control(node: ast.AST, class_name: Optional[str]) -> None:
        """Inside control flow: capture functions/classes/imports (conditional defs)."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if class_name is not None:
                    method_symbols.append(_make_symbol(child, rel, class_name))
                    _record_calls(f"{class_name}.{child.name}", child)
                else:
                    nested_symbols.append(_make_symbol(child, rel, None))
                    _record_calls(child.name, child)
                _walk_func_inner(child, class_name)
            elif isinstance(child, ast.ClassDef):
                _handle_class(child, False)
            elif isinstance(child, (ast.Import, ast.ImportFrom)):
                _add_import(child)
            elif isinstance(child, control_types):
                _walk_control(child, class_name)

    def _walk_func_inner(node: ast.AST, class_name: Optional[str]) -> None:
        """Nested functions/classes inside a function/method body."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nested_symbols.append(_make_symbol(child, rel, class_name))
                _record_calls(
                    f"{class_name}.{child.name}" if class_name else child.name, child
                )
                _walk_func_inner(child, class_name)
            elif isinstance(child, ast.ClassDef):
                _handle_class(child, False)
            elif isinstance(child, control_types):
                _walk_control(child, class_name)
            elif isinstance(child, (ast.Import, ast.ImportFrom)):
                _add_import(child)

    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _add_import(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            top_funcs.append(_make_symbol(node, rel, None))
            _record_calls(node.name, node)
            _walk_func_inner(node, None)
        elif isinstance(node, ast.ClassDef):
            _handle_class(node, True)
        elif isinstance(node, ast.If):
            # __main__ block detection (AST): if __name__ == "__main__":
            t = node.test
            if (
                isinstance(t, ast.Compare)
                and isinstance(t.left, ast.Name)
                and t.left.id == "__name__"
                and len(t.ops) == 1
                and isinstance(t.ops[0], ast.Eq)
                and len(t.comparators) == 1
                and isinstance(t.comparators[0], ast.Constant)
                and t.comparators[0].value == "__main__"
            ):
                mb_calls: List[str] = []
                for n in ast.walk(node):
                    if isinstance(n, ast.Call):
                        f = n.func
                        if isinstance(f, ast.Name):
                            mb_calls.append(f.id)
                        elif isinstance(f, ast.Attribute):
                            mb_calls.append(f.attr)
                main_block = {"satir": node.lineno, "cagrilar": sorted(set(mb_calls))}
        elif isinstance(node, ast.Assign):
            vstr = _unparse_safe(node.value)
            is_all = (
                isinstance(node.value, (ast.List, ast.Tuple))
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "__all__"
            )
            if is_all:
                val = node.value
                if isinstance(val, (ast.List, ast.Tuple)):
                    for elt in val.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            all_names.append(elt.value)
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    globals_.append(t.id)
                    if vstr is not None:
                        constants.append(
                            {"name": t.id, "deger": vstr[:200], "satir": node.lineno}
                        )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id.isupper():
                globals_.append(node.target.id)
                vstr = _unparse_safe(node.value)
                if vstr is not None:
                    constants.append(
                        {
                            "name": node.target.id,
                            "deger": vstr[:200],
                            "satir": node.lineno,
                        }
                    )

    # environment variable usages (os.getenv / os.environ)
    env_vars: List[Dict[str, Any]] = []
    seen_env: set = set()
    for n in ast.walk(tree):
        name = _env_name_from_node(n)
        if name and name not in seen_env:
            seen_env.add(name)
            env_vars.append({"env": name, "satir": getattr(n, "lineno", 0)})

    fm = FileMap(
        rel,
        lines,
        mod_doc,
        imports,
        imports_internal,
        imports_external,
        globals_,
        classes,
        top_funcs,
        constants=constants,
        env_vars=env_vars,
        method_symbols=method_symbols,
        nested_symbols=nested_symbols,
        nested_classes=nested_classes,
        all_names=all_names,
        main_block=main_block,
    )
    # attach calls to symbols (module functions + methods + nested)
    for s in top_funcs:
        s.calls = calls_by_symbol.get(f"{rel}::{s.name}", [])
    for s in method_symbols:
        s.calls = calls_by_symbol.get(f"{rel}::{s.class_name}.{s.name}", [])
    for s in nested_symbols:
        prefix = (
            f"{rel}::{s.class_name}.{s.name}" if s.class_name else f"{rel}::{s.name}"
        )
        s.calls = calls_by_symbol.get(prefix, [])
    for c in classes:
        for mn in c.methods:
            cmethods_calls = calls_by_symbol.get(f"{rel}::{c.name}.{mn}", [])
            # methods are not in the functions list; keep the class link for context
            c.methods = c.methods  # (unchanged)
            _ = cmethods_calls
    return fm
