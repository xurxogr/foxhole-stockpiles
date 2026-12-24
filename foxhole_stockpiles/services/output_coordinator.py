"""Output coordinator for managing multiple output handlers."""

import logging
from collections.abc import Callable
from typing import Any

from foxhole_stockpiles.core.settings.sections.output import (
    ConsoleHandlerSettings,
    DiscordHandlerSettings,
    FileHandlerSettings,
    ImageHandlerSettings,
    OutputHandlerConfig,
    OutputSettings,
    ReturnHandlerSettings,
    SheetsHandlerSettings,
    WebhookHandlerSettings,
)
from foxhole_stockpiles.handlers.base_handler import BaseOutputDestinationHandler
from foxhole_stockpiles.handlers.console import ConsoleOutputHandler
from foxhole_stockpiles.handlers.discord import DiscordOutputHandler
from foxhole_stockpiles.handlers.file import FileOutputHandler
from foxhole_stockpiles.handlers.image import ImageOutputHandler
from foxhole_stockpiles.handlers.response import ReturnOutputHandler
from foxhole_stockpiles.handlers.sheets import SheetsOutputHandler
from foxhole_stockpiles.handlers.webhook import WebhookOutputHandler
from foxhole_stockpiles.models.stockpile import Stockpile
from foxhole_stockpiles.models.stockpile_group import StockpileGroup
from foxhole_stockpiles.services.stockpile_selection.selection import select_for_output

# The response surfaced by the first return/webhook handler: a dict (return /
# sheets), a list of messages (webhook), or None (console / file only).
OutputResponse = dict[str, Any] | list[str] | None

# Called with the name of a handler, why it failed (empty if the response already says it)
# and how many stockpiles it still has to receive.
OnOutputFailure = Callable[[str, str, int], None]


def _sources_of(groups: list[StockpileGroup], undelivered: list[Stockpile]) -> list[Stockpile]:
    """Find the stockpiles of a send behind what a handler did not deliver.

    A merge is not sent again as it is: its stockpiles are, so the next send can
    group them with their newer versions instead of adding them up twice.

    Args:
        groups (list[StockpileGroup]): What the handler received.
        undelivered (list[Stockpile]): The ones it did not deliver.

    Returns:
        list[Stockpile]: The stockpiles of the send they stand for.
    """
    pending = {id(stockpile) for stockpile in undelivered}
    return [
        stockpile for group in groups if id(group.drawn) in pending for stockpile in group.sources
    ]


def _pending_key(stockpile: Stockpile) -> str:
    """Tell apart the stockpiles that wait to be sent again.

    A screenshot does not say where the stockpile is, so the ones of two towns look
    the same: each is kept, as replacing one would lose it.

    Args:
        stockpile (Stockpile): The stockpile, which must be kept while its key is used.

    Returns:
        str: The same key for each version of a stockpile whose place is known.
    """
    if stockpile.hex is None and stockpile.coords is None:
        return f"unplaced:{id(stockpile)}"
    return stockpile.to_key()


