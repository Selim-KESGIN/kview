#!/usr/bin/env python3
"""kview.mapgen — project map bundle (interfaces, call trees, schemas, smells, dead code).

Adapted from the agent_map_generator prototype (Sep 2026) with the fixes:
per-module transitive dependencies, tomllib parsing, JSON-only output
(msgpack/.mpk removed), simplified builtin-type whitelist, string-literal-only
CREATE TABLE detection.

Author: Selim Keskin
"""

import ast
import builtins as _builtins
import json
import os
import re
import tempfile
import tomllib
from collections import defaultdict
from datetime import datetime
from multiprocessing import Pool, cpu_count
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

# Builtin types whitelist - Comprehensive False Positive Protection
# Builtins + typing + stdlib exceptions only (no project-specific constants).
BUILTIN_TYPES = {
    "str", "int", "float", "bool", "list", "dict", "tuple", "set", "frozenset",
    "object", "type", "None", "classmethod", "staticmethod", "super", "slice",
    "bytes", "bytearray", "memoryview", "complex", "range", "enumerate", "zip",
    "map", "filter", "reversed", "sorted", "len", "print", "open", "input",
    "repr", "hash", "id", "format", "vars", "dir", "globals", "locals",
    "any", "all", "abs", "sum", "min", "max", "round", "divmod", "pow",
    "iter", "next", "isinstance", "issubclass", "getattr", "setattr", "delattr",
    "hasattr", "callable", "exit", "help",
    "Any", "Optional", "Union", "Callable", "Generic", "Type", "TypeVar",
    "Dict", "List", "Tuple", "Set", "FrozenSet", "Mapping", "MutableMapping",
    "Sequence", "MutableSequence", "Iterable", "Iterator", "Generator",
    "Awaitable", "Coroutine", "AsyncIterable", "AsyncIterator",
    "AsyncContextManager", "ContextManager", "AbstractSet", "Reversible",
    "Hashable", "Sized", "Annotated", "Literal", "Protocol", "TypedDict",
    "Self", "ParamSpec", "Concatenate", "NoReturn", "ClassVar", "Final",
    "Text", "Pattern", "Match", "IO",
    "Ellipsis", "True", "False", "NotImplemented",
}

EXCEPTION_TYPES = {
    n for n in dir(_builtins)
    if isinstance(getattr(_builtins, n, None), type)
    and issubclass(getattr(_builtins, n), BaseException)
}

LOCAL_VARIABLES = {
    "i", "j", "k", "x", "y", "z", "item", "val", "data", "result", "self", "args", "kwargs", "_",
}


def _is_camel_case_global(name: str) -> bool:
    """Check if name follows CamelCase convention (class-like naming)."""
    if not name or not name[0].isalpha():
        return False
    return name[0].isupper()


