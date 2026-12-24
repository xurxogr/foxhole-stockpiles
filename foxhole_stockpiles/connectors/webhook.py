"""Webhook connector."""

import functools
import logging
from asyncio import sleep
from collections.abc import Callable
from typing import Any, Final, TypeVar
from urllib.parse import urlsplit

import httpx
from httpx import AsyncClient, ConnectTimeout

from foxhole_stockpiles.core.settings.sections.output import WebhookHandlerSettings
from foxhole_stockpiles.enums.auth_type import AuthType

F = TypeVar("F", bound=Callable[..., Any])

# Longest part of a non-JSON answer passed on to the user interface.
MAX_ERROR_BODY_CHARS: Final[int] = 500

# What a server answers when it will never accept the data: malformed, too large, invalid.
_REFUSED_STATUSES: Final[frozenset[int]] = frozenset({400, 413, 422})

_LOOPBACK_HOSTS: Final[frozenset[str]] = frozenset({"localhost", "127.0.0.1", "::1"})


def async_retry_on_connect_timeout(max_retries: int = 3, delay: int = 1) -> Callable[[F], F]:
    """Retry a function if a ConnectTimeout exception is raised.

    This decorator will automatically retry the decorated function if it raises
    a ConnectTimeout exception, with a maximum number of retries and a specified
    delay between retries.

    Args:
        max_retries (int): Maximum number of retries. Default is 3
        delay (int): Delay between retries. Default is 1

    Returns:
        Callable[[F], F]: Decorated function

    Raises:
        ValueError: If max_retries is not a positive integer
        TypeError: If delay is not an integer
    """
    if max_retries <= 0:
        raise ValueError("max_retries must be a positive integer.")

    def decorator(func: F) -> F:
        """Decorator function to retry the decorated function.

        Args:
            func (F): Function to decorate

        Returns:
            F: Decorated function
        """

        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            """Wrapper function to retry the decorated function.

            Args:
                *args: Positional arguments
                **kwargs: Keyword arguments

            Returns:
                Any: Result of the decorated function
            """
            retries = 0
            while True:
                try:
                    return await func(*args, **kwargs)
                except ConnectTimeout as e:
                    retries += 1
                    if retries == max_retries:
                        raise e

                    logger = logging.getLogger(__name__)
                    logger.info(
                        "ConnectTimeout occurred. Retrying (%d/%d)...", retries, max_retries
                    )
                    await sleep(delay)

        return wrapper  # type: ignore[return-value]

    return decorator


