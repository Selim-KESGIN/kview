"""kview.commands.project — about, config.

Author: Selim Keskin
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from ..models import FileMap
from ..output import _cap, _err, _out
from ..queries import _detect_entrypoints, _doc_of


def _human_size(n: int) -> str:
    """Bayt -> insani boyut (16916525 -> '16.9M')."""
    if n < 1024:
        return f"{n}B"
    x = float(n)
    for birim in ("K", "M", "G"):
        x /= 1024
        if x < 1024:
            return f"{x:.1f}{birim}"
    return f"{x / 1024:.1f}T"


def cmd_about(a, files: Dict[str, FileMap]) -> int:
    """The project introduces itself: identity + README + structure + state evidence + deps."""
    root = Path(a.project)
    data: Dict[str, Any] = {"proje": str(root)}

    # 1) package identity: pyproject.toml -> setup.cfg
    pp = root / "pyproject.toml"
    if pp.exists():
        try:
            import tomllib

            with open(pp, "rb") as f:
                t = tomllib.load(f)
            proj = t.get("project", {})
            data["kimlik"] = {
                "kaynak": "pyproject.toml",
                "name": proj.get("name"),
                "version": proj.get("version"),
                "description": proj.get("description"),
                "requires_python": proj.get("requires-python"),
                "dependencies": (proj.get("dependencies") or [])[:50],
            }
        except Exception as e:  # noqa: BLE001
            data["kimlik"] = {"hata": f"pyproject okunamadi: {e}"}
    if "kimlik" not in data:
        sc = root / "setup.cfg"
        if sc.exists():
            try:
                from configparser import ConfigParser

                cp = ConfigParser()
                cp.read(sc, encoding="utf-8")
                md = cp["metadata"] if cp.has_section("metadata") else {}
                data["kimlik"] = {
                    "kaynak": "setup.cfg",
                    "name": md.get("name"),
                    "version": md.get("version"),
                    "description": (md.get("description") or "")[:300],
                }
            except Exception as e:  # noqa: BLE001
                data["kimlik"] = {"hata": f"setup.cfg okunamadi: {e}"}

    # 2) README (first N lines)
    for rd in ("README.md", "README.rst", "README", "README.txt"):
        rp = root / rd
        if rp.exists():
            try:
                lines = rp.read_text(encoding="utf-8", errors="replace").splitlines()
                data["readme"] = {
                    "dosya": rd,
                    "satir": len(lines),
                    "bas": lines[: a.lines],
                }
                break
            except Exception as e:  # noqa: BLE001
                data["readme"] = {"hata": f"readme okunamadi: {e}"}

    # 3) top-level structure (with .py file counts)
    structure: List[Dict[str, Any]] = []
    try:
        for d in sorted(root.iterdir()):
            if d.is_dir() and not d.name.startswith((".",)):
                n = sum(1 for _ in d.glob("*.py"))
                if n:
                    structure.append({"dizin": d.name, "py_dosya": n})
    except Exception:  # noqa: BLE001
        pass
    data["yapi"] = structure

    # 3.5) entrypoints (R5-2: "what is this project?" must also answer "how do I run it?")
    eps = _detect_entrypoints(files)
    data["entrypoint"] = [{**e, "doc": _doc_of(files, e["dosya"])} for e in eps]

    # 3.6) state evidence (R6-1): non-code artifacts reveal the project's STATE —
    # existing index, DB, locks, git. "Was this project already set up?" without digging.
    veri_izleri: Dict[str, Any] = {}
    try:
        data_d = root / "data"
        if data_d.is_dir():
            boyut, adet = 0, 0
            for dosya in data_d.rglob("*"):
                if dosya.is_file():
                    boyut += dosya.stat().st_size
                    adet += 1
            veri_izleri["data_dizini"] = f"{_human_size(boyut)} ({adet} dosya)"
        iz: List[str] = []
        atlan = (
            ".git",
            "build",
            "dist",
            "node_modules",
            "__pycache__",
            ".venv",
            "venv",
            ".mypy_cache",
            ".pytest_cache",
            ".ruff_cache",
            ".cache",
            ".tox",
        )
        for ad in (
            "*.faiss",
            "*.pkl",
            "*.idx",
            "*.npz",
            "*.db",
            "*.sqlite",
            "*.sqlite3",
        ):
            for dosya in root.rglob(ad):
                dizinler = dosya.relative_to(root).parts[:-1]
                if any(p in atlan or p.endswith(".egg-info") for p in dizinler):
                    continue
                iz.append(
                    f"{dosya.relative_to(root)} ({_human_size(dosya.stat().st_size)})"
                )
        for ad in ("uv.lock", "poetry.lock", "Pipfile.lock", "requirements.txt"):
            if (root / ad).exists():
                iz.append(ad)
        if iz:
            veri_izleri["hazirlik_izleri"] = sorted(set(iz))[:20]
        veri_izleri["git"] = (root / ".git").exists()
    except Exception:  # noqa: BLE001
        pass
    data["veri_izleri"] = veri_izleri

    # 4) external dependencies (from the parse)
    external = sorted({m for fm in files.values() for m in fm.imports_external})
    data["dis_paketler"] = external[:50]

    # 5) docstrings of key files (what do they say the project does?)
    amac: List[Dict[str, Any]] = []
    for path in ("cli.py", "main.py", "app.py", "server.py", "api.py", "__init__.py"):
        fm = files.get(path)
        if fm and fm.docstring:
            amac.append({"dosya": path, "docstring": fm.docstring[:300]})
    data["ana_docstringler"] = amac

    return _out(data, a)


def cmd_config(a, files: Dict[str, FileMap]) -> int:
    """Key settings: top-level constants (name=value) + environment variable usage."""
    sabitler: List[Dict[str, Any]] = []
    envler: List[Dict[str, Any]] = []
    for path, fm in files.items():
        for c in fm.constants:
            sabitler.append(
                {
                    "dosya": path,
                    "name": c["name"],
                    "deger": c["deger"],
                    "satir": c["satir"],
                }
            )
        for e in fm.env_vars:
            envler.append({"dosya": path, "env": e["env"], "satir": e["satir"]})
    sabitler.sort(key=lambda r: (r["dosya"], r["satir"]))
    envler.sort(key=lambda r: (r["dosya"], r["satir"]))
    return _out(
        {
            "sabit": len(sabitler),
            "ortam_degiskeni": len(envler),
            "sabitler": _cap(sabitler, a.limit),
            "env": _cap(envler, a.limit),
        },
        a,
    )


# command -> {field: type} (discoverability: never guess the output shape)
_SCHEMA: Dict[str, Dict[str, Any]] = {
    "summary": {
        "proje": "str",
        "dikkat": "list[{neden,dosya,satir,doc}] (R5-3: free scripts; shown first in output)",
        "dosya_sayisi": "int",
        "hariç_tutanlar": "dict (exclusion key -> file count)",
        "toplam_satir": "int",
        "sinif": "int",
        "nested_sinif": "int",
        "fonksiyon": "int",
        "nested_fonk": "int",
        "metot": "int",
        "ic_bagimlilik": "int",
        "dis_bagimlilik": "int",
        "dis_paketler": "list[str]",
        "stdlib_paketler": "list[str]",
        "en_buyuk_dosya": "list[{dosya,satir,sinif,fonk}]",
        "entrypoint": "list[{dosya,tur,satir,fonk?,cagrilar?,doc}] (doc: module docstring preview, R5)",
        "hatali_dosya": "dict (file -> error text)",
    },
    "files": {"sayi": "int", "files": "list[{dosya,satir,sinif,fonk,metot}]"},
    "toc": {
        "dosya": "str",
        "satir": "int",
        "iskelet": "list[{tip,ad,baslangic,bitis,imza?,doc?,metot?}]",
    },
    "file": {
        "dosya": "str",
        "satir": "int",
        "docstring": "str",
        "imports_ic": "list[str]",
        "imports_dis": "list[str]",
        "import_detay": "list[{type,module,names,level?,satir,kosullu}]",
        "sabitler": "list[{name,deger,satir}]",
        "env": "list[{env,satir}]",
        "siniflar": "list[ClassInfo]",
        "ic_siniflar": "list[ClassInfo]",
        "fonksiyonlar": "list[Symbol]",
        "ic_fonk": "list[Symbol]",
        "metotlar": "list[Symbol]",
        "tum_adlar": "list[str]",
        "global_atamalar": "list[str]",
        "hatalar": "str|None",
        "main_blok": "dict|None",
    },
    "class": {
        "ad": "str",
        "bulunan": "int",
        "classlar": "list[{name,file,line,end_line,docstring,bases,methods,...}]",
    },
    "func": {
        "ad": "str",
        "bulunan": "int",
        "fonksiyonlar": "list[Symbol]",
    },
    "context": {
        "symbol": "str",
        "tür": "str (fonksiyon|class)",
        "class": "dict|None (conditional: present when the symbol is a class)",
        "fonksiyon": "dict|None (conditional: present when the symbol is a function/method)",
        "neyi_cagiriyor": "list[str] (conditional)",
        "kime_cagrilan": "list[{dosya,fonk,satir}] (conditional)",
        "ayni_dosyadaki": "dict{fonk: list[str], sinif: list[str]} (conditional)",
    },
    "search": {
        "sorgu": "str",
        "bulunan": "int",
        "sonuclar": "list[{dosya,nerede,satir,yapı}]",
    },
    "grep": {
        "regex": "str",
        "dosya": "str|None",
        "bulunan": "int",
        "limit_doldu": "bool",
        "sonuclar": "list[{dosya,satir,satir_metni,symbol}]",
    },
    "deps": {
        "modul": "str",
        "ic_import": "list[str]",
        "dis_import": "list[str]",
        "import_detay": "list[{modul,nesneler,satir,kosullu}]",
    },
    "imported-by": {
        "modul": "str",
        "import_edilen_dosya": "int",
        "sonuclar": "list[{dosya,import}]",
    },
    "callers": {
        "fonk": "str",
        "cagiran": "int",
        "sonuclar": "list[{dosya,fonk,satir}]",
    },
    "callees": {
        "fonk": "str",
        "dosya": "str",
        "satir": "int",
        "neyi_cagiriyor": "list[str]",
    },
    "call-tree": {
        "kok": "str",
        "agac": "list[{derinlik,fonk,ind}] (ind: '  ' x depth)",
    },
    "cycle": {
        "dongu": "int",
        "donguler": "list[list[str]] (module chains)",
    },
    "api": {
        "endpoint": "int",
        "sonuclar": "list[{dosya,satir,yol,dekorator}]",
    },
    "db-schema": {
        "sqlalchemy_tablo": "int",
        "sql_nesne": "int",
        "toplam": "int",
        "sonuclar": "list[...]",
    },
    "entrypoints": {
        "entrypoint": "list[{dosya,tur,satir,cagrilar|fonk}]",
    },
    "types": {
        "veri_modeli": "int",
        "sonuclar": "list[{dosya,sinif,kalitima,dek,attr}]",
    },
    "todo": {
        "toplam": "int",
        "sonuclar": "list[{dosya,satir,etiket,metin}]",
    },
    "dead-code": {
        "kullanimaz_fonk": "int",
        "sonuclar": "list[{dosya,fonk,satir}]",
    },
    "about": {
        "proje": "str",
        "kimlik": "dict|None (pyproject/setup.cfg)",
        "readme": "dict|None (file, lines, head)",
        "yapi": "list[{dizin,py_dosya}]",
        "entrypoint": "list[{dosya,tur,satir,fonk?,cagrilar?,doc}] (R5-2)",
        "veri_izleri": "dict{data_dizini?,hazirlik_izleri?,git?} (R6-1: non-code readiness evidence)",
        "dis_paketler": "list[str]",
        "ana_docstringler": "list[{dosya,docstring}]",
    },
    "config": {
        "sabit": "int",
        "ortam_degiskeni": "int",
        "sabitler": "list[{dosya,name,deger,satir}]",
        "env": "list[{dosya,env,satir}]",
    },
    "head": {
        "dosya": "str",
        "modul_docstring": "str",
        "ilk_satirlar": "list[str] ('N: text')",
    },
    "tail": {
        "dosya": "str",
        "toplam_satir": "int",
        "son_satirlar": "list[str] ('N: text')",
        "main_blok": "dict|None",
    },
    "lines": {
        "dosya": "str",
        "toplam_satir": "int",
        "baslangic": "int",
        "bitis": "int",
        "satirlar": "list[str] ('N: text')",
    },
    "map": {
        "scanned": "int (python file count)",
        "files_written": "list[str] (written .json maps)",
    },
}


def cmd_schema(a, files: Dict[str, FileMap]) -> int:
    """Command output schemas (field + type). Without --komut, all commands are listed."""
    hedef = a.komut
    if hedef:
        if hedef not in _SCHEMA:
            return _err(f"unknown command: {hedef} (available: {', '.join(_SCHEMA)})", a)
        out = {"komut": hedef, "alanlar": _SCHEMA[hedef]}
    else:
        out = {
            "komut": None,
            "sayi": len(_SCHEMA),
            "alanlar": {k: list(v.keys()) for k, v in _SCHEMA.items()},
        }
    return _out(out, a)
