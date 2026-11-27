"""Best-effort dark caption for the native Windows frame of the main window."""

import sys

from PySide6.QtWidgets import QApplication


def apply_dark_caption(window, background, foreground):
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return

    import ctypes
    from ctypes import wintypes

    class HighContrast(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("scheme", wintypes.LPWSTR)]

    try:
        settings = ctypes.WinDLL("user32").SystemParametersInfoW
        settings.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT)
        settings.restype = wintypes.BOOL
        contrast = HighContrast(size=ctypes.sizeof(HighContrast))
        if settings(0x0042, contrast.size, ctypes.byref(contrast), 0) and contrast.flags & 1:
            return

        set_attribute = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
    except (OSError, AttributeError):
        return

    set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, wintypes.LPCVOID, wintypes.DWORD)
    set_attribute.restype = ctypes.c_long
    hwnd = int(window.winId())

    def apply(attribute, value):
        return set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) >= 0

    def colorref(value):
        red, green, blue = bytes.fromhex(value.removeprefix("#"))
        return wintypes.DWORD(red | green << 8 | blue << 16)

    # Immersive mode honors the system theme where supported. Explicit caption
    # and text colors are documented on Windows 11, and affect only this HWND.
    apply(20, wintypes.BOOL(True))
    if apply(36, colorref(foreground)) and not apply(35, colorref(background)):
        apply(36, wintypes.DWORD(0xFFFFFFFF))
