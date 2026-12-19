"""kview.commands.analyze — api, db-schema, types, todo, dead-code.

Author: Selim Keskin
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from ..models import FileMap
from ..output import _cap, _out
from ..queries import _all_symbols, _call_matches


def cmd_api(a, files: Dict[str, FileMap]) -> int:
    """API endpoints: a framework decorator prefix (app./router./api./blueprint./bp.)
    is required so unittest.mock's @patch('/x') cannot produce false endpoints.
    Multi-line decorators supported: @app.get( with the path on the next line
    (whole-source scan).
    """
    routes: List[Dict[str, Any]] = []
    # group 1 = decorator, group 2 = path; whitespace/comments/newlines allowed between ( and path
    rx = re.compile(
        r"(@(?:(?:app|router|api|blueprint|bp|view)\.)"
        r"(?:route|get|post|put|delete|patch))\s*\((?:\s|#[^\n]*)*[\"']([^\"']+)[\"']",
    )
    for path, fm in files.items():
        try:
            src = (Path(a.project) / path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for m in rx.finditer(src):
            satir = src.count("\n", 0, m.start()) + 1
            routes.append(
                {
                    "dosya": path,
                    "satir": satir,
                    "yol": m.group(2),
                    "dekorator": m.group(1).strip(),
                }
            )
    return _out({"endpoint": len(routes), "sonuclar": _cap(routes, a.limit)}, a)


def cmd_db_schema(a, files: Dict[str, FileMap]) -> int:
    """Database schema: __tablename__ (SQLAlchemy) + object names in SQL statements."""
    tables: List[Dict[str, Any]] = []
    seen: set = set()
    rx_table = re.compile(r"__tablename__\s*=\s*['\"]([^'\"]+)['\"]")
    # full identifier after CREATE TABLE/INSERT INTO/FROM/UPDATE (not a single char)
    rx_sql = re.compile(
        r"\b(CREATE\s+TABLE|INSERT\s+INTO|FROM|UPDATE)\s+['`]?([A-Za-z_]\w*)", re.I
    )
    sql_keywords = {
        "SELECT",
        "WHERE",
        "SET",
        "VALUES",
        "AND",
        "OR",
        "ON",
        "AS",
        "NOT",
        "NULL",
        "EXISTS",
        "IN",
        "IS",
        "BY",
        "JOIN",
        "GROUP",
        "ORDER",
        "IF",
        "TEMP",
        "TEMPORARY",
        "UNIQUE",
        "PRIMARY",
        "TABLE",
    }
    for path, fm in files.items():
        try:
            src = (Path(a.project) / path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for i, line in enumerate(src.splitlines(), 1):
            # in Python "from X import Y" lines, FROM is not SQL
            if line.strip().startswith("from ") and "import" in line:
                continue
            key: tuple
            m = rx_table.search(line)
            if m:
                key = ("sqlalchemy", m.group(1))
                if key not in seen:
                    seen.add(key)
                    tables.append(
                        {
                            "dosya": path,
                            "satir": i,
                            "tip": "sqlalchemy",
                            "tablo": m.group(1),
                        }
                    )
            m = rx_sql.search(line)
            if m:
                # FROM/UPDATE can collide with Python (raise X from e, lowercase variables);
                # accept lowercase occurrences only inside string literals (SQL)
                kw = m.group(1)
                if kw != kw.upper() and ("'" not in line and '"' not in line):
                    m = None
                obj = m.group(2) if m else ""
                if not m or obj.upper() in sql_keywords:
                    continue
                ifade = re.sub(r"\s+", " ", m.group(1).upper())
                key = ("sql", ifade, obj.lower())
                if key not in seen:
                    seen.add(key)
                    tables.append(
                        {
                            "dosya": path,
                            "satir": i,
                            "tip": "sql",
                            "ifade": ifade,
                            "nesne": obj,
                        }
                    )
    n_sa = sum(1 for t in tables if t["tip"] == "sqlalchemy")
    return _out(
        {
            "sqlalchemy_tablo": n_sa,
            "sql_nesne": len(tables) - n_sa,
            "toplam": len(tables),
            "sonuclar": _cap(tables, a.limit),
        },
        a,
    )


def cmd_types(a, files: Dict[str, FileMap]) -> int:
    out = []
    for path, fm in files.items():
        for c in list(fm.classes) + list(fm.nested_classes):
            if any(
                b in ("BaseModel", "dataclass", "NamedTuple", "pydantic")
                or b.startswith(("Base", "Model"))
                for b in c.bases
            ) or any(d in ("dataclass",) for d in c.decorators):
                out.append(
                    {
                        "dosya": path,
                        "sinif": c.name,
                        "kalitima": c.bases,
                        "dek": c.decorators,
                        "attr": c.attributes,
                    }
                )
    return _out({"veri_modeli": len(out), "sonuclar": _cap(out, a.limit)}, a)


def cmd_todo(a, files: Dict[str, FileMap]) -> int:
    rx = re.compile(r"#\s*(TODO|FIXME|XXX|HACK|BUG)\b\s*[:\-]?\s*(.*)", re.I)
    hits = []
    for path, fm in files.items():
        try:
            src = (Path(a.project) / path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for i, line in enumerate(src.splitlines(), 1):
            m = rx.search(line)
            if m:
                hits.append(
                    {
                        "dosya": path,
                        "satir": i,
                        "etiket": m.group(1).upper(),
                        "metin": m.group(2).strip()[:120],
                    }
                )
    return _out({"toplam": len(hits), "sonuclar": _cap(hits, a.limit)}, a)


def cmd_dead_code(a, files: Dict[str, FileMap]) -> int:
    """Potentially unused code: public functions/methods never called anywhere.

    Filtered false-positive sources: names in __all__, CLI decorators
    (argparse/click/typer), test_* (pytest dynamic dispatch), main.
    Matching uses full names (bare + dotted tail).
    """
    all_symbols = _all_symbols(files)
    all_calls: List[str] = []
    for s in all_symbols:
        all_calls.extend(s.calls)
    all_names = {n for fm in files.values() for n in fm.all_names}
    unused: List[Dict[str, Any]] = []
    for s in all_symbols:
        if s.name.startswith("_") or s.name == "main" or s.name.startswith("test_"):
            continue
        if s.name in all_names:
            continue
        if any("argparse" in d or "click" in d or "typer" in d for d in s.decorators):
            continue
        if _call_matches(all_calls, s.name):
            continue
        unused.append(
            {
                "dosya": s.file,
                "fonk": f"{s.class_name}.{s.name}" if s.class_name else s.name,
                "satir": s.line,
            }
        )
    return _out({"kullanimaz_fonk": len(unused), "sonuclar": _cap(unused, a.limit)}, a)
