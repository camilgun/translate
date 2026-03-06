"""
System-level text operations:
  - get_selected_text(): simulate Cmd+C to capture selected text from any app
  - paste_text(): set clipboard then simulate Cmd+V
  - is_focused_element_editable(): check via Accessibility API
"""

from __future__ import annotations

import time

# Virtual key codes (macOS HID)
_C_KEYCODE = 8   # 'C'
_V_KEYCODE = 9   # 'V'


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
    Capture currently selected text from any app via Cmd+C simulation.

    Returns (selected_text, original_clipboard).
    selected_text is None if nothing was selected or clipboard didn't change.
    """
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
    try:
        import ApplicationServices as AS
        system = AS.AXUIElementCreateSystemWide()

        err, focused = AS.AXUIElementCopyAttributeValue(
            system, "AXFocusedUIElement", None)
        if err or focused is None:
            return False

        # Check AXEditable attribute
        err2, editable = AS.AXUIElementCopyAttributeValue(
            focused, "AXEditable", None)
        if not err2 and editable is not None:
            return bool(editable)

        # Fallback: check role
        err3, role = AS.AXUIElementCopyAttributeValue(
            focused, "AXRole", None)
        if not err3 and role:
            editable_roles = {
                "AXTextField", "AXTextArea", "AXSearchField",
                "AXComboBox", "AXIncrementor",
            }
            return str(role) in editable_roles

        return False
    except Exception:
        return False