class WebhookConnector:
    """Webhook connector class."""

    DEFAULT_MESSAGE_EMPTY: Final[str] = "FS: Stockpile is Empty"
    DEFAULT_MESSAGE_NO_URL: Final[str] = "FS: Webhook URL is not set"
    DEFAULT_ERROR_PREFIX: Final[str] = "FS: Error sending stockpile to the webhook"
    MESSAGE_ILLEGAL_CREDENTIALS: Final[str] = (
        "FS: The webhook token or header name has characters that cannot be sent"
    )

    def __init__(self, output_settings: WebhookHandlerSettings) -> None:
        """Initialize the WebhookConnector.

        Args:
            output_settings (WebhookHandlerSettings): Webhook configuration
        """
        self._output_settings = output_settings
        self._logger = logging.getLogger(__name__)
        self._client = AsyncClient(timeout=30.0)
        # False after a send whose data did not reach the endpoint.
        self.delivered = True
        # True after a send that the endpoint refused because of its data.
        self.refused = False
        self._warn_if_token_unencrypted()

    def _warn_if_token_unencrypted(self) -> None:
        """Warn when the auth token would travel over plain HTTP to another machine.

        This is not rejected because a webhook on a trusted local network is a valid
        setup, and refusing it would invalidate the whole saved configuration.
        """
        settings = self._output_settings
        if not settings.url or settings.auth_type is None or not settings.token:
            return
        parts = urlsplit(settings.url)
        if parts.scheme.lower() == "http" and parts.hostname not in _LOOPBACK_HOSTS:
            self._logger.warning(
                "The webhook token for %s is sent unencrypted over HTTP; use HTTPS",
                parts.hostname,
            )

    def _build_auth_headers(self, token: str | None = None) -> dict[str, str]:
        """Build authentication headers based on configured auth method.

        Args:
            token (str | None): Optional token to override the configured webhook token

        Returns:
            dict[str, str]: Headers dictionary with appropriate authentication credentials
        """
        headers: dict[str, str] = {}

        auth_type = self._output_settings.auth_type

        if token and auth_type not in (AuthType.BASIC, AuthType.BEARER):
            self._logger.warning(
                "The override token is ignored: it only applies to basic and bearer auth"
            )

        if auth_type is None:
            return headers

        match auth_type:
            case AuthType.BASIC:
                token_to_use = token or self._output_settings.token
                if token_to_use:
                    headers["Authorization"] = f"Basic {token_to_use}"
            case AuthType.BEARER:
                token_to_use = token or self._output_settings.token
                if token_to_use:
                    headers["Authorization"] = f"Bearer {token_to_use}"
            case AuthType.HEADER:
                # The configured token is placed verbatim in a user-chosen header.
                if self._output_settings.auth_header and self._output_settings.token:
                    headers[self._output_settings.auth_header] = self._output_settings.token

        return headers

    @staticmethod
    def _extract_response_messages(res_data: Any) -> list[str]:
        """Extract the human-readable message(s) from a webhook JSON response.

        The endpoint may answer with a single object or a list of them (e.g. one
        entry per stockpile). Each entry yields its ``error`` field when present,
        otherwise its ``message`` field; an entry with neither yields its raw
        stringified form so no information is lost.

        Args:
            res_data (Any): The decoded JSON response (dict, list, or other).

        Returns:
            list[str]: One message per response entry — a dict yields a
                single-element list; a list yields one entry per item.
        """
        items = res_data if isinstance(res_data, list) else [res_data]
        messages: list[str] = []
        for item in items:
            if isinstance(item, dict):
                value = item.get("error", item.get("message"))
                messages.append(str(value) if value is not None else str(item))
            else:
                messages.append(str(item))
        return messages

    @async_retry_on_connect_timeout(max_retries=3, delay=2)
    async def send_stockpile(self, payload: dict[str, Any], token: str | None = None) -> list[str]:
        """Send stockpile data to the configured webhook endpoint.

        Args:
            payload (dict[str, Any]): Stockpile data dictionary to send to the webhook
            token (str | None): Optional token to override the configured webhook token

        Returns:
            list[str]: The webhook response message(s), or a single-element list
                describing why nothing was sent (empty payload, missing URL, or an
                HTTP/transport error).

        Raises:
            ConnectTimeout: If the connection times out after maximum retry attempts
        """
        if not payload:
            return [self.DEFAULT_MESSAGE_EMPTY]

        if not self._output_settings.url:
            self._logger.info("Webhook URL is not configured")
            return [self.DEFAULT_MESSAGE_NO_URL]

        headers = self._build_auth_headers(token)
        return_data: list[str] = []
        self.delivered = True
        self.refused = False

        try:
            response = await self._client.post(
                url=self._output_settings.url, json=payload, headers=headers
            )

            try:
                response.raise_for_status()
                res_data = response.json()
                return_data = self._extract_response_messages(res_data)
            except httpx.HTTPStatusError as e:
                self.delivered = False
                self.refused = e.response.status_code in _REFUSED_STATUSES
                return [f"HTTP {e.response.status_code} error from server"]
            except ValueError:
                return [f"HTTP {response.status_code}: {response.text[:MAX_ERROR_BODY_CHARS]}"]
        except ConnectTimeout:
            raise
        except (httpx.LocalProtocolError, UnicodeEncodeError):
            # The text of these errors can quote the header value, which holds the token.
            self.delivered = False
            self._logger.error(self.MESSAGE_ILLEGAL_CREDENTIALS)
            return_data = [self.MESSAGE_ILLEGAL_CREDENTIALS]
        except Exception as e:  # noqa: BLE001 - report any send failure back as a response message
            self.delivered = False
            error_message = f"{self.DEFAULT_ERROR_PREFIX}: ({type(e).__name__}, {str(e)})"
            self._logger.error(error_message)
            return_data = [error_message]

        return return_data

    async def close(self) -> None:
        """Close the persistent HTTP client.

        This should be called when the connector is no longer needed to free resources.
        """
        if not self._client.is_closed:
            await self._client.aclose()
