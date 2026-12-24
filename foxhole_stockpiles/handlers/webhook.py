"""Webhook output handler - sends data to webhook endpoint."""

import logging
from typing import Any, Final

from foxhole_stockpiles.connectors.webhook import WebhookConnector
from foxhole_stockpiles.core.settings.sections.output import WebhookHandlerSettings
from foxhole_stockpiles.handlers.base_handler import BaseOutputDestinationHandler
from foxhole_stockpiles.handlers.stockpile_json import stockpiles_to_json_payload
from foxhole_stockpiles.models.stockpile import Stockpile

_MAX_LOGGED_RESPONSE_CHARS: Final[int] = 200


class WebhookOutputHandler(BaseOutputDestinationHandler):
    """Handles sending stockpile data to webhook endpoints.

    A batch whose data the endpoint refuses is sent again one by one, to deliver the
    stockpiles it accepts. The refused ones are reported and forgotten, as the endpoint
    would refuse them forever.
    """

    def __init__(self, webhook_settings: WebhookHandlerSettings) -> None:
        """Initialize webhook output handler.

        Args:
            webhook_settings (WebhookHandlerSettings): Webhook configuration settings
        """
        self.logger = logging.getLogger(__name__)
        self._url = webhook_settings.url
        self._webhook_connector = WebhookConnector(webhook_settings)
        self._undelivered: list[Stockpile] = []

    async def handle(self, stockpiles: list[Stockpile], **kwargs: Any) -> list[str]:
        """Send stockpile data to webhook endpoint.

        Args:
            stockpiles (list[Stockpile]): The stockpile data to send
            **kwargs: Additional parameters:
                - token (str | None): Optional auth token to override configured token

        Returns:
            list[str]: The webhook response message(s).
        """
        self._undelivered = []
        self.failure = ""
        if not self._url:
            return ["URL not configured"]

        token = kwargs.get("token")
        response = await self._send(stockpiles=stockpiles, token=token)
        if self._webhook_connector.refused and len(stockpiles) > 1:
            response = await self._send_one_by_one(stockpiles=stockpiles, token=token)
        self.delivered = not self._undelivered
        truncated = [msg[:_MAX_LOGGED_RESPONSE_CHARS] for msg in response]
        self.logger.debug("Webhook response: %s", truncated)
        return response

    def undelivered(self, batch: list[Stockpile]) -> list[Stockpile]:
        """Tell which stockpiles did not reach the endpoint and may still do.

        Args:
            batch (list[Stockpile]): What ``handle`` received.

        Returns:
            list[Stockpile]: The ones to send again with the next batch.
        """
        return self._undelivered

    async def _send(self, stockpiles: list[Stockpile], token: str | None) -> list[str]:
        """Send some stockpiles in one request.

        Args:
            stockpiles (list[Stockpile]): The stockpiles.
            token (str | None): The token that overrides the configured one.

        Returns:
            list[str]: The response message(s).
        """
        response = await self._webhook_connector.send_stockpile(
            payload=stockpiles_to_json_payload(stockpiles), token=token
        )
        if self._webhook_connector.refused:
            self.failure = "; ".join(response)
            self.logger.error(
                "The webhook refused %d stockpile(s): %s", len(stockpiles), "; ".join(response)
            )
        elif not self._webhook_connector.delivered:
            self.failure = "; ".join(response)
            self._undelivered = [*self._undelivered, *stockpiles]
        return response

    async def _send_one_by_one(self, stockpiles: list[Stockpile], token: str | None) -> list[str]:
        """Send each stockpile of a refused batch in its own request.

        Args:
            stockpiles (list[Stockpile]): The stockpiles.
            token (str | None): The token that overrides the configured one.

        Returns:
            list[str]: The response message(s), with the name of each refused stockpile.
        """
        messages: list[str] = []
        for stockpile in stockpiles:
            response = await self._send(stockpiles=[stockpile], token=token)
            prefix = f"{stockpile.name}: " if self._webhook_connector.refused else ""
            messages = [*messages, *(f"{prefix}{message}" for message in response)]
        return messages

    async def close(self) -> None:
        """Close the HTTP client of the connector."""
        await self._webhook_connector.close()
