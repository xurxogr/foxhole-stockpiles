"""Turn text others can control into a safe file or directory name."""

import re
from typing import Final

# Path separators, control characters, what else Windows refuses in a name and halves of
# surrogate pairs, which have no encoding.
_UNSAFE_PATH_CHARS = re.compile(r'[\\/<>:"|?*\x00-\x1f\ud800-\udfff]')
# Windows device names, reserved with or without an extension.
_RESERVED_NAME = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.IGNORECASE)
# File systems allow 255 bytes: this leaves room for the rest of the name.
_MAX_BYTES: Final[int] = 120


def safe_path_segment(value: str) -> str:
    """Make a value safe to use as one segment of a path.

    Stockpile names, hexes and types originate from OCR-read in-game text, `.sav` data
    or the clipboard, which others can control. Without this, a stockpile named e.g.
    ".." or "../../etc/foo" could escape the configured directory, and "a:b" would
    write to an NTFS alternate data stream. A name longer than the file system allows
    could never be written, so it is cut.

    Args:
        value (str): The raw value.

    Returns:
        str: A non-empty value that is neither a relative segment nor a reserved
            name. Letters of any alphabet are kept.
    """
    cleaned = _UNSAFE_PATH_CHARS.sub("_", value).strip(" .")
    # Ignoring errors drops the character that the cut left incomplete.
    cleaned = cleaned.encode()[:_MAX_BYTES].decode(errors="ignore").rstrip(" .")
    if not cleaned:
        return "_"
    if _RESERVED_NAME.match(cleaned):
        return f"_{cleaned}"
    return cleaned
