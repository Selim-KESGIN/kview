"""kview.commands.inspect — class, func, context, search, grep.

Author: Selim Keskin
"""

from __future__ import annotations

import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List

from ..models import FileMap
from ..output import _cap, _err, _norm_rel, _out
from ..queries import _all_callers, _find_class, _find_symbol, _symbol_at


def cmd_class(a, files: Dict[str, FileMap]) -> int:
    found = _find_class(files, a.name)
    if not found:
        return _err(f"sınıf bulunamadi: {a.name}", a)
    data = [asdict(c) for c in _cap(found, a.limit)]
    for c in data:
        c["docstring"] = (c["docstring"] or "")[:500]
    return _out({"ad": a.name, "bulunan": len(found), "classlar": data}, a)


def cmd_func(a, files: Dict[str, FileMap]) -> int:
    found = _find_symbol(files, a.name)
    if not found:
        return _err(f"fonksiyon bulunamadi: {a.name}", a)
    data = [asdict(s) for s in _cap(found, a.limit)]
    for s in data:
        s["docstring"] = (s["docstring"] or "")[:500]
    return _out({"ad": a.name, "bulunan": len(found), "fonksiyonlar": data}, a)


def cmd_context(a, files: Dict[str, FileMap]) -> int:
    """360°: symbol detay + kimler çağırıyor + neyi çağırıyor + ilişkili."""
    name = a.name
    found = _find_symbol(files, name)
    classes = _find_class(files, name)
    if not found and not classes:
        return _err(f"symbol bulunamadi: {name}", a)
    result: Dict[str, Any] = {"symbol": name}
    if classes:
        c = classes[0]
        result["tür"] = "class"
        result["class"] = asdict(c)
        result["class"]["docstring"] = (c.docstring or "")[:500]
    if found:
        s = found[0]
        result["tür"] = result.get("tür", "fonksiyon")
        result["fonksiyon"] = asdict(s)
        result["fonksiyon"]["docstring"] = (s.docstring or "")[:500]
        # callees (ne çağırıyor)
        result["neyi_cagiriyor"] = _cap(s.calls, a.limit)
        # callers (kim çağırıyor): modul fonk + metot (tam call graph)
        self_label = f"{s.class_name}.{s.name}" if s.class_name else s.name
        callers = [
            c
            for c in _all_callers(files, s.name)
            if not (c["dosya"] == s.file and c["fonk"] == self_label)
        ]
        result["kime_cagrilan"] = _cap(callers, a.limit)
    # ilişkili: aynı dosyadaki diğer symbol'lar
    if found:
        s = found[0]
        fm = files.get(s.file)
        if fm:
            result["ayni_dosyadaki"] = {
                "fonk": _cap([f.name for f in fm.functions], a.limit),
                "sinif": _cap([c.name for c in fm.classes], a.limit),
            }
    return _out(result, a)


def cmd_search(a, files: Dict[str, FileMap]) -> int:
    q = a.text.lower()
    hits: List[Dict[str, Any]] = []
    for path, fm in files.items():
        if q in fm.docstring.lower():
            hits.append(
                {
                    "dosya": path,
                    "nerede": "dosya-docstring",
                    "satir": 1,
                    "yapı": fm.docstring[:80],
                }
            )
        for c in fm.classes:
            if q in c.name.lower() or q in (c.docstring or "").lower():
                hits.append(
                    {
                        "dosya": path,
                        "nerede": f"class {c.name}",
                        "satir": c.line,
                        "yapı": (c.docstring or "")[:80],
                    }
                )
        for c in fm.nested_classes:
            if q in c.name.lower() or q in (c.docstring or "").lower():
                hits.append(
                    {
                        "dosya": path,
                        "nerede": f"nested-class {c.name}",
                        "satir": c.line,
                        "yapı": (c.docstring or "")[:80],
                    }
                )
        for f in fm.functions:
            if q in f.name.lower() or q in (f.docstring or "").lower():
                hits.append(
                    {
                        "dosya": path,
                        "nerede": f"{f.kind} {f.name}",
                        "satir": f.line,
                        "yapı": (f.docstring or "")[:80],
                    }
                )
        # metot isimleri/docstring'leri (metot-seviyeli call graph genislemesi)
        for m in fm.method_symbols:
            if q in m.name.lower() or q in (m.docstring or "").lower():
                hits.append(
                    {
                        "dosya": path,
                        "nerede": f"method {m.class_name}.{m.name}",
                        "satir": m.line,
                        "yapı": (m.docstring or "")[:80],
                    }
                )
        # yorum satirlari (isim/docstring disinda kalan kavram bolgesi)
        try:
            src = (Path(a.project) / path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            src = ""
        if src:
            for i, line in enumerate(src.splitlines(), 1):
                s = line.strip()
                if s.startswith("#") and q in s.lower():
                    hits.append(
                        {"dosya": path, "nerede": "yorum", "satir": i, "yapı": s[:80]}
                    )
                    if a.limit > 0 and len(hits) >= a.limit * 4:
                        break
    return _out(
        {"sorgu": a.text, "bulunan": len(hits), "sonuclar": _cap(hits, a.limit)}, a
    )


def cmd_grep(a, files: Dict[str, FileMap]) -> int:
    try:
        rx = re.compile(a.pattern)
    except re.error as e:
        return _err(f"regex hatasi: {e}", a)
    only = _norm_rel(Path(a.project), a.file) if getattr(a, "file", None) else None
    if only and only not in files:
        return _err(f"dosya bulunamadi: {only}", a)
    hits = []
    for path, fm in files.items():
        if only and path != only:
            continue
        try:
            src = (Path(a.project) / path).read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for i, line in enumerate(src.splitlines(), 1):
            if rx.search(line):
                stripped = line.strip()
                # --sadece-symbol: yalnizca symbol TANIM satirlari (def/class)
                if getattr(a, "sadece_symbol", False) and not (
                    stripped.startswith(("def ", "async def ", "class "))
                ):
                    continue
                # hangi symbol içinde?
                sym = _symbol_at(files, path, i)
                hits.append(
                    {
                        "dosya": path,
                        "satir": i,
                        "symbol": sym,
                        "satir_metni": line.strip()[:120],
                    }
                )
                if a.limit > 0 and len(hits) >= a.limit:
                    break
        if a.limit > 0 and len(hits) >= a.limit:
            break
    return _out(
        {
            "regex": a.pattern,
            "dosya": only,
            "bulunan": len(hits),
            "limit_doldu": a.limit > 0 and len(hits) >= a.limit,
            "sonuclar": hits,
        },
        a,
    )
