"""kview — Python codebase question engine (package).

Usage:
    python kview.py --project <proj> <command>   (direct-run wrapper)
    python -m kview --project <proj> <command>   (this package)

Layers (one-way imports): models -> parser -> scan -> queries ->
commands/* -> cli. Output: JSON on stdout by default; errors: {"hata": ...} + exit != 0.

Author: Selim Keskin
"""

try:
    from importlib.metadata import version as _version

    __version__ = _version("kview")
except Exception:
    __version__ = "0.1.1"
