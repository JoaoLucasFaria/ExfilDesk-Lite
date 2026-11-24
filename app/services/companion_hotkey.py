"""Windows overlay hotkey using the application's own native event queue."""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, Qt
from PySide6.QtGui import QKeySequence


WM_HOTKEY = 0x0312
HOTKEY_ID = 0x5A71
MOD_NOREPEAT = 0x4000


def hotkey_codes(shortcut):
    sequence = QKeySequence.fromString(shortcut, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1:
        return None
    combo = sequence[0]
    key = combo.key()
    flags = combo.keyboardModifiers()
    known = Qt.KeyboardModifier
    accepted = known.ControlModifier | known.AltModifier | known.ShiftModifier
    if flags & ~accepted or not flags & (known.ControlModifier | known.AltModifier):
        return None
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        vk = int(key)
    elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F11:
        vk = 0x70 + int(key) - int(Qt.Key.Key_F1)
    else:
        return None
    mods = (2 if flags & known.ControlModifier else 0) | (1 if flags & known.AltModifier else 0)
    mods |= 4 if flags & known.ShiftModifier else 0
    return mods | MOD_NOREPEAT, vk


class CompanionHotkey(QAbstractNativeEventFilter):
    def __init__(self, app, toggle):
        super().__init__()
        self.app = app
        self.toggle = toggle
        self._user32 = None

    def register(self, shortcut):
        self.close()
        if not shortcut:
            return ""
        codes = hotkey_codes(shortcut)
        if codes is None:
            return "Choose Ctrl or Alt plus a letter, digit or F1-F11. Shift is optional."
        if sys.platform != "win32" or self.app.platformName() != "windows":
            return "The global Companion shortcut requires the Windows desktop."
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.UnregisterHotKey.restype = wintypes.BOOL
        if not user32.RegisterHotKey(None, HOTKEY_ID, *codes):
            return f"Companion shortcut unavailable ({shortcut}). It may already be in use."
        self._user32 = user32
        self.app.installNativeEventFilter(self)
        return ""

    def close(self):
        if self._user32 is not None:
            self._user32.UnregisterHotKey(None, HOTKEY_ID)
            self.app.removeNativeEventFilter(self)
            self._user32 = None

    def nativeEventFilter(self, event_type, message):
        if self._user32 is not None and event_type == b"windows_dispatcher_MSG":
            event = wintypes.MSG.from_address(int(message))
            if event.message == WM_HOTKEY and event.wParam == HOTKEY_ID:
                self.toggle()
                return True, 0
        return False, 0
