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
    """Proje kendini tanitir: kimlik + README + yapi + veri izleri + bagimlilik."""
    root = Path(a.project)
    data: Dict[str, Any] = {"proje": str(root)}

    # 1) Paket kimligi: pyproject.toml -> setup.cfg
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

    # 2) README (ilk N satir)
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

    # 3) Ust-seviye yapi (py dosya sayisiyla)
    yapi: List[Dict[str, Any]] = []
    try:
        for d in sorted(root.iterdir()):
            if d.is_dir() and not d.name.startswith((".",)):
                n = sum(1 for _ in d.glob("*.py"))
                if n:
                    yapi.append({"dizin": d.name, "py_dosya": n})
    except Exception:  # noqa: BLE001
        pass
    data["yapi"] = yapi

    # 3.5) Entry point (R5-2: "proje nedir?" sorusu "nasil calistirilir?"i de cevaplamiyor)
    eps = _detect_entrypoints(files)
    data["entrypoint"] = [{**e, "doc": _doc_of(files, e["dosya"])} for e in eps]

    # 3.6) Veri izleri (R6-1): kod-disi urunler projenin HALINI ele verir —
    # mevcut index, DB, lock, git. "Bu proje zaten hazirmis?" sorusu kazmadan cevaplanir.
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

    # 4) Dis bagimlilik (parse'den)
    external = sorted({m for fm in files.values() for m in fm.imports_external})
    data["dis_paketler"] = external[:50]

    # 5) Ana dosya docstring'leri (amaci ne anlatiyor?)
    amac: List[Dict[str, Any]] = []
    for path in ("cli.py", "main.py", "app.py", "server.py", "api.py", "__init__.py"):
        fm = files.get(path)
        if fm and fm.docstring:
            amac.append({"dosya": path, "docstring": fm.docstring[:300]})
    data["ana_docstringler"] = amac

    return _out(data, a)


def cmd_config(a, files: Dict[str, FileMap]) -> int:
    """Anahtar ayarlar: ust-seviye sabitler (ad=deger) + ortam degiskeni kullanimi."""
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


# komut -> {alan: tip} (discoverability: agent/sahip cikti sekmeyi tahmin etmesin)
_SCHEMA: Dict[str, Dict[str, Any]] = {
    "summary": {
        "proje": "str",
        "dikkat": "list[{neden,dosya,satir,doc}] (R5-3: serbest script'ler; cikti en basinda)",
        "dosya_sayisi": "int",
        "hariç_tutanlar": "dict (hariç anahtar -> dosya sayisi)",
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
        "entrypoint": "list[{dosya,tur,satir,fonk?,cagrilar?,doc}] (doc: modul docstring basi, R5)",
        "hatali_dosya": "dict (dosya -> hata metni)",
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
        "class": "dict|None (kosullu: symbol sinif ise)",
        "fonksiyon": "dict|None (kosullu: symbol fonk/metot ise)",
        "neyi_cagiriyor": "list[str] (kosullu)",
        "kime_cagrilan": "list[{dosya,fonk,satir}] (kosullu)",
        "ayni_dosyadaki": "dict{fonk: list[str], sinif: list[str]} (kosullu)",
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
        "agac": "list[{derinlik,fonk,ind}] (ind: '  ' x derinlik)",
    },
    "cycle": {
        "dongu": "int",
        "donguler": "list[list[str]] (modul zincirleri)",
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
        "readme": "dict|None (dosya,satir,baş)",
        "yapi": "list[{dizin,py_dosya}]",
        "entrypoint": "list[{dosya,tur,satir,fonk?,cagrilar?,doc}] (R5-2)",
        "veri_izleri": "dict{data_dizini?,hazirlik_izleri?,git?} (R6-1: kod-disi hazirlik kanitlari)",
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
        "ilk_satirlar": "list[str] ('N: metin')",
    },
    "tail": {
        "dosya": "str",
        "toplam_satir": "int",
        "son_satirlar": "list[str] ('N: metin')",
        "main_blok": "dict|None",
    },
    "lines": {
        "dosya": "str",
        "toplam_satir": "int",
        "baslangic": "int",
        "bitis": "int",
        "satirlar": "list[str] ('N: metin')",
    },
}


def cmd_schema(a, files: Dict[str, FileMap]) -> int:
    """Komut cikti semalari (alan + tip). --komut verilmezse tumu listelenir."""
    hedef = a.komut
    if hedef:
        if hedef not in _SCHEMA:
            return _err(f"komut bilinmiyor: {hedef} (mevcut: {', '.join(_SCHEMA)})", a)
        out = {"komut": hedef, "alanlar": _SCHEMA[hedef]}
    else:
        out = {
            "komut": None,
            "sayi": len(_SCHEMA),
            "alanlar": {k: list(v.keys()) for k, v in _SCHEMA.items()},
        }
    return _out(out, a)
