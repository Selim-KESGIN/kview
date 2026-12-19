"""kview — Python kod tabani soru motoru (paket).

Kullanim:
    python kview.py --project <proje> <komut>   (tools/ icerindeki eski wrapper)
    python -m kview --project <proje> <komut>   (bu paket)

Katmanlar (tek yonlu ithal): models -> parser -> scan -> queries ->
commands/* -> cli. Cikti: varsayilan JSON (stdout); hata: {"hata": ...} + exit!=0.

Author: Selim Keskin
"""

try:
    from importlib.metadata import version as _version

    __version__ = _version("kview")
except Exception:
    __version__ = "0.1.0"
