"""Register bundled fonts for this process without installing them system-wide."""

import ctypes
import ctypes.util
from pathlib import Path


def register_fonts():
    library = ctypes.util.find_library("fontconfig")
    if not library:
        return False
    fontconfig = ctypes.CDLL(library)
    fontconfig.FcConfigGetCurrent.restype = ctypes.c_void_p
    fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    fontconfig.FcConfigAppFontAddFile.restype = ctypes.c_int
    config = fontconfig.FcConfigGetCurrent()
    if not config:
        return False
    directory = Path(__file__).resolve().parent / "fonts"
    results = [fontconfig.FcConfigAppFontAddFile(config, str(directory / name).encode())
               for name in ("SpaceGrotesk.ttf", "JetBrainsMono.ttf")]
    import gi
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import PangoCairo
    PangoCairo.FontMap.get_default().changed()
    return all(results)
