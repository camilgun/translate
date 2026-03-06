"""
System-level text operations:
  - get_selected_text(): read selected text from the focused app
  - paste_text(): set clipboard then simulate Cmd+V
  - is_focused_element_editable(): check via Accessibility API
"""

from __future__ import annotations

import time

# Virtual key codes (macOS HID)
_C_KEYCODE = 8   # 'C'
_V_KEYCODE = 9   # 'V'


def _get_focused_ui_element():
    try:
        import ApplicationServices as AS
        system = AS.AXUIElementCreateSystemWide()
        err, focused = AS.AXUIElementCopyAttributeValue(
            system, "AXFocusedUIElement", None)
        if err or focused is None:
            return None
        return focused
    except Exception:
        return None


def _ax_attribute(element, attribute: str):
    try:
        import ApplicationServices as AS
        err, value = AS.AXUIElementCopyAttributeValue(element, attribute, None)
        if err:
            return None
        return value
    except Exception:
        return None


def _post_cmd_key(key_code: int) -> None:
    """Post a Cmd+key press and release event to the system HID event stream."""
    try:
        import Quartz
        source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        # Key down
        ev = Quartz.CGEventCreateKeyboardEvent(source, key_code, True)
        Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        # Key up
        ev = Quartz.CGEventCreateKeyboardEvent(source, key_code, False)
        Quartz.CGEventSetFlags(ev, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
    except Exception:
        pass


def get_selected_text() -> tuple[str | None, str | None]:
    """
    Capture currently selected text from the focused app.

    Strategy chain:
      1. Accessibility-selected text from the focused element
      2. Cmd+C clipboard capture fallback

    Returns (selected_text, original_clipboard).
    selected_text is None if nothing was selected or clipboard didn't change.
    """
    selected = _get_selected_text_via_accessibility()
    if selected:
        return selected, None

    return _get_selected_text_via_clipboard_copy()


def _get_selected_text_via_accessibility() -> str | None:
    """
    Read selected text directly from the focused accessibility element.
    This is more reliable than the clipboard-copy trick in custom text views.
    """
    focused = _get_focused_ui_element()
    if focused is None:
        return None

    selected = _ax_attribute(focused, "AXSelectedText")
    if isinstance(selected, str) and selected.strip():
        return selected

    value = _ax_attribute(focused, "AXValue")
    selected_range = _ax_attribute(focused, "AXSelectedTextRange")

    # Some controls expose the full value plus a selected range instead of
    # AXSelectedText. Extract the slice when the range shape is available.
    if isinstance(value, str) and value and selected_range is not None:
        try:
            location = int(selected_range.location)
            length = int(selected_range.length)
            if length > 0:
                snippet = value[location:location + length]
                return snippet if snippet.strip() else None
        except Exception:
            pass

    return None


def _get_selected_text_via_clipboard_copy() -> tuple[str | None, str | None]:
    """Fallback capture using synthetic Cmd+C and clipboard polling."""
    try:
        from AppKit import NSPasteboard, NSPasteboardTypeString
        pb = NSPasteboard.generalPasteboard()
        old_count = pb.changeCount()
        old_content = pb.stringForType_(NSPasteboardTypeString)

        _post_cmd_key(_C_KEYCODE)

        # Poll for clipboard change (up to 0.5 s)
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            time.sleep(0.05)
            if pb.changeCount() != old_count:
                break

        if pb.changeCount() == old_count:
            return None, old_content  # nothing was copied

        new_content = pb.stringForType_(NSPasteboardTypeString) or ""
        return (new_content if new_content.strip() else None), old_content
    except Exception:
        return None, None


def paste_text(text: str, restore_clipboard: str | None = None) -> None:
    """
    Place text in the clipboard and simulate Cmd+V to paste it into the
    currently focused app.  Optionally restores the clipboard afterward.
    """
    try:
        from AppKit import NSPasteboard, NSPasteboardTypeString
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(text, NSPasteboardTypeString)

        time.sleep(0.05)
        _post_cmd_key(_V_KEYCODE)
        time.sleep(0.15)

        # Restore original clipboard so the user's prior content is preserved
        if restore_clipboard is not None:
            pb.clearContents()
            if restore_clipboard:
                pb.setString_forType_(restore_clipboard, NSPasteboardTypeString)
    except Exception:
        pass


def is_focused_element_editable() -> bool:
    """
    Use the Accessibility API to check whether the currently focused UI element
    accepts text input.  Returns False on any error (safe default → show popup).
    """
    focused = _get_focused_ui_element()
    if focused is None:
        return False

    editable = _ax_attribute(focused, "AXEditable")
    if editable is not None:
        return bool(editable)

    role = _ax_attribute(focused, "AXRole")
    if role:
        editable_roles = {
            "AXTextField", "AXTextArea", "AXSearchField",
            "AXComboBox", "AXIncrementor",
        }
        return str(role) in editable_roles

    return False
