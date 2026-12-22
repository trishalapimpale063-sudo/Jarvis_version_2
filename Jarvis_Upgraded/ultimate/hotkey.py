"""Windows shortcut reservation, with release polling for the configured keys only."""
import ctypes
from ctypes import wintypes
import sys
from time import monotonic
from PyQt6.QtCore import QAbstractNativeEventFilter, QTimer, Qt

HOTKEY_ID = 0x4A52
WM_HOTKEY = 0x0312


class PressShortcut(QAbstractNativeEventFilter):
    def __init__(self, window, begin, finish, abort, *, hotkey_id=HOTKEY_ID, once=False, hold_ms=0):
        super().__init__()
        self.hotkey_id, self.once = hotkey_id, once
        self.window, self.begin, self.finish, self.abort = window, begin, finish, abort
        self.registered = False
        self.hwnd = 0
        self.keys = ()
        self.hold_ms=hold_ms
        self.pending=False
        self.capturing=False
        self.timer = QTimer(window, interval=10 if hold_ms else 30)
        if hold_ms:
            self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._check)
        self._user = None
        if sys.platform == "win32":
            self._user = ctypes.WinDLL("user32", use_last_error=True)
            self._user.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
            self._user.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
            self._user.GetAsyncKeyState.argtypes = (ctypes.c_int,)
            self._user.GetAsyncKeyState.restype = ctypes.c_short

    def register(self, shortcut):
        self.close()
        if self._user is None:
            return "The global shortcut is available on Windows."
        parts = shortcut.split("+")
        if parts[0] != "Ctrl" or len(parts) not in (2, 3):
            return "Choose a Ctrl shortcut."
        fn = parts[-1]
        vk = 32 if fn == "Space" else 0x6F + int(fn[1:])
        second_mask, second_key = (0, 0) if len(parts) == 2 else ((4, 0x10) if parts[1] == "Shift" else (1, 0x12))
        self.hwnd = int(self.window.winId())
        self.registered = bool(self._user.RegisterHotKey(self.hwnd, self.hotkey_id, 0x4000 | 2 | second_mask, vk))
        self.keys = tuple(k for k in (vk, 0x11, second_key) if k) if self.registered else ()
        return "" if self.registered else f"{shortcut} is unavailable. Try another shortcut."

    def nativeEventFilter(self, event_type, message):
        if self.registered and bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.hWnd == self.hwnd and msg.wParam == self.hotkey_id:
                if self.once:
                    self.begin()
                elif not self.timer.isActive():
                    self._pressed()
                return True, 0
        return False, 0

    def _held(self):
        return bool(self.registered and self.keys and
                    all(self._user.GetAsyncKeyState(key) & 0x8000 for key in self.keys))

    def _pressed(self):
        if self.hold_ms:
            self.deadline=monotonic()+self.hold_ms/1000
            self.pending=self._held()
            if self.pending:
                self.timer.start()
            self.tap()
        elif self._held() and self.begin():
            self.timer.start()

    def capture_held(self):
        """Called by the audio callback too. A release stays released until a new hold."""
        if self.capturing and not self._held():
            self.capturing=False
        return self.capturing

    def disarm(self):
        self.pending=self.capturing=False
        self.timer.stop()

    def _check(self):
        if self.hold_ms:
            if self.pending:
                if not self._held():
                    self.disarm()
                elif monotonic()>=self.deadline:
                    self.pending=False
                    self.capturing=True
                    if not self.begin():
                        self.disarm()
            elif not self.capture_held():
                self.disarm()
                self.finish()
            return
        if not self._held():
            self.timer.stop()
            self.finish()

    def close(self):
        self.disarm()
        if self.registered:
            self._user.UnregisterHotKey(self.hwnd, self.hotkey_id)
            self.registered = False
        self.abort()
