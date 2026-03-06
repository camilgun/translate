"""
GlobalHotkeyManager — registers a system-wide hotkey on macOS.

Primary backend: Carbon RegisterEventHotKey via ctypes.
Fallback backend: NSEvent global monitor.
"""

from __future__ import annotations

import ctypes
from ctypes import util

from traduttore.core.shortcut_utils import parse_shortcut


_MOD_MASK = 0  # AppKit modifier mask, computed lazily
_ACTIVE_MANAGER = None
_CARBON = None
_CARBON_AVAILABLE = False
_HANDLER_REF = None
_HANDLER_CALLBACK = None


def _relevant_mod_mask() -> int:
    global _MOD_MASK
    if not _MOD_MASK:
        from AppKit import (
            NSEventModifierFlagCommand, NSEventModifierFlagControl,
            NSEventModifierFlagShift, NSEventModifierFlagOption,
        )
        _MOD_MASK = (NSEventModifierFlagCommand | NSEventModifierFlagControl |
                     NSEventModifierFlagShift | NSEventModifierFlagOption)
    return _MOD_MASK


def _four_char_code(value: str) -> int:
    return int.from_bytes(value.encode("ascii"), "big")


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [
        ("eventClass", ctypes.c_uint32),
        ("eventKind", ctypes.c_uint32),
    ]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [
        ("signature", ctypes.c_uint32),
        ("id", ctypes.c_uint32),
    ]


_KEY_CODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7,
    "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
    "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22,
    "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29,
    "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "return": 36,
    "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43,
    "/": 44, "n": 45, "m": 46, ".": 47, "tab": 48, "space": 49,
    "`": 50, "delete": 51, "escape": 53, "up": 126, "down": 125,
    "left": 123, "right": 124,
}

_CARBON_MODIFIERS = {
    "cmd": 1 << 8,
    "shift": 1 << 9,
    "alt": 1 << 11,
    "ctrl": 1 << 12,
}


def _load_carbon():
    global _CARBON
    global _CARBON_AVAILABLE
    global _HANDLER_REF
    global _HANDLER_CALLBACK

    if _CARBON is not None or _CARBON_AVAILABLE:
        return _CARBON

    carbon_path = util.find_library("Carbon")
    if not carbon_path:
        carbon_path = "/System/Library/Frameworks/Carbon.framework/Carbon"

    try:
        carbon = ctypes.cdll.LoadLibrary(carbon_path)

        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p

        carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(_EventTypeSpec),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        carbon.InstallEventHandler.restype = ctypes.c_int32

        carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            _EventHotKeyID,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        carbon.RegisterEventHotKey.restype = ctypes.c_int32

        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        carbon.UnregisterEventHotKey.restype = ctypes.c_int32

        callback_type = ctypes.CFUNCTYPE(
            ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

        def event_handler(next_handler, event_ref, user_data):
            del next_handler, event_ref, user_data
            mgr = _ACTIVE_MANAGER
            if mgr is None or not mgr._enabled:
                return 0
            try:
                mgr._callback()
            except Exception:
                pass
            return 0

        _HANDLER_CALLBACK = callback_type(event_handler)
        event_type = _EventTypeSpec(_four_char_code("keyb"), 6)
        handler_ref = ctypes.c_void_p()
        status = carbon.InstallEventHandler(
            carbon.GetApplicationEventTarget(),
            _HANDLER_CALLBACK,
            1,
            ctypes.byref(event_type),
            None,
            ctypes.byref(handler_ref),
        )
        if status != 0:
            return None

        _HANDLER_REF = handler_ref
        _CARBON = carbon
        _CARBON_AVAILABLE = True
        return carbon
    except Exception:
        return None


def _parse_carbon_shortcut(shortcut_str: str) -> tuple[int | None, int]:
    parts = [p.strip().lower() for p in shortcut_str.split("+")]
    key_code: int | None = None
    modifiers = 0

    for part in parts:
        if part in _CARBON_MODIFIERS:
            modifiers |= _CARBON_MODIFIERS[part]
        elif part in _KEY_CODES:
            key_code = _KEY_CODES[part]
        elif len(part) == 1 and part in _KEY_CODES:
            key_code = _KEY_CODES[part]

    return key_code, modifiers


class GlobalHotkeyManager:
    """
    Listens for a configurable key combination system-wide and calls a callback.
    """

    def __init__(self, on_triggered) -> None:
        self._callback = on_triggered
        self._monitor = None
        self._hotkey_ref = None
        self._key_char: str = "\r"
        self._mod_mask: int = 0
        self._enabled: bool = True
        self._shortcut_str: str = ""

    def start(self, shortcut_str: str) -> None:
        self._shortcut_str = shortcut_str
        self._key_char, self._mod_mask = parse_shortcut(shortcut_str)
        self._register_backend()

    def stop(self) -> None:
        self._unregister_backend()

    def update_shortcut(self, shortcut_str: str) -> None:
        self._shortcut_str = shortcut_str
        self._key_char, self._mod_mask = parse_shortcut(shortcut_str)
        self._unregister_backend()
        self._register_backend()

    def pause(self) -> None:
        self._enabled = False

    def resume(self) -> None:
        self._enabled = True

    def _register_backend(self) -> None:
        global _ACTIVE_MANAGER

        carbon = _load_carbon()
        if carbon is not None:
            key_code, modifiers = _parse_carbon_shortcut(self._shortcut_str)
            if key_code is not None:
                hotkey_id = _EventHotKeyID(_four_char_code("TRDT"), 1)
                hotkey_ref = ctypes.c_void_p()
                status = carbon.RegisterEventHotKey(
                    key_code,
                    modifiers,
                    hotkey_id,
                    carbon.GetApplicationEventTarget(),
                    0,
                    ctypes.byref(hotkey_ref),
                )
                if status == 0:
                    self._hotkey_ref = hotkey_ref
                    _ACTIVE_MANAGER = self
                    return

        self._install_appkit_monitor()

    def _unregister_backend(self) -> None:
        global _ACTIVE_MANAGER

        if self._hotkey_ref is not None and _CARBON_AVAILABLE and _CARBON is not None:
            _CARBON.UnregisterEventHotKey(self._hotkey_ref)
            self._hotkey_ref = None
        if self._monitor is not None:
            from AppKit import NSEvent
            NSEvent.removeMonitor_(self._monitor)
            self._monitor = None
        if _ACTIVE_MANAGER is self:
            _ACTIVE_MANAGER = None

    def _install_appkit_monitor(self) -> None:
        from AppKit import NSEvent, NSEventMaskKeyDown

        mgr = self

        def handler(event):
            if not mgr._enabled:
                return
            try:
                flags = event.modifierFlags() & _relevant_mod_mask()
                chars = event.charactersIgnoringModifiers() or ""
                if flags == mgr._mod_mask and chars == mgr._key_char:
                    mgr._callback()
            except Exception:
                pass

        self._monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, handler)