class AgentSourceVisitor(ast.NodeVisitor):
    """Master unified single-pass visitor: relational DB, metadata layers, explicit doc tracking."""

    def __init__(self, rel_path: str, is_test: bool):
        self.rel_path = rel_path
        self.is_test = is_test
        self.current_class: Optional[str] = None
        self.current_function: Optional[str] = None
        self.loop_depth = 0
        self.in_try_block = False

        # Structural Telemetry State
        self.docstring = ""
        self.module_level_globals: Set[str] = set()
        self.global_definitions: Dict[str, Dict[str, Any]] = {}
        self.try_catch_blocks: List[Dict[str, Any]] = []
        self.router_mounts: List[Dict[str, Any]] = []
        self.prisma_tables: List[Dict[str, Any]] = []
        self.direct_imports: List[Dict[str, Any]] = []
        self.import_dependencies: Set[str] = set()
        self.static_imports: List[str] = []
        self.runtime_imports: List[str] = []
        self.code_smells: List[Dict[str, Any]] = []
        self.async_funcs: Dict[str, int] = {}
        self.async_calls: List[Dict[str, Any]] = []
        self.response_schemas: List[Dict[str, Any]] = []
        self.called_funcs: Dict[str, List[str]] = defaultdict(list)
        self.external_calls: List[Dict[str, Any]] = []
        self.io_calls: List[Dict[str, Any]] = []
        self.name_usages: List[Tuple[str, int]] = []
        self.function_locals: Set[str] = set()
        self.dsn_signals: List[str] = []

        # Classes, Functions, and Deep Relational DB Data Hubs
        self.classes_meta: Dict[str, Dict[str, Any]] = {}
        self.standalone_functions: Dict[str, Dict[str, Any]] = {}
        self.func_metrics: Dict[str, Dict[str, Any]] = {}
        self.orm_tables_discovered: Dict[str, Dict[str, Any]] = {}

        # Absolute Doc Coverage Tracking
        self.missing_docs_manifest: List[Dict[str, Any]] = []
        self.total_entities_counted = 0
        self.covered_entities_counted = 0

        # Type Hint Monitoring
        self.total_args = 0
        self.hinted_args = 0
        self.annotated_functions: List[Dict[str, Any]] = []

    def visit_Module(self, node: ast.Module):
        """Extract module-level docstring."""
        self.docstring = (ast.get_docstring(node) or "").strip()
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import):
        """Parse static/dynamic import declarations."""
        for alias in node.names:
            name = alias.asname if alias.asname else alias.name
            self.import_dependencies.add(alias.name)
            self.direct_imports.append({"name": alias.name, "alias": alias.asname})
            imp_str = ast.unparse(node).strip()
            if self.in_try_block:
                self.runtime_imports.append(imp_str)
            else:
                self.static_imports.append(imp_str)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        """Parse from-import declarations."""
        module_name = node.module if node.module else ""
        for alias in node.names:
            import_name = alias.asname if alias.asname else alias.name
            full_import = f"{module_name}.{alias.name}" if module_name else alias.name
            self.import_dependencies.add(full_import)
            self.direct_imports.append({"module": module_name, "name": alias.name, "alias": alias.asname})
            imp_str = ast.unparse(node).strip()
            if self.in_try_block:
                self.runtime_imports.append(imp_str)
            else:
                self.static_imports.append(imp_str)
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try):
        old_try = self.in_try_block
        self.in_try_block = True
        self.try_catch_blocks.append({
            "line": node.lineno,
            "handlers": [ast.unparse(h.type) if h.type else "Exception (Catch-All)" for h in node.handlers],
            "has_finally": len(node.finalbody) > 0,
        })
        for stmt in node.body:
            self.visit(stmt)
        self.in_try_block = old_try
        for h in node.handlers:
            self.visit(h)
        for stmt in node.orelse:
            self.visit(stmt)
        for stmt in node.finalbody:
            self.visit(stmt)

    def visit_ClassDef(self, node: ast.ClassDef):
        old_class = self.current_class
        self.current_class = node.name
        self.module_level_globals.add(node.name)
        self.total_entities_counted += 1

        is_pydantic = any(
            isinstance(b, ast.Name) and b.id in {"BaseModel", "BaseSettings", "Settings"}
            for b in node.bases
        )
        is_enum = any(
            isinstance(b, ast.Name) and (b.id == "Enum" or (isinstance(b, ast.Attribute) and b.attr == "Enum"))
            for b in node.bases
        )
        type_label = "enum" if is_enum else ("pydantic_model" if is_pydantic else "class")

        class_doc = (ast.get_docstring(node) or "").strip()
        if not class_doc:
            self.missing_docs_manifest.append({
                "file": self.rel_path,
                "entity": f"Class: {node.name}",
                "line": node.lineno,
            })
        else:
            self.covered_entities_counted += 1

        if not (self.is_test or node.name.startswith("Test") or node.name.startswith("test_")):
            self.global_definitions[node.name] = {
                "path": self.rel_path, "type": type_label,
                "all_occurrences": [{"path": self.rel_path, "class": node.name, "line": node.lineno}],
            }
            methods_count = sum(1 for c in node.body if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)))
            if methods_count > 20:
                self.code_smells.append({
                    "type": "god_class",
                    "severity": "HIGH" if methods_count > 50 else "MEDIUM",
                    "name": node.name, "line": node.lineno,
                    "detail": f"{methods_count} methods",
                })

        self.classes_meta[node.name] = {
            "type": type_label, "doc": class_doc, "methods": {},
        }

        # SQLAlchemy Relational Sieve Layer
        for item in node.body:
            if isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name) and target.id == "__tablename__":
                        if isinstance(item.value, ast.Constant):
                            tname = item.value.value
                            self.orm_tables_discovered[tname] = {
                                "name": tname, "source": self.rel_path, "class": node.name,
                                "line": item.lineno, "fields": [], "relationships": [], "indexes": [],
                            }

        self.generic_visit(node)
        self.current_class = old_class

    def _register_func_meta(self, node: Union[ast.FunctionDef, ast.AsyncFunctionDef], is_async: bool):
        old_func = self.current_function
        self.current_function = node.name
        self.total_entities_counted += 1

        if is_async:
            self.async_funcs[node.name] = node.lineno

        func_doc = (ast.get_docstring(node) or "").strip()
        if not func_doc:
            entity_label = (
                f"Method: {self.current_class}.{node.name}"
                if self.current_class
                else f"Function: {node.name}"
            )
            self.missing_docs_manifest.append({
                "file": self.rel_path,
                "entity": entity_label,
                "line": node.lineno,
            })
        else:
            self.covered_entities_counted += 1

        m_occ = {"path": self.rel_path, "class": self.current_class, "line": node.lineno}
        if not self.is_test and "test_" not in node.name:
            if self.current_class:
                full_name = f"{self.current_class}.{node.name}"
                self.global_definitions[node.name] = {
                    "path": self.rel_path, "type": "method", "class": self.current_class,
                    "all_occurrences": [m_occ],
                }
                self.global_definitions[full_name] = {
                    "path": self.rel_path, "type": "method", "class": self.current_class,
                    "all_occurrences": [m_occ],
                }
            else:
                self.module_level_globals.add(node.name)
                self.global_definitions[node.name] = {
                    "path": self.rel_path, "type": "standalone",
                    "all_occurrences": [{"path": self.rel_path, "class": None, "line": node.lineno}],
                }

        func_len = (node.end_lineno - node.lineno) if node.end_lineno else 0
        if func_len > 50:
            self.code_smells.append({
                "type": "long_function",
                "severity": "HIGH" if func_len > 100 else "MEDIUM",
                "name": node.name, "line": node.lineno,
                "detail": f"{func_len} lines",
            })

        param_count = len([a for a in node.args.args if a.arg not in ("self", "cls")])
        if param_count > 5:
            self.code_smells.append({
                "type": "too_many_parameters",
                "severity": "MEDIUM",
                "name": node.name, "line": node.lineno,
                "detail": f"{param_count} parameters",
            })

        # Type hint parameter tracking
        f_total_args, f_hinted_args = 0, 0
        args_payload = []
        for arg in node.args.args:
            if arg.arg not in ("self", "cls"):
                f_total_args += 1
                arg_type = ast.unparse(arg.annotation) if arg.annotation else "Any"
                args_payload.append({
                    "name": arg.arg, "type": arg_type,
                    "has_hint": arg.annotation is not None,
                })
                if arg.annotation:
                    f_hinted_args += 1

        self.total_args += f_total_args
        self.hinted_args += f_hinted_args
        return_type = ast.unparse(node.returns) if node.returns else "Any"

        func_schema = {
            "name": node.name,
            "total_args": f_total_args,
            "hinted_args": f_hinted_args,
            "has_return_hint": node.returns is not None,
            "return_type": return_type,
            "doc_summary": func_doc.splitlines()[0] if func_doc else "",
        }
        self.annotated_functions.append(func_schema)

        interface_payload = {
            "args": args_payload,
            "returns": return_type,
            "doc_summary": func_schema["doc_summary"],
        }
        if self.current_class:
            self.classes_meta[self.current_class]["methods"][node.name] = interface_payload
        else:
            self.standalone_functions[node.name] = interface_payload

        # Endpoint mapping
        is_route = False
        for decorator in node.decorator_list:
            dec_str = ast.unparse(decorator)
            if any(m in dec_str for m in [".get(", ".post(", ".put(", ".delete(", ".patch("]):
                is_route = True
        if is_route and node.returns:
            self.response_schemas.append({
                "function": node.name,
                "line": node.lineno,
                "return_type": return_type,
                "decorators": [ast.unparse(d) for d in node.decorator_list],
            })

        self.func_metrics[node.name] = {
            "line": node.lineno,
            "cyclomatic_complexity": 1,
            "statement_count": len(node.body),
            "has_async": is_async,
            "max_loop_depth": 0,
        }

        self.generic_visit(node)
        self.current_function = old_func

    def visit_FunctionDef(self, node: ast.FunctionDef):
        self._register_func_meta(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        self._register_func_meta(node, is_async=True)

    def visit_Assign(self, node: ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name):
                if self.current_function:
                    self.function_locals.add(target.id)
                else:
                    self.module_level_globals.add(target.id)
                    if not self.is_test:
                        self.global_definitions[target.id] = {
                            "path": self.rel_path,
                            "type": "class_variable" if self.current_class else "module_variable",
                            "class": self.current_class,
                            "all_occurrences": [{"path": self.rel_path, "class": self.current_class, "line": node.lineno}],
                        }
                    if any(kw in target.id.upper() for kw in ["DSN", "DATABASE_URL", "DB_URL"]) and isinstance(node.value, ast.Constant):
                        self.dsn_signals.append(str(node.value.value))
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign):
        if isinstance(node.target, ast.Name):
            if self.current_function:
                self.function_locals.add(node.target.id)
            else:
                self.module_level_globals.add(node.target.id)
                if not self.is_test:
                    self.global_definitions[node.target.id] = {
                        "path": self.rel_path,
                        "type": "class_variable" if self.current_class else "module_variable",
                        "class": self.current_class,
                        "all_occurrences": [{"path": self.rel_path, "class": self.current_class, "line": node.lineno}],
                    }
                    # Track Modern SQLAlchemy Mapped Column Field Types
                    if self.current_class:
                        annotation_str = ast.unparse(node.annotation)
                        for tname in self.orm_tables_discovered:
                            if self.orm_tables_discovered[tname]["class"] == self.current_class:
                                self.orm_tables_discovered[tname]["fields"].append({
                                    "name": node.target.id, "type": annotation_str, "line": node.lineno,
                                })
        self.generic_visit(node)

    def visit_If(self, node: ast.If):
        if self.current_function:
            self.func_metrics[self.current_function]["cyclomatic_complexity"] += 1
        self.generic_visit(node)

    def _track_loop(self, node: ast.AST):
        if self.current_function:
            self.func_metrics[self.current_function]["cyclomatic_complexity"] += 1
        self.loop_depth += 1
        if self.current_function:
            self.func_metrics[self.current_function]["max_loop_depth"] = max(
                self.func_metrics[self.current_function]["max_loop_depth"], self.loop_depth
            )
        self.generic_visit(node)
        self.loop_depth -= 1

    def visit_For(self, node: ast.For):
        self._track_loop(node)

    def visit_While(self, node: ast.While):
        self._track_loop(node)

    def visit_AsyncFor(self, node: ast.AsyncFor):
        self._track_loop(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        if self.current_function:
            self.func_metrics[self.current_function]["cyclomatic_complexity"] += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp):
        if self.current_function:
            self.func_metrics[self.current_function]["cyclomatic_complexity"] += len(node.values) - 1
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name):
        self.name_usages.append((node.id, node.lineno))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        call_str = ast.unparse(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "include_router":
            self.router_mounts.append({"file": self.rel_path, "line": node.lineno, "node": call_str})

        sql_literal = next(
            (
                a.value
                for a in node.args
                if isinstance(a, ast.Constant)
                and isinstance(a.value, str)
                and "CREATE TABLE" in a.value.upper()
            ),
            None,
        )
        if sql_literal:
            table_match = re.search(
                r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"']?(\w+)[\"']?",
                sql_literal, re.IGNORECASE,
            )
            if table_match:
                self.prisma_tables.append({
                    "name": table_match.group(1),
                    "file": self.rel_path,
                    "line": node.lineno,
                    "raw_sql": sql_literal[:200],
                })

        # Track Explicit Legacy SQLAlchemy Table Column Bindings
        if isinstance(node.func, ast.Name) and node.func.id == "Table" and len(node.args) > 0:
            if isinstance(node.args[0], ast.Constant):
                tname = node.args[0].value
                if tname not in self.orm_tables_discovered:
                    self.orm_tables_discovered[tname] = {
                        "name": tname, "source": self.rel_path, "line": node.lineno,
                        "fields": [], "relationships": [], "indexes": [],
                    }
                for arg in node.args:
                    if isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name) and arg.func.id == "Column":
                        if arg.args and isinstance(arg.args[0], ast.Constant):
                            col_name = arg.args[0].value
                            col_type = ast.unparse(arg.args[1]) if len(arg.args) > 1 else "String"
                            self.orm_tables_discovered[tname]["fields"].append({
                                "name": col_name, "type": col_type, "line": arg.lineno,
                            })

        if self.current_function:
            if isinstance(node.func, ast.Name):
                self.called_funcs[self.current_function].append(node.func.id)
                self.async_calls.append({
                    "caller": self.current_function,
                    "line": node.lineno,
                    "callee": node.func.id,
                    "call_line": node.lineno,
                })
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                self.called_funcs[self.current_function].append(node.func.attr)

            KNOWN_HTTP_CLIENTS = {"requests", "httpx", "aiohttp", "urllib", "urllib3", "http"}
            KNOWN_HTTP_ATTRS = {"session", "client", "conn", "http"}
            is_external = False
            service_name, call_type = "", "unknown"

            if isinstance(node.func, ast.Name):
                if node.func.id in KNOWN_HTTP_CLIENTS or node.func.id.endswith("_client"):
                    is_external, service_name, call_type = True, node.func.id, "http_client"
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                base_name = node.func.value.id
                if base_name in KNOWN_HTTP_CLIENTS:
                    is_external, service_name, call_type = True, base_name, "http_client"
                elif base_name in KNOWN_HTTP_ATTRS and node.func.attr in {"post", "get", "put", "delete", "patch"}:
                    is_external, service_name, call_type = True, base_name, "http_method"

            if is_external:
                self.external_calls.append({
                    "caller": self.current_function,
                    "service": service_name,
                    "type": call_type,
                    "line": node.lineno,
                    "context": call_str[:100],
                })

            if isinstance(node.func, ast.Attribute) and node.func.attr in {
                'open', 'read', 'write', 'execute', 'fetch', 'commit', 'rollback', 'connect', 'send', 'recv',
            }:
                self.io_calls.append({
                    "function": self.current_function,
                    "line": node.lineno,
                    "call": call_str[:120],
                })

        self.generic_visit(node)


