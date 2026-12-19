"""kview i18n guard — source text must be English (khunt policy).

Comments, docstrings and CLI help strings are checked for Turkish tokens.
String literals are stripped first because the JSON output keys are Turkish
BY CONTRACT (see README section 4.2 and test_schema.py).

Run:
    python -m pytest kview/tests/test_i18n.py -q

Author: Selim Keskin
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Distinctive Turkish stems (word-boundary, case-insensitive).
TURKCE = [
    "aciklama", "acik", "agac", "adim", "alistir", "ama", "ana", "anahtar",
    "aralik", "arama", "agaci", "baslangic", "basarisiz", "bastir", "belirli",
    "biraz", "bitis", "bos", "bulunamadi", "bulunur", "cagri", "cagiran",
    "cagrilan", "cevap", "cogu", "cozum", "cos", "degisken", "degismez",
    "deger", "diger", "doldur", "dongu", "dongusel", "durum", "edilmez",
    "esdegeri", "gecis", "gecerli", "govde", "giris", "gizli", "golgeleme",
    "hal", "hali", "hariç", "isim", "islev", "islem", "kacirma", "kapali",
    "kaynak", "kayit", "kelime", "kirmizilir", "kismen", "kullanim",
    "kullanimaz", "kullanan", "kullanimlar", "kullanimlari", "kusak",
    "okunur", "okunamadi", "onleme", "opsek", "ozet", "ozel", "sabit",
    "sadece", "satici", "sinif", "sinirlar", "sinirsiz", "sirasi", "siralari",
    "sirin", "taban", "tamam", "tamamlar", "tanim", "tanimlar", "tanitir",
    "tarak", "tarama", "taramalar", "uzerinde", "varis", "verir", "yapi",
    "yazilir", "yeterli", "yukler", "yuklenemedi", "yukluyse", "zaman",
]

# public CLI flag names are Turkish by contract (documented in README 4.1)
BAYRAKLAR = {"baslangic", "sadece"}

DESEN = re.compile(r"\b(" + "|".join(TURKCE) + r")\b", re.IGNORECASE)
# string literals (single/double/triple quoted) are stripped before scanning
_LITERAL = re.compile(r'("""(?:.|\n)*?"""|\'\'\'(?:.|\n)*?\'\'\'|"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')')


def test_source_is_english() -> None:
    """Comments/docstrings/help text must not contain Turkish tokens."""
    ihlaller: list[str] = []
    for dosya in sorted(ROOT.rglob("*.py")):
        if "__pycache__" in str(dosya):
            continue
        metin = dosya.read_text(encoding="utf-8")
        temiz = _LITERAL.sub('""', metin)
        for i, satir in enumerate(temiz.splitlines(), 1):
            m = DESEN.search(satir)
            if m and m.group(0).lower() not in BAYRAKLAR:
                ihlaller.append(f"{dosya.relative_to(ROOT)}:{i}: {m.group(0)}")
    assert not ihlaller, "Turkish text found in source:\n" + "\n".join(ihlaller[:30])
