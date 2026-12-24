"""Save only the settings the user changed in a window.

``fs`` and ``fs-tools`` share the configuration file and can be open at the same time,
so a window must not write back the rest of what it loaded.
"""

from pydantic import BaseModel

from foxhole_stockpiles.core.settings.app_settings import AppSettings


def merge_changes(loaded: AppSettings, edited: AppSettings, saved: AppSettings) -> AppSettings:
    """Apply the changes made in a window to the settings that are saved now.

    Args:
        loaded (AppSettings): The settings the window was filled with.
        edited (AppSettings): The settings read from the window.
        saved (AppSettings): The settings in the configuration file.

    Returns:
        AppSettings: The saved settings with the values that differ between the other two.
    """
    sections = {}
    for name in AppSettings.model_fields:
        after = getattr(edited, name)
        if not isinstance(after, BaseModel):
            continue
        before = getattr(loaded, name)
        changes = {
            field: getattr(after, field)
            for field in type(after).model_fields
            if getattr(after, field) != getattr(before, field)
        }
        if changes:
            sections[name] = getattr(saved, name).model_copy(update=changes)
    return saved.model_copy(update=sections)


def read_saved() -> AppSettings:
    """Read the settings that are in the configuration file now, not a cached copy.

    Returns:
        AppSettings: The saved settings.
    """
    return AppSettings()