def _parallel_file_worker(args: Tuple[Path, Path]) -> Dict[str, Any]:
    """Worker: runs the unified single-pass visitor (parallel)."""
    file_path, project_path = args
    rel_path = str(file_path.relative_to(project_path))
    result: Dict[str, Any] = {
        "rel_path": rel_path,
        "file_path": str(file_path),
        "type": "unknown",
        "payload": None,
        "error": None,
    }

    try:
        if file_path.suffix == ".py":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                source = f.read()
            is_test = "test" in rel_path.lower() or "test_" in file_path.name
            tree = ast.parse(source, filename=str(file_path))
            visitor = AgentSourceVisitor(rel_path, is_test)
            visitor.visit(tree)

            result["type"] = "python"
            result["payload"] = {
                "docstring": visitor.docstring,
                "module_level_globals": list(visitor.module_level_globals),
                "global_definitions": visitor.global_definitions,
                "try_catch_blocks": visitor.try_catch_blocks,
                "router_mounts": visitor.router_mounts,
                "prisma_tables": visitor.prisma_tables,
                "orm_tables_discovered": visitor.orm_tables_discovered,
                "direct_imports": visitor.direct_imports,
                "import_dependencies": list(visitor.import_dependencies),
                "static_imports": visitor.static_imports,
                "runtime_imports": visitor.runtime_imports,
                "code_smells": visitor.code_smells,
                "async_funcs": visitor.async_funcs,
                "async_calls": visitor.async_calls,
                "response_schemas": visitor.response_schemas,
                "called_funcs": dict(visitor.called_funcs),
                "external_calls": visitor.external_calls,
                "io_calls": visitor.io_calls,
                "name_usages": visitor.name_usages,
                "function_locals": list(visitor.function_locals),
                "dsn_signals": visitor.dsn_signals,
                "classes_meta": visitor.classes_meta,
                "standalone_functions": visitor.standalone_functions,
                "func_metrics": visitor.func_metrics,
                "total_args": visitor.total_args,
                "hinted_args": visitor.hinted_args,
                "annotated_functions": visitor.annotated_functions,
                "missing_docs_manifest": visitor.missing_docs_manifest,
                "total_entities_counted": visitor.total_entities_counted,
                "covered_entities_counted": visitor.covered_entities_counted,
            }
        elif file_path.suffix in {".ts", ".tsx"}:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
            interface_map = {"interfaces": {}, "functions": {}, "components": [], "imports": []}
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                if line_stripped.startswith("interface "):
                    match = re.match(r"interface\s+(\w+)", line_stripped)
                    if match:
                        interface_map["interfaces"][match.group(1)] = {"line": i + 1}
                if "=>" in line_stripped and ("const " in line_stripped or "let " in line_stripped):
                    comp_match = re.match(r"(?:export\s+)?(?:const|let)\s+(\w+)\s*=\s*.*=>", line_stripped)
                    if comp_match and _is_camel_case_global(comp_match.group(1)):
                        interface_map["components"].append({
                            "name": comp_match.group(1),
                            "line": i + 1,
                            "type": "arrow_component",
                        })
                elif "function " in line_stripped:
                    func_match = re.match(r"(?:export\s+(?:default\s+)?)?function\s+(\w+)", line_stripped)
                    if func_match:
                        if _is_camel_case_global(func_match.group(1)):
                            interface_map["components"].append({
                                "name": func_match.group(1),
                                "line": i + 1,
                                "type": "function_component",
                            })
                        else:
                            interface_map["functions"][func_match.group(1)] = {"line": i + 1}
            result["type"] = "typescript"
            result["payload"] = interface_map
    except Exception as e:
        result["error"] = str(e)
    return result


