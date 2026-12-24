"""Pure settings-availability checks shared by the capture panel's controls."""

from foxhole_stockpiles.core.settings.app_settings import AppSettings
from foxhole_stockpiles.core.utils import auto_detect_savefile


def catalog_available(settings: AppSettings) -> bool:
    """Return whether a usable item catalog file is configured.

    Args:
        settings (AppSettings): The settings to read the catalog path from.

    Returns:
        bool: True if a catalog file is configured and exists.
    """
    catalog_path = settings.database_builder.catalog_file
    return bool(catalog_path and catalog_path.exists())


def sav_file_available(settings: AppSettings) -> bool:
    """Return whether a .sav file is configured-and-exists or auto-detectable.

    Args:
        settings (AppSettings): The settings to read the .sav path from.

    Returns:
        bool: True if a usable .sav file path is available.
    """
    path = settings.sav_processing.sav_file_path or auto_detect_savefile()
    return bool(path and path.exists())


def database_available(settings: AppSettings) -> bool:
    """Return whether a usable template database is configured.

    Args:
        settings (AppSettings): The settings to read the database path from.

    Returns:
        bool: True if a database is configured and exists.
    """
    path = settings.scanner.database_path
    return bool(path and path.exists())


def capture_fingerprint(settings: AppSettings) -> tuple[object, ...]:
    """Identify what the input methods and the outputs were set up with.

    Args:
        settings (AppSettings): The settings.

    Returns:
        tuple[object, ...]: A value that changes with the settings they use, or when the
            database or the catalog is replaced.
    """
    files = (settings.scanner.database_path, settings.database_builder.catalog_file)
    written = tuple(path.stat().st_mtime_ns if path and path.exists() else None for path in files)
    return (settings.model_dump_json(exclude={"config_version", "gui", "logging"}), *written)
