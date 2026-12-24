"""Configuration module for the app."""

import logging
from functools import lru_cache

from foxhole_stockpiles.core.logging import setup_logging
from foxhole_stockpiles.core.settings.app_settings import AppSettings
from foxhole_stockpiles.core.settings.json_settings_source import Utf8JsonConfigSettingsSource

logger = logging.getLogger(__name__)


# The settings chosen for this process, instead of those of the personal file.
_chosen: AppSettings | None = None


@lru_cache
def get_settings() -> AppSettings:
    """Get the settings.

    Returns:
        AppSettings: The settings
    """
    return AppSettings() if _chosen is None else _chosen


def use_settings(settings: AppSettings) -> None:
    """Make some settings the ones of the whole process.

    Args:
        settings (AppSettings): The settings, such as those of a command line option.
    """
    global _chosen
    _chosen = settings
    get_settings.cache_clear()


def reload_settings() -> AppSettings:
    """Reload the settings by clearing the cache.

    Always reconfigures logging to ensure changes take effect.

    Returns:
        AppSettings: Newly loaded settings
    """
    # Clear cache and get new settings
    get_settings.cache_clear()
    new_settings = get_settings()

    # Always reconfigure logging to ensure any changes take effect
    setup_logging(new_settings.logging)

    return new_settings


__all__ = [
    "AppSettings",
    "Utf8JsonConfigSettingsSource",
    "get_settings",
    "reload_settings",
    "use_settings",
]
