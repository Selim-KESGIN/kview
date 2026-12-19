"""kview.commands.navigate — summary, files, toc, file, head, tail, lines.

Author: Selim Keskin
"""

from __future__ import annotations

import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models import FileMap
from ..output import _cap, _err, _norm_rel, _out
from ..queries import _detect_entrypoints, _doc_of
from ..scan import _discover


def cmd_summary(a, files: Dict[str, FileMap]) -> int:
    total_lines = sum(fm.lines for fm in files.values())
    n_cls = sum(len(fm.classes) for fm in files.values())
    n_nested_cls = sum(len(fm.nested_classes) for fm in files.values())
    n_func = sum(len(fm.functions) for fm in files.values())
    n_nested_func = sum(len(fm.nested_symbols) for fm in files.values())
    n_methods = sum(len(c.methods) for fm in files.values() for c in fm.classes)
    internal = sorted({m for fm in files.values() for m in fm.imports_internal})
    external = sorted({m for fm in files.values() for m in fm.imports_external})
    # dis paketleri ucuncu taraf / stdlib olarak ayir (sys.stdlib_module_names)
    stdlib = [m for m in external if m.split(".")[0] in sys.stdlib_module_names]
    third_party = [
        m for m in external if m.split(".")[0] not in sys.stdlib_module_names
    ]
    biggest = sorted(files.values(), key=lambda f: f.lines, reverse=True)[: a.top]
    entrypoints = _detect_entrypoints(files)
    # artifact/backup hariç sayilari (saydamlik: hangi dosyalar tarandi disinda kaliyor)
    _, excluded = _discover(Path(a.project), tuple(a.exclude))
    # R5-3: dikkat — "göze sok" öğeleri. En sik gozden kacan proje araclari
    # burada: __main__ blogu olan ama hicbir yerden import edilmeyen serbest script'ler.
    imported_bases = {
        m.lstrip(".").split(".")[0]
        for fm in files.values()
        for m in fm.imports_internal
    }
    dikkat: List[Dict[str, Any]] = []
    for e in entrypoints:
        if e.get("tur") != "__main__":
            continue
        dosya = e["dosya"]
        parcalar = dosya.split("/")
        if parcalar[0] in ("tests", "test") or any(
            p.startswith("test_") for p in parcalar
        ):
            continue  # test dosyalari rutin, dikkat degil
        mod_ad = dosya[:-3].replace("/", ".") if dosya.endswith(".py") else dosya
        if mod_ad.split(".")[0] in imported_bases:
            continue
        dikkat.append(
            {
                "neden": "serbest script: __main__ var ama hicbir yerden import edilmemis",
                "dosya": dosya,
                "satir": e.get("satir"),
                "doc": _doc_of(files, dosya),
            }
        )
    data = {
        "proje": str(a.project),
        # R5-3: cikti en basinda — gozden kacmasin
        "dikkat": dikkat,
        "dosya_sayisi": len(files),
        "hariç_tutanlar": excluded,
        "toplam_satir": total_lines,
        "sinif": n_cls,
        "nested_sinif": n_nested_cls,
        "fonksiyon": n_func,
        "nested_fonk": n_nested_func,
        "metot": n_methods,
        "ic_bagimlilik": len(internal),
        "dis_bagimlilik": len(external),
        "dis_paketler": third_party[:50],
        "stdlib_paketler": stdlib[:50],
        "en_buyuk_dosya": [
            {
                "dosya": f.path,
                "satir": f.lines,
                "sinif": len(f.classes),
                "fonk": len(f.functions),
            }
            for f in biggest
        ],
        # R5-1: entrypoint'lere amac (docstring basi) ekle — takibi acik hale getir
        "entrypoint": [{**e, "doc": _doc_of(files, e["dosya"])} for e in entrypoints],
        "hatali_dosya": {p: fm.errors for p, fm in files.items() if fm.errors},
    }
    return _out(data, a)


def cmd_files(a, files: Dict[str, FileMap]) -> int:
    rows: List[Dict[str, Any]] = []
    for path in sorted(files):
        fm = files[path]
        if fm.lines < (a.min_lines or 0):
            continue
        rows.append(
            {
                "dosya": path,
                "satir": fm.lines,
                "sinif": len(fm.classes),
                "fonk": len(fm.functions),
                "metot": sum(len(c.methods) for c in fm.classes),
                "doc": (fm.docstring or "")[:80],
                "hata": fm.errors,
            }
        )
    rows.sort(key=lambda r: int(r["satir"]), reverse=True)
    return _out({"sayi": len(rows), "files": _cap(rows, a.limit)}, a)


def cmd_toc(a, files: Dict[str, FileMap]) -> int:
    rel = _norm_rel(a.project, a.path)
    fm = files.get(rel)
    if not fm:
        return _err(f"dosya bulunamadi: {rel}", a)
    items: List[Dict[str, Any]] = []
    for c in fm.classes:
        items.append(
            {
                "tip": "class",
                "ad": c.name,
                "baslangic": c.line,
                "bitis": c.end_line,
                "metot": c.methods,
                "doc": (c.docstring or "")[:80],
            }
        )
    for f in fm.functions:
        items.append(
            {
                "tip": f.kind,
                "ad": f.name,
                "baslangic": f.line,
                "bitis": f.end_line,
                "imza": f.signature,
                "doc": (f.docstring or "")[:80],
            }
        )
    for c in fm.nested_classes:
        items.append(
            {
                "tip": "nested-class",
                "ad": c.name,
                "baslangic": c.line,
                "bitis": c.end_line,
                "metot": c.methods,
                "doc": (c.docstring or "")[:80],
            }
        )
    for n in fm.nested_symbols:
        items.append(
            {
                "tip": "nested-func",
                "ad": n.name,
                "baslangic": n.line,
                "bitis": n.end_line,
                "imza": n.signature,
                "doc": (n.docstring or "")[:80],
            }
        )
    items.sort(key=lambda x: int(x["baslangic"]))
    return _out({"dosya": rel, "satir": fm.lines, "iskelet": items}, a)