def _parse_pyproject_toml(content: str) -> Dict[str, Any]:
    """Parse pyproject.toml with tomllib; split runtime vs dev dependencies."""
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        return {"section": {}, "dependencies": [], "dev_dependencies": [], "metadata": {}}
    project = data.get("project", {})
    dev: List[str] = []
    for group in data.get("dependency-groups", {}).values():
        if isinstance(group, list):
            dev.extend(str(x) for x in group)
    for group in data.get("optional-dependencies", {}).values():
        dev.extend(str(x) for x in group)
    return {
        "section": {"project": project},
        "dependencies": list(project.get("dependencies", [])),
        "dev_dependencies": sorted(set(dev)),
        "metadata": {
            k: project.get(k)
            for k in ("name", "version", "description", "requires-python")
        },
    }


def _parse_requirements_txt(content: str) -> Dict[str, Any]:
    deps: List[str] = []
    dev_deps: List[str] = []
    is_dev = "dev" in content[:50].lower() or "test" in content[:50].lower()
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        if "#" in line:
            line = line[:line.index("#")].strip()
        m = re.match(r"([a-zA-Z0-9_\-\.]+)\s*(.*)", line)
        if m:
            deps.append(m.group(1))
            if is_dev:
                dev_deps.append(m.group(1))
    return {"dependencies": deps, "dev_dependencies": dev_deps, "version_specs": {}}


