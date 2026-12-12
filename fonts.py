"""Register bundled fonts for this process without installing them system-wide."""

import ctypes
import ctypes.util
from pathlib import Path
import sys


def register_fonts():
    directory = Path(__file__).resolve().parent / "fonts"
    if sys.platform == "win32":
        add_font = ctypes.windll.gdi32.AddFontResourceExW
        add_font.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        add_font.restype = ctypes.c_int
        registered = [add_font(str(directory / name), 0x10, None)
                      for name in ("SpaceGrotesk.ttf", "JetBrainsMono.ttf")]
        import gi
        gi.require_version("PangoCairo", "1.0")
        from gi.repository import PangoCairo
        PangoCairo.FontMap.get_default().changed()
        return all(registered)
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
    results = [fontconfig.FcConfigAppFontAddFile(config, str(directory / name).encode())
               for name in ("SpaceGrotesk.ttf", "JetBrainsMono.ttf")]
    import gi
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import PangoCairo
    PangoCairo.FontMap.get_default().changed()
    return all(results)
