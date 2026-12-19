"""kview.cli — parser kurulumu, registry, main.

Author: Selim Keskin
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import freeze_support
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .commands.analyze import cmd_api, cmd_db_schema, cmd_dead_code, cmd_todo, cmd_types
from .mapgen import MapGenerator
from .commands.graph import (
    cmd_call_tree,
    cmd_callees,
    cmd_callers,
    cmd_cycle,
    cmd_deps,
    cmd_imported_by,
)
from .commands.inspect import cmd_class, cmd_context, cmd_func, cmd_grep, cmd_search
from .commands.navigate import (
    cmd_file,
    cmd_files,
    cmd_head,
    cmd_lines,
    cmd_summary,
    cmd_tail,
    cmd_toc,
)
from .commands.project import cmd_about, cmd_config, cmd_schema
from .models import FileMap
from .output import _out
from .queries import _detect_entrypoints
from .scan import _load_all

_PROG = "kview"


def _add_common(p: argparse.ArgumentParser) -> None:
    """Common options (available on every subcommand: `<cmd> ... --limit N`)."""
    p.add_argument("--limit", type=int, default=50, help="result cap (0 = unlimited)")
    p.add_argument(
        "--top", type=int, default=10, help="list cap (summary en_buyuk_dosya)"
    )
    p.add_argument("--min-lines", type=int, default=0, help="skip small files")
    p.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="ONFK",
        help="extra exclusion prefix (repeatable; e.g. --exclude data/backup). "
        "Default exclusions: build/dist/.venv/venv/__pycache__/.git/*.egg-info",
    )
    p.add_argument("--human", action="store_true", help="human-readable output (instead of JSON)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=_PROG, description="Python codebase question engine (headless, JSON)"
    )
    ap.add_argument("--project", default=".", help="project root (default: current dir)")
    ap.add_argument(
        "--version",
        action="version",
        version=f"kview {__version__}",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    def mk(
        name: str,
        help: str,
        *pos: tuple[str, str],
        opts: Optional[List[tuple[str, Dict[str, Any]]]] = None,
    ):
        p = sub.add_parser(name, help=help)
        _add_common(p)
        for arg, h in pos:
            p.add_argument(arg, help=h)
        for k, v in opts or []:
            p.add_argument(k, **v)
        return p

    mk("summary", "project overview")
    mk("files", "all .py files")
    mk("toc", "file skeleton", ("path", "file path"))
    mk("file", "full map of one file", ("path", "file path"))
    mk("class", "class detail", ("name", "class name"))
    mk("func", "function detail", ("name", "function name"))
    mk("context", "360° symbol", ("name", "symbol name"))
    mk(
        "search",
        "name/docstring/comment search (string literals out of scope; use grep for those)",
        ("text", "search text"),
    )
    mk(
        "grep",
        "content regex",
        ("pattern", "regex"),
        opts=[
            ("--file", {"default": None}),
            ("--sadece-symbol", {"action": "store_true"}),
        ],
    )
    mk("deps", "module imports", ("module", "module/file"))
    mk("imported-by", "who imports this module", ("module", "module name"))
    mk("callers", "who calls this function", ("name", "function name"))
    mk("callees", "what does it call", ("name", "function name"))
    mk(
        "call-tree",
        "call tree",
        ("name", "function name"),
        opts=[("--derinlik", {"type": int, "default": 3})],
    )
    mk("cycle", "circular imports")
    mk("api", "API endpoints")
    mk("db-schema", "database schema")
    mk("entrypoints", "entrypoints")
    mk("types", "data models")
    mk("todo", "TODO/FIXME")
    mk("dead-code", "unused code")
    mk(
        "about",
        "project identity + README + structure (what is this project?)",
        opts=[("--lines", {"type": int, "default": 40})],
    )
    mk("config", "constants + environment variables")
    mk(
        "head",
        "file head (docstring + first N lines)",
        ("path", "file path"),
        opts=[("--lines", {"type": int, "default": 30})],
    )
    mk(
        "tail",
        "file tail (last N lines + __main__ block)",
        ("path", "file path"),
        opts=[("--lines", {"type": int, "default": 25})],
    )
    mk(
        "lines",
        "free line range (sed -n equivalent; read any body region)",
        ("path", "file path"),
        opts=[
            ("--baslangic", {"type": int, "default": 1}),
            ("--n", {"type": int, "default": 40}),
        ],
    )
    mk(
        "map",
        "project map bundle (interfaces, call trees, schemas, smells, dead code)",
        opts=[
            (
                "--out",
                {
                    "default": None,
                    "help": "output dir (default: <project>/projectmaps)",
                },
            )
        ],
    )
    mk(
        "schema",
        "output schema of commands (discoverability)",
        opts=[
            (
                "--komut",
                {
                    "default": None,
                    "help": "command name (omit to list keys of all commands)",
                },
            )
        ],
    )
    return ap


def _detect_entrypoints_cmd(a, files: Dict[str, FileMap]) -> int:
    return _out({"entrypoint": _detect_entrypoints(files)}, a)


def _map_cmd(a) -> int:
    """Project map bundle: one scan, many JSON maps (see kview.mapgen)."""
    root = Path(a.project).resolve()
    out = Path(a.out).resolve() if a.out else root / "projectmaps"
    gen = MapGenerator(root, out)
    gen.scan_project(verbose=False)
    written = gen.save_all()
    return _out({"scanned": len(gen.python_payloads), "files_written": written}, a)


_COMMANDS = {
    "summary": cmd_summary,
    "files": cmd_files,
    "toc": cmd_toc,
    "file": cmd_file,
    "class": cmd_class,
    "func": cmd_func,
    "context": cmd_context,
    "search": cmd_search,
    "grep": cmd_grep,
    "deps": cmd_deps,
    "imported-by": cmd_imported_by,
    "callers": cmd_callers,
    "callees": cmd_callees,
    "call-tree": cmd_call_tree,
    "cycle": cmd_cycle,
    "api": cmd_api,
    "db-schema": cmd_db_schema,
    "entrypoints": _detect_entrypoints_cmd,
    "types": cmd_types,
    "todo": cmd_todo,
    "dead-code": cmd_dead_code,
    "about": cmd_about,
    "config": cmd_config,
    "head": cmd_head,
    "tail": cmd_tail,
    "lines": cmd_lines,
    "schema": cmd_schema,
    "map": lambda a, files: _map_cmd(a),
}


def main(argv: Optional[List[str]] = None) -> int:
    freeze_support()
    ap = build_parser()
    a = ap.parse_args(argv)
    # clamp negative limit/top so they never silently reverse a slice ([::-1])
    a.limit = max(0, a.limit)
    a.top = max(1, a.top)
    a.min_lines = max(0, a.min_lines)
    if getattr(a, "lines", None) is not None:
        a.lines = max(1, a.lines)
    if getattr(a, "derinlik", None) is not None:
        a.derinlik = max(1, a.derinlik)
    root = Path(a.project).resolve()
    if not root.exists():
        print(
            json.dumps({"hata": f"invalid project path: {root}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    # map does its own scan (its own worker pool); skip the shared hot scan
    if a.cmd == "map":
        return _map_cmd(a)
    # hot scan (NO index): every query re-parses; artifact exclusions live in scan
    files = _load_all(root, tuple(a.exclude))
    if not files:
        print(
            json.dumps({"hata": f"no .py files found: {root}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    handler = _COMMANDS[a.cmd]
    return handler(a, files)
