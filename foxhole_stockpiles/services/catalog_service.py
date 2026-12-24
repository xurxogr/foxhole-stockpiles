"""Catalog service for loading and querying item catalog data."""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

from pydantic import BaseModel

from foxhole_stockpiles.core.settings import get_settings

logger = logging.getLogger(__name__)

# Unreal writes enum values as "EItemCategory::SmallArms".
_ENUM_SEPARATOR = "::"
_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _read_category(item: dict[str, Any]) -> str | None:
    """Read the label an item is grouped under.

    Args:
        item (dict[str, Any]): One catalog entry.

    Returns:
        str | None: The item category in readable words, the stockpile category of
            what has none (vehicles and structures), or None in an older catalog.
    """
    item_category = item.get("ItemCategory")
    if isinstance(item_category, str) and item_category:
        return _WORD_BOUNDARY.sub(" ", item_category.rsplit(_ENUM_SEPARATOR, maxsplit=1)[-1])
    stockpile_category = item.get("StockpileCategory")
    return stockpile_category if isinstance(stockpile_category, str) else None


def _read_names(item: dict[str, Any]) -> dict[str, str]:
    """Read the name of an item in each language the game has it.

    Args:
        item (dict[str, Any]): One catalog entry.

    Returns:
        dict[str, str]: The name by language code, without the unusable ones.
    """
    names = item.get("DisplayNameLocales")
    if not isinstance(names, dict):
        return {}
    return {language: name for language, name in names.items() if isinstance(name, str) and name}


class CatalogEntry(BaseModel):
    """Catalog entry with item code, display names and category."""

    code: str
    display_name: str
    category: str | None = None
    names: dict[str, str] = {}


class CatalogService:
    """Service for loading and querying item catalog data.

    Provides lookups from a code to its display name and category.
    """

    def __init__(self, catalog_path: Path | None = None) -> None:
        """Initialize the catalog service.

        Args:
            catalog_path: Path to the catalog.json file. If None, lookups will return codes.
        """
        self._catalog_path = catalog_path
        self._catalog: dict[str, CatalogEntry] = {}
        self._loaded = False
        self._lock = Lock()

    def _load(self) -> None:
        """Load the catalog on first access. Other threads wait until it is complete."""
        with self._lock:
            if not self._loaded:
                self._read_catalog()
                self._loaded = True

    def _read_catalog(self) -> None:
        """Read the catalog file, leaving the catalog empty if it cannot be read."""
        if not self._catalog_path:
            logger.debug("No catalog path configured, display names will use codes")
            return

        if not self._catalog_path.exists():
            logger.warning("Catalog file not found at %s", self._catalog_path)
            return

        try:
            with self._catalog_path.open(encoding="utf-8") as f:
                catalog_data = json.load(f)

            for item in catalog_data:
                code = item.get("CodeName")
                display_name = item.get("DisplayName") or code
                if code:
                    self._catalog[code] = CatalogEntry(
                        code=code,
                        display_name=display_name,
                        category=_read_category(item),
                        names=_read_names(item),
                    )

            logger.info("Loaded %d items from catalog", len(self._catalog))

        except json.JSONDecodeError as e:
            logger.error("Failed to parse catalog file %s: %s", self._catalog_path, e)
        except Exception as e:  # noqa: BLE001 - keep the app usable with an empty catalog
            logger.error("Failed to load catalog: %s", e)

    def get_display_name(self, code: str, language: str | None = None) -> str:
        """Get display name for an item code.

        Args:
            code (str): The item code to look up.
            language (str | None): The language of the name. The game does not translate
                every item, so the default name is used when it has none.

        Returns:
            str: The display name if found, otherwise the code itself.
        """
        self._load()
        entry = self._catalog.get(code)
        if entry is None:
            return code
        return entry.names.get(language or "", entry.display_name)

    def get_category(self, code: str) -> str | None:
        """Get the category an item is grouped under.

        Args:
            code (str): The item code to look up.

        Returns:
            str | None: The category, or None if the catalog has none for that code.
        """
        self._load()
        entry = self._catalog.get(code)
        return entry.category if entry else None


@lru_cache(maxsize=1)
def _get_service(catalog_path: Path | None, modified_ns: int | None) -> CatalogService:
    """Get the service of a version of the catalog file.

    Args:
        catalog_path (Path | None): The catalog file.
        modified_ns (int | None): When it was modified, so that a new one is read.

    Returns:
        CatalogService: Its service.
    """
    return CatalogService(catalog_path=catalog_path)


def get_catalog_service() -> CatalogService:
    """Get the service of the configured catalog, shared by the whole process.

    Returns:
        CatalogService: The service, which follows the changes of the settings and
            of the file.
    """
    catalog_path = get_settings().database_builder.catalog_file
    try:
        modified_ns = catalog_path.stat().st_mtime_ns if catalog_path else None
    except OSError:
        modified_ns = None
    return _get_service(catalog_path=catalog_path, modified_ns=modified_ns)