def cmd_file(a, files: Dict[str, FileMap]) -> int:
    """Tek dosya haritasi (Turkce ust-anahtar; sozdesme: _SCHEMA['file'])."""

    def _kisalt(doc: Optional[str]) -> str:
        return (doc or "")[:300]

    rel = _norm_rel(a.project, a.path)
    fm = files.get(rel)
    if not fm:
        return _err(f"dosya bulunamadi: {rel}", a)
    data: Dict[str, Any] = {
        "dosya": fm.path,
        "satir": fm.lines,
        "docstring": fm.docstring,
        "imports_ic": fm.imports_internal,
        "imports_dis": fm.imports_external,
        "import_detay": fm.imports,
        "sabitler": fm.constants,
        "env": fm.env_vars,
        "siniflar": [
            {**asdict(c), "docstring": _kisalt(c.docstring)} for c in fm.classes
        ],
        "ic_siniflar": [
            {**asdict(c), "docstring": _kisalt(c.docstring)} for c in fm.nested_classes
        ],
        "fonksiyonlar": [
            {**asdict(f), "docstring": _kisalt(f.docstring)} for f in fm.functions
        ],
        "ic_fonk": [
            {**asdict(s), "docstring": _kisalt(s.docstring)} for s in fm.nested_symbols
        ],
        "metotlar": [
            {**asdict(m), "docstring": _kisalt(m.docstring)} for m in fm.method_symbols
        ],
        "tum_adlar": fm.all_names,
        "global_atamalar": fm.globals,
        "hatalar": fm.errors,
        "main_blok": fm.main_block,
    }
    return _out(data, a)


def cmd_head(a, files: Dict[str, FileMap]) -> int:
    """Dosyanin basi (yapilandirilmis): modul docstring + ilk N kod satiri."""
    rel = _norm_rel(Path(a.project), a.path)
    fm = files.get(rel)
    if not fm:
        return _err(f"dosya bulunamadi: {rel}", a)
    root = Path(a.project)
    try:
        src = (root / rel).read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        return _err(f"dosya okunamadi: {e}", a)
    lines = src.splitlines()
    # modul docstring'in bitis satiri: acilis uc tirmizini bul, sonra kapanisi
    doc_end = 0
    if fm.docstring:
        for i, ln in enumerate(lines[:120], 1):
            if '"""' in ln or "'''" in ln:
                if ln.count('"""') >= 2 or ln.count("'''") >= 2:
                    doc_end = i  # tek satirda acilis + kapanis
                else:
                    for j in range(i + 1, min(len(lines), 120) + 1):
                        if '"""' in lines[j - 1] or "'''" in lines[j - 1]:
                            doc_end = j
                            break
                break
    out_lines: List[str] = []
    for i, ln in enumerate(lines, 1):
        if i <= doc_end or not ln.strip():
            continue  # docstring bolgesi + bos satirlar
        out_lines.append(f"{i}: {ln}")
        if len(out_lines) >= a.lines:
            break
    return _out(
        {
            "dosya": rel,
            "modul_docstring": (fm.docstring or "")[:500],
            "ilk_satirlar": out_lines,
        },
        a,
    )


def cmd_tail(a, files: Dict[str, FileMap]) -> int:
    """Dosyanin sonu (yapilandirilmis): son N kod satiri + __main__ blogu (AST)."""
    rel = _norm_rel(Path(a.project), a.path)
    fm = files.get(rel)
    if not fm:
        return _err(f"dosya bulunamadi: {rel}", a)
    root = Path(a.project)
    try:
        src = (root / rel).read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        return _err(f"dosya okunamadi: {e}", a)
    lines = src.splitlines()
    total = len(lines)
    # __main__ blogu: parser'in AST tespiti (fm.main_block)
    out_lines: List[str] = []
    for i, ln in enumerate(lines, 1):
        if not ln.strip():
            continue
        if total - i + 1 <= a.lines:
            out_lines.append(f"{i}: {ln}")
    return _out(
        {
            "dosya": rel,
            "toplam_satir": total,
            "son_satirlar": out_lines,
            "main_blok": fm.main_block,
        },
        a,
    )


def cmd_lines(a, files: Dict[str, FileMap]) -> int:
    """Serbest satir araligi: --baslangic N + --n M (sed -n 'N,+M p' esdegeri)."""
    rel = _norm_rel(a.project, a.path)
    if rel not in files:
        return _err(f"dosya bulunamadi: {rel}", a)
    try:
        src = (Path(a.project) / rel).read_text(encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        return _err(f"dosya okunamadi: {e}", a)
    all_lines = src.splitlines()
    start = max(1, a.baslangic)
    n = max(1, a.n)
    if start > len(all_lines):
        return _err(
            f"baslangic {start} dosya uzerinde (toplam {len(all_lines)} satir)", a
        )
    end = min(len(all_lines), start + n - 1)
    lines = [f"{i}: {ln}" for i, ln in enumerate(all_lines[start - 1 : end], start)]
    return _out(
        {
            "dosya": rel,
            "toplam_satir": len(all_lines),
            "baslangic": start,
            "bitis": end,
            "satirlar": lines,
        },
        a,
    )