class OutputCoordinator:
    """Coordinates output handling by delegating to multiple configured handlers."""

    def __init__(
        self, output_settings: OutputSettings, on_failure: OnOutputFailure | None = None
    ) -> None:
        """Initialize output coordinator with output settings.

        Args:
            output_settings (OutputSettings): Output settings containing handler configurations
            on_failure (OnOutputFailure | None): Called when a handler fails, from the
                thread of ``handle_output``. The failures are always logged.
        """
        self.output_settings = output_settings
        self._on_failure = on_failure
        self.logger = logging.getLogger(__name__)
        # By handler position, then stockpile key: what that handler still has to receive.
        self._undelivered: dict[int, dict[str, Stockpile]] = {}

    def _create_handler(self, handler_config: OutputHandlerConfig) -> BaseOutputDestinationHandler:
        """Create a handler instance from configuration.

        Args:
            handler_config (OutputHandlerConfig): Handler configuration

        Returns:
            BaseOutputDestinationHandler: Handler instance

        Raises:
            ValueError: If handler type is not supported
        """
        handler_settings = handler_config.handler

        match handler_settings:
            case ReturnHandlerSettings():
                return ReturnOutputHandler()
            case FileHandlerSettings():
                return FileOutputHandler(
                    default_file_path=handler_settings.path,
                    format_settings=handler_config.format,
                )
            case WebhookHandlerSettings():
                return WebhookOutputHandler(webhook_settings=handler_settings)
            case ConsoleHandlerSettings():
                return ConsoleOutputHandler()
            case SheetsHandlerSettings():
                return SheetsOutputHandler(sheets_settings=handler_settings)
            case ImageHandlerSettings():
                return ImageOutputHandler(image_settings=handler_settings)
            case DiscordHandlerSettings():
                return DiscordOutputHandler(discord_settings=handler_settings)
            case _:
                raise ValueError(f"Unsupported handler type: {type(handler_settings)}")

    async def handle_output(
        self,
        stockpiles: list[Stockpile],
        **kwargs: Any,
    ) -> OutputResponse:
        """Handle output to all configured handlers.

        Processes all configured handlers in order. The first handler that returns
        a non-None result will have its response passed back to the client.
        Handlers are processed in configuration order, so place the handler whose
        response should be returned first in the list.

        Each handler receives the stockpiles its configuration lets in, grouped as it
        asks. A handler that fails receives that batch again with the next call, while
        the ones that delivered it do not, so a retry cannot duplicate rows in a sheet.

        Args:
            stockpiles (list[Stockpile]): The stockpile data to output
            **kwargs: Additional handler-specific parameters (e.g., token for webhooks)

        Returns:
            dict[str, Any] | list[str] | None: Response data from the first handler
                that returns data (a dict, a list of messages, or None)
        """
        result: dict[str, Any] | list[str] | None = None
        handlers = self.output_settings.handlers

        if not handlers:
            self.logger.warning("No output handlers configured")
            return None

        for position, handler_config in enumerate(handlers):
            batch = self._batch_for(position=position, stockpiles=stockpiles)
            handler_result, undelivered, failure = await self._run_handler(
                handler_config=handler_config, batch=batch, **kwargs
            )
            # First handler that returns data becomes the result of the send
            if handler_result is not None and result is None:
                result = handler_result
                self.logger.debug(
                    "Handler '%s' response will be the result of the send",
                    handler_config.name,
                )
            self._track_delivery(
                position=position, name=handler_config.name, undelivered=undelivered
            )
            if self._on_failure is not None and (failure or undelivered):
                shown = handler_result is not None and handler_result is result
                self._on_failure(handler_config.name, "" if shown else failure, len(undelivered))

        return result

    async def _run_handler(
        self, handler_config: OutputHandlerConfig, batch: list[Stockpile], **kwargs: Any
    ) -> tuple[OutputResponse, list[Stockpile], str]:
        """Give a batch to one handler; its failure must not block the rest.

        Args:
            handler_config (OutputHandlerConfig): The configuration of the handler.
            batch (list[Stockpile]): The stockpiles to give it.
            **kwargs: Additional handler-specific parameters.

        Returns:
            tuple[OutputResponse, list[Stockpile], str]: What the handler returned, the
                stockpiles that did not reach the destination, and why it failed.
        """
        self.logger.debug(
            "Processing handler '%s' (type: %s)",
            handler_config.name,
            handler_config.handler.type,
        )
        result: OutputResponse = None
        try:
            groups = select_for_output(handler_config=handler_config, stockpiles=batch)
            if batch and not groups:
                self.logger.debug("Handler '%s' leaves out the whole batch", handler_config.name)
                return result, [], ""
            handler = self._create_handler(handler_config)
        except Exception as e:  # noqa: BLE001 - one handler's failure must not block the rest
            self.logger.error("Handler '%s' could not be created: %s", handler_config.name, e)
            return result, batch, str(e)

        drawn = [group.drawn for group in groups]
        undelivered = drawn
        failure = ""
        try:
            result = await handler.handle(stockpiles=drawn, **kwargs)
            undelivered = handler.undelivered(drawn)
            failure = handler.failure
        except Exception as e:  # noqa: BLE001 - one handler's failure must not block the rest
            failure = str(e) or type(e).__name__
            self.logger.error("Handler '%s' failed: %s", handler_config.name, e)
        finally:
            await self._close_handler(handler=handler, name=handler_config.name)
        return result, _sources_of(groups=groups, undelivered=undelivered), failure

    def _batch_for(self, position: int, stockpiles: list[Stockpile]) -> list[Stockpile]:
        """Add what a handler still has to receive to a new batch.

        Args:
            position (int): The position of the handler in the configuration.
            stockpiles (list[Stockpile]): The new stockpiles.

        Returns:
            list[Stockpile]: The stockpiles to send, a newer version replacing an
                undelivered one of the same stockpile.
        """
        undelivered = self._undelivered.get(position)
        if not undelivered:
            return stockpiles
        merged = {**undelivered, **{_pending_key(stockpile): stockpile for stockpile in stockpiles}}
        return list(merged.values())

    def _track_delivery(self, position: int, name: str, undelivered: list[Stockpile]) -> None:
        """Remember what a handler failed to deliver, or forget it once it has all arrived.

        Args:
            position (int): The position of the handler in the configuration.
            name (str): Its configured name, for the log.
            undelivered (list[Stockpile]): The stockpiles that did not reach the destination.
        """
        if not undelivered:
            self._undelivered.pop(position, None)
            return
        self._undelivered[position] = {
            _pending_key(stockpile): stockpile for stockpile in undelivered
        }
        self.logger.warning(
            "Handler '%s' did not deliver %d stockpile(s); they go again with the next batch",
            name,
            len(undelivered),
        )

    async def _close_handler(self, handler: BaseOutputDestinationHandler, name: str) -> None:
        """Release a handler's resources without affecting the remaining handlers.

        Args:
            handler (BaseOutputDestinationHandler): The handler to close.
            name (str): Its configured name, for the log.
        """
        try:
            await handler.close()
        except Exception as e:  # noqa: BLE001 - a failed cleanup must not block the rest
            self.logger.warning("Handler '%s' failed to close: %s", name, e)
