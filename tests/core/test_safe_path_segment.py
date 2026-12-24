"""Text from a stockpile ends up in file names, and others can control it."""

import pytest

from foxhole_stockpiles.core.safe_path_segment import safe_path_segment


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Logi", "Logi"),
        ("Склад 1", "Склад 1"),
        ("../../etc/foo", "_.._etc_foo"),
        ("a:b", "a_b"),
        ("..", "_"),
        ("", "_"),
        ("   ", "_"),
        ("nul", "_nul"),
        ("COM1.txt", "_COM1.txt"),
    ],
)
def test_value_becomes_one_safe_path_segment(value: str, expected: str) -> None:
    """Separators, relative segments and reserved names do not survive."""
    assert safe_path_segment(value) == expected


@pytest.mark.parametrize("value", ["A" * 900, "中" * 900, "🚀" * 900, "a." * 450])
def test_long_value_fits_in_a_file_name(value: str) -> None:
    """There is room left for the rest of the name: file systems allow 255 bytes."""
    result = safe_path_segment(value)

    assert value.startswith(result)
    assert 0 < len(result.encode()) <= 120
    assert not result.endswith(".")


def test_value_without_a_file_name_encoding_is_replaced() -> None:
    """Half of a surrogate pair cannot be written to disk."""
    assert safe_path_segment("a\ud800b") == "a_b"