class MapGenerator:
    """Single-pass project map engine (adapted prototype, cleaned)."""

    def __init__(self, project_path: Path, output_dir: Path):
        self.project_path = project_path.resolve()
        self.output_dir = output_dir.resolve()

        self.python_payloads: Dict[str, Dict[str, Any]] = {}
        self.typescript_payloads: Dict[str, Dict[str, Any]] = {}
        self.global_definitions: Dict[str, Dict[str, Any]] = {}
        self.cross_file_usages: Dict[str, Set[str]] = defaultdict(set)

        self.config_files: Dict[str, Dict[str, Any]] = {}
        self.external_dependencies: Dict[str, Any] = {"dependencies": [], "dev_dependencies": []}
        self.test_files: Set[str] = set()
        self.exclude_paths = {
            "__pycache__", ".git", ".web", "venv", ".venv",
            "node_modules", "build", "dist", "data", "tests",
        }

        # Shared Global Accumulators
        self.sql_tables_harvested: List[Dict[str, Any]] = []
        self.missing_docs_registry: List[Dict[str, Any]] = []
        self.global_total_entities = 0
        self.global_covered_entities = 0

    def is_excluded_path(self, rel_path: Path) -> bool:
        return any(part in self.exclude_paths for part in rel_path.parts)

    def scan_project(self, verbose: bool = False) -> None:
        all_files = (
            list(self.project_path.rglob("*.py"))
            + list(self.project_path.rglob("*.tsx"))
            + list(self.project_path.rglob("*.ts"))
        )
        valid_tasks = []

        for f in all_files:
            try:
                rel_path = Path(str(f.resolve().relative_to(self.project_path)))
            except ValueError:
                continue
            if not self.is_excluded_path(rel_path):
                valid_tasks.append((f, self.project_path))
                if "test" in str(f).lower() or "test_" in f.name:
                    self.test_files.add(str(rel_path))

        # Config Engine Scan
        for pattern in ["pyproject.toml", "requirements.txt", "requirements-dev.txt"]:
            for cfg_f in self.project_path.rglob(pattern):
                try:
                    rel = str(cfg_f.relative_to(self.project_path))
                    if self.is_excluded_path(Path(rel)):
                        continue
                    txt = cfg_f.read_text(encoding="utf-8", errors="ignore")
                    self.config_files[rel] = (
                        _parse_pyproject_toml(txt)
                        if pattern == "pyproject.toml"
                        else _parse_requirements_txt(txt)
                    )
                except Exception:
                    pass

        # Extra Safe .sql Scan (v11 Compatibility Bridge)
        for sql_f in self.project_path.rglob("*.sql"):
            try:
                rel_sql = str(sql_f.relative_to(self.project_path))
                if self.is_excluded_path(Path(rel_sql)):
                    continue
                content = sql_f.read_text(encoding="utf-8", errors="ignore")
                for match in re.finditer(
                    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"']?(\w+)[\"']?",
                    content, re.IGNORECASE,
                ):
                    self.sql_tables_harvested.append({
                        "name": match.group(1),
                        "source": rel_sql,
                        "class": "Raw Migration Statement (.sql)",
                        "line": 1,
                        "fields": [],
                    })
            except Exception:
                pass

        if verbose:
            print(f"[INFO] map engine active on {cpu_count()} workers for {len(valid_tasks)} targets...")

        try:
            with Pool(processes=cpu_count()) as pool:
                worker_results = pool.map(_parallel_file_worker, valid_tasks)
        except (RuntimeError, OSError):
            worker_results = [_parallel_file_worker(task) for task in valid_tasks]

        # Aggregation
        for res in worker_results:
            if res["error"] or not res["payload"]:
                continue
            rel_path = res["rel_path"]

            if res["type"] == "python":
                pay = res["payload"]
                self.python_payloads[rel_path] = pay
                self.global_definitions.update(pay["global_definitions"])
                for name, _ in pay["name_usages"]:
                    self.cross_file_usages[name].add(rel_path)

                # Extract Single-Pass Aggregations safely
                self.missing_docs_registry.extend(pay["missing_docs_manifest"])
                self.global_total_entities += pay["total_entities_counted"]
                self.global_covered_entities += pay["covered_entities_counted"]

                for tname, tdata in pay["orm_tables_discovered"].items():
                    self.sql_tables_harvested.append(tdata)
            elif res["type"] == "typescript":
                self.typescript_payloads[rel_path] = res["payload"]
                for comp in res["payload"].get("components", []):
                    self.global_definitions[comp["name"]] = {
                        "path": rel_path,
                        "type": "component",
                        "all_occurrences": [{"path": rel_path, "line": comp["line"]}],
                    }

    def _detect_dead_code(self) -> Dict[str, Any]:
        """Cross-file reference logic (name-based heuristic)."""
        dead_pool = []
        for name, info in self.global_definitions.items():
            if (
                name in BUILTIN_TYPES
                or name in LOCAL_VARIABLES
                or name.startswith("_")
                or info["path"] in self.test_files
            ):
                continue
            defining_file = info["path"]
            external_readers = self.cross_file_usages.get(name, set()) - {defining_file}

            if len(external_readers) == 0:
                dead_pool.append({
                    "name": name,
                    "type": info.get("type", "unknown"),
                    "path": defining_file,
                    "severity": "HIGH" if info.get("type") in ("class", "standalone") else "LOW",
                })
        return {"dead_code": dead_pool[:200], "total_dead": len(dead_pool)}

    def _detect_ghost_entities(self) -> Dict[str, Any]:
        ghosts = []
        for rel_path, pay in self.python_payloads.items():
            if rel_path in self.test_files:
                continue
            local_vars = set(pay["function_locals"]) | set(pay["module_level_globals"])
            for name, line in pay["name_usages"]:
                if name in BUILTIN_TYPES or name in LOCAL_VARIABLES or name in local_vars or name in self.global_definitions:
                    continue
                if not (name.isupper() or _is_camel_case_global(name)):
                    continue
                ghosts.append({
                    "name": name,
                    "status": "referenced_but_missing_physically",
                    "file": rel_path,
                    "line": line,
                })
        return {"ghost_entities": ghosts[:100]}

    def generate_interface_map(self) -> Dict[str, Any]:
        manifest = {
            "map_type": "agent_interface_map",
            "version": "kview",
            "target_project": str(self.project_path),
            "files": {},
        }
        type_cov = self.generate_type_coverage_report()
        for rel_path, pay in self.python_payloads.items():
            manifest["files"][rel_path] = {
                "doc": pay["docstring"],
                "type_hint_metrics": type_cov["detailed_metrics"].get(rel_path, {}),
                "error_handling_try_blocks": pay["try_catch_blocks"],
                "module_scope_constants": list(pay["module_level_globals"]),
                "classes": pay["classes_meta"],
                "standalone_functions": pay["standalone_functions"],
            }
        for rel_path, pay in self.typescript_payloads.items():
            manifest["files"][rel_path] = {
                "type": "typescript_react",
                "components": pay.get("components", []),
            }
        return manifest

    def generate_call_tree_map(self) -> Dict[str, Any]:
        graph = {}
        for r, p in self.python_payloads.items():
            graph[r] = {
                func: {
                    "triggers_internal_calls": {
                        c: self.global_definitions[c]["all_occurrences"]
                        for c in clist if c in self.global_definitions
                    }
                }
                for func, clist in p["called_funcs"].items()
            }
            if p["external_calls"]:
                graph[r]["external_calls"] = p["external_calls"]
        return {"map_type": "agent_call_tree_map", "version": "kview", "calls_graph": graph}

    def generate_api_endpoints_map(self) -> Dict[str, Any]:
        endpoints = []
        for r, p in self.python_payloads.items():
            for schema in p["response_schemas"]:
                endpoints.append({
                    "file": r,
                    "endpoint_function": schema["function"],
                    "return_type": schema["return_type"],
                    "decorators": schema["decorators"],
                })
        return {"version": "kview", "endpoints": endpoints}

    def generate_database_schema_map(self) -> Dict[str, Any]:
        """Database structural schema: tables, relational fields, types, sql scripts."""
        return {
            "version": "kview",
            "generated_at": datetime.now().isoformat(),
            "detected_database_type": "Relational ORM Matrix (SQLAlchemy/Prisma Fused)",
            "tables_count": len(self.sql_tables_harvested),
            "tables": self.sql_tables_harvested,
        }

    def generate_dependency_graph(self) -> Dict[str, Any]:
        """Dependency layer: direct edges + per-module transitive closure."""
        nodes, edges = [], []
        trans_deps = {}

        for r, p in sorted(self.python_payloads.items()):
            nodes.append({"id": r, "type": "python", "exports": p["module_level_globals"]})
            for dep in p["import_dependencies"]:
                edges.append({"from": r, "to": dep, "type": "direct"})
            # transitive closure PER MODULE (was computed once with the loop's
            # last r/p after the loop — wrong for every other module)
            visited = set()
            queue = list(p["import_dependencies"])
            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)
                if curr in self.python_payloads:
                    queue.extend(self.python_payloads[curr]["import_dependencies"])
            trans_deps[r] = sorted(visited)

        for r, p in sorted(self.typescript_payloads.items()):
            nodes.append({
                "id": r,
                "type": "typescript",
                "exports": [c["name"] for c in p.get("components", [])],
            })
        return {"version": "kview", "nodes": nodes, "edges": edges, "transitive_dependencies": trans_deps}

    def generate_error_handling_map(self) -> Dict[str, Any]:
        handlers = {}
        for r, p in self.python_payloads.items():
            if p["try_catch_blocks"]:
                handlers[r] = {
                    "blocks": p["try_catch_blocks"],
                    "handlers_detected": len(p["try_catch_blocks"]),
                }
        return {"version": "kview", "error_handlers": handlers, "exception_hierarchy": list(EXCEPTION_TYPES)}

    def generate_type_coverage_report(self) -> Dict[str, Any]:
        """Statistical parameter type metrics."""
        total_params, typed_params, missing_return_hints = 0, 0, 0
        detailed = {}
        for r, p in self.python_payloads.items():
            total_params += p["total_args"]
            typed_params += p["hinted_args"]
            missing_return = sum(1 for f in p["annotated_functions"] if not f["has_return_hint"])
            missing_return_hints += missing_return

            pct = (p["hinted_args"] / p["total_args"] * 100) if p["total_args"] > 0 else 100.0
            detailed[r] = {
                "total_monitored_parameters": p["total_args"],
                "typed_parameters_count": p["hinted_args"],
                "coverage_percentage": f"{pct:.1f}%",
                "annotated_functions": p["annotated_functions"],
            }

        global_pct = (typed_params / total_params * 100) if total_params > 0 else 100.0
        return {
            "version": "kview",
            "coverage": {
                "total_parameters": total_params,
                "typed_parameters": typed_params,
                "coverage_percentage": f"{global_pct:.1f}%",
                "functions_missing_return_hints": missing_return_hints,
            },
            "detailed_metrics": detailed,
        }

    def generate_doc_coverage_report(self) -> Dict[str, Any]:
        """Absolute docstring verification map with itemized missing locations."""
        coverage_pct = (
            self.global_covered_entities / self.global_total_entities * 100
            if self.global_total_entities > 0
            else 100.0
        )
        return {
            "version": "kview",
            "coverage": {
                "total_monitored_entities": self.global_total_entities,
                "covered_entities": self.global_covered_entities,
                "doc_coverage_percentage": f"{coverage_pct:.1f}%",
            },
            "missing_docs": self.missing_docs_registry[:200],
        }

    def generate_code_smells_report(self) -> Dict[str, Any]:
        return {
            "version": "kview",
            "smells_by_file": {r: p["code_smells"] for r, p in self.python_payloads.items() if p["code_smells"]},
        }

    def generate_async_chains_report(self) -> Dict[str, Any]:
        return {
            "version": "kview",
            "chains_by_file": {r: p["async_calls"] for r, p in self.python_payloads.items() if p["async_calls"]},
        }

    def generate_import_analysis(self) -> Dict[str, Any]:
        """Runtime vs static import analysis split."""
        static_map, runtime_map = {}, {}
        for r, p in self.python_payloads.items():
            static_map[r] = sorted(set(p["static_imports"]))
            runtime_map[r] = sorted(set(p["runtime_imports"]))
        return {"version": "kview", "static_imports": static_map, "runtime_imports": runtime_map}

    def _compile_master_manifest(self) -> Dict[str, Any]:
        """Compile all telemetry maps into one synchronized layout."""
        return {
            "interface_map": self.generate_interface_map(),
            "call_tree_map": self.generate_call_tree_map(),
            "api_endpoints": self.generate_api_endpoints_map(),
            "ghost_entities": self._detect_ghost_entities(),
            "database_schema": self.generate_database_schema_map(),
            "dependency_graph": self.generate_dependency_graph(),
            "error_handling": self.generate_error_handling_map(),
            "type_coverage": self.generate_type_coverage_report(),
            "doc_coverage": self.generate_doc_coverage_report(),
            "code_smells": self.generate_code_smells_report(),
            "async_chains": self.generate_async_chains_report(),
            "import_analysis": self.generate_import_analysis(),
            "dead_code": self._detect_dead_code(),
        }

    def save_all(self) -> List[str]:
        """Atomic transactional JSON output."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        master_data = self._compile_master_manifest()

        outputs = {
            "agent_interface_map": master_data["interface_map"],
            "agent_call_tree_map": master_data["call_tree_map"],
            "agent_api_endpoints": master_data["api_endpoints"],
            "agent_ghost_entities": master_data["ghost_entities"],
            "agent_database_schema": master_data["database_schema"],
            "agent_dependency_graph": master_data["dependency_graph"],
            "agent_error_handling": master_data["error_handling"],
            "agent_type_coverage": master_data["type_coverage"],
            "agent_doc_coverage": master_data["doc_coverage"],
            "agent_code_smells": master_data["code_smells"],
            "agent_async_chains": master_data["async_chains"],
            "agent_import_analysis": master_data["import_analysis"],
            "agent_dead_code": master_data["dead_code"],
        }

        written: List[str] = []
        for filename, data in outputs.items():
            # atomic transactional write (.json only; msgpack/.mpk removed)
            json_path = self.output_dir / f"{filename}.json"
            with tempfile.NamedTemporaryFile('w', dir=str(self.output_dir), delete=False, encoding='utf-8') as tf:
                json.dump(data, tf, indent=2, ensure_ascii=False)
                temp_json = tf.name
            os.replace(temp_json, json_path)
            written.append(str(json_path))
        return written
