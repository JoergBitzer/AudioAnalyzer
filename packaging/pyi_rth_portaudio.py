# PyInstaller runtime hook: on Linux, sounddevice looks for PortAudio with ctypes.util.find_library, which does not
# see libraries inside the bundle. Point it to the bundled copy (if there is one), else the system library is used.
import ctypes.util
import os
import sys

if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
    _bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "libportaudio.so.2")
    _orig = ctypes.util.find_library

    def _find_library(name):
        if name == "portaudio" and os.path.exists(_bundled):
            return _bundled
        return _orig(name)

    ctypes.util.find_library = _find_library
