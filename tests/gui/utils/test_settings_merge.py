"""Tests for saving only the settings the user changed."""

from pathlib import Path

from foxhole_stockpiles.core.settings.app_settings import AppSettings
from foxhole_stockpiles.core.settings.sections import GUISettings, LoggingSettings, ScannerSettings
from foxhole_stockpiles.gui.utils.settings_merge import merge_changes


def test_what_another_application_saved_meanwhile_is_kept() -> None:
    """Both applications share the file, and each one edits only a part of it."""
    loaded = AppSettings()
    edited = loaded.model_copy(update={"gui": GUISettings(minimize_to_tray=True)})
    saved = loaded.model_copy(
        update={
            "gui": GUISettings(language="es"),
            "scanner": ScannerSettings(database_path=Path("new.h5")),
        }
    )

    merged = merge_changes(loaded=loaded, edited=edited, saved=saved)

    assert merged.gui == GUISettings(minimize_to_tray=True, language="es")
    assert merged.scanner.database_path == Path("new.h5")


def test_the_edit_wins_over_what_was_saved_meanwhile() -> None:
    """The user has just asked for it."""
    loaded = AppSettings()
    edited = loaded.model_copy(update={"logging": LoggingSettings(log_level="DEBUG")})
    saved = loaded.model_copy(update={"logging": LoggingSettings(log_level="ERROR")})

    assert merge_changes(loaded=loaded, edited=edited, saved=saved).logging.log_level == "DEBUG"
