"""Typographic quotes of the names of the game."""

from typing import Final

_ASCII_QUOTES: Final[dict[int, str]] = str.maketrans(
    {**dict.fromkeys("‘’‚‛′´`", "'"), **dict.fromkeys("“”„″", '"')}
)


def fold_quotes(text: str) -> str:
    """Write a name with plain quotes, so that it compares equal in any form.

    Args:
        text (str): A name, from the game or from the catalog.

    Returns:
        str: The name with ASCII quotes and apostrophes.
    """
    return text.translate(_ASCII_QUOTES)
