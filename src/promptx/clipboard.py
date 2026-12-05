"""Copy text to the system clipboard, with fallbacks."""

from __future__ import annotations

import base64
import sys


def copy(text: str) -> str:
    """Copy ``text``. Returns a short description of the method used.

    Raises RuntimeError if nothing worked.
    """
    try:
        import pyperclip

        pyperclip.copy(text)
        return "clipboard"
    except Exception as exc:  # pyperclip raises its own exception types per platform
        pyperclip_error = exc

    # OSC 52: most modern terminals (iTerm2, kitty, WezTerm, Windows Terminal,
    # tmux with set-clipboard on) copy this escape sequence, even over SSH.
    if sys.stdout.isatty():
        payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
        sys.stdout.write(f"\033]52;c;{payload}\a")
        sys.stdout.flush()
        return "terminal (OSC 52; if nothing was copied, install xclip, xsel or wl-clipboard)"

    raise RuntimeError(f"could not copy to clipboard: {pyperclip_error}")
