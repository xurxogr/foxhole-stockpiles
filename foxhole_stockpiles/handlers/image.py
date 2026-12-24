"""Image output handler - saves stockpiles as PNG files."""

import asyncio
import logging
from pathlib import Path
from typing import Any, Final

from foxhole_stockpiles.core.settings.sections.output.image_handler import ImageHandlerSettings
from foxhole_stockpiles.handlers.base_handler import BaseOutputDestinationHandler
from foxhole_stockpiles.handlers.path_template import fill_path_template, with_extension
from foxhole_stockpiles.models.stockpile import Stockpile
from foxhole_stockpiles.services.stockpile_image.rendering import render_stockpile

_EXTENSION: Final[str] = ".png"

logger = logging.getLogger(__name__)


def _free_path(path: Path, taken: set[Path]) -> Path:
    """Find a path no other image of the batch has.

    Args:
        path (Path): The path the template gives.
        taken (set[Path]): The paths already used.

    Returns:
        Path: The same path, or with a number before its extension.
    """
    candidate = path
    number = 1
    while candidate in taken:
        number += 1
        candidate = path.with_name(f"{path.stem}_{number}{path.suffix}")
    return candidate


class ImageOutputHandler(BaseOutputDestinationHandler):
    """Saves each stockpile as one PNG per page.

    One that cannot be saved does not hold back the rest, and only that one is saved
    again with the next batch.
    """

    def __init__(self, image_settings: ImageHandlerSettings) -> None:
        """Initialize the handler.

        Args:
            image_settings (ImageHandlerSettings): Where and how to save the images.
        """
        self._settings = image_settings
        self._undelivered: list[Stockpile] = []

    async def handle(self, stockpiles: list[Stockpile], **kwargs: Any) -> None:
        """Save the images of some stockpiles.

        Args:
            stockpiles (list[Stockpile]): The stockpiles.
            **kwargs: Not used by this handler.
        """
        self._undelivered = []
        if not stockpiles:
            logger.warning("No stockpiles to draw, skipping image output")
            return
        self._undelivered = await asyncio.to_thread(self._save_all, stockpiles)

    def undelivered(self, batch: list[Stockpile]) -> list[Stockpile]:
        """Tell which stockpiles were not saved.

        Args:
            batch (list[Stockpile]): What ``handle`` received.

        Returns:
            list[Stockpile]: The ones to save again with the next batch.
        """
        return self._undelivered

    def _save_all(self, stockpiles: list[Stockpile]) -> list[Stockpile]:
        """Draw and write the images, outside the event loop.

        Args:
            stockpiles (list[Stockpile]): The stockpiles.

        Returns:
            list[Stockpile]: The ones that could not be saved.
        """
        failed: list[Stockpile] = []
        template = with_extension(path=self._settings.path, extension=_EXTENSION)
        taken: set[Path] = set()
        for stockpile in stockpiles:
            try:
                taken = taken | self._save(stockpile=stockpile, template=template, taken=taken)
            except Exception as e:  # noqa: BLE001 - one failure must not hold back the rest
                logger.error("Could not save the image of %r: %s", stockpile.name, e)
                failed = [*failed, stockpile]
        return failed

    def _save(self, stockpile: Stockpile, template: str, taken: set[Path]) -> set[Path]:
        """Draw and write the pages of one stockpile.

        Args:
            stockpile (Stockpile): The stockpile.
            template (str): The path, with its placeholders.
            taken (set[Path]): The paths of the images already saved in this batch.

        Returns:
            set[Path]: The paths of its images.
        """
        saved: set[Path] = set()
        filled = Path(fill_path_template(template=template, stockpiles=[stockpile]))
        for page in render_stockpile(settings=self._settings, stockpile=stockpile):
            path = _free_path(path=filled, taken=taken | saved)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(page)
            saved.add(path)
            logger.debug("Image saved to: %s", path)
        return saved
