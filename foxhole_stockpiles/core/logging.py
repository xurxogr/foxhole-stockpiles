"""Logging configuration for Foxhole Stockpiles."""

import logging
import sys
from pathlib import Path
from typing import Final, Protocol

from foxhole_stockpiles.core.private_file_handler import PrivateFileHandler
from foxhole_stockpiles.core.private_rotating_file_handler import PrivateRotatingFileHandler

logger = logging.getLogger(__name__)

# Handler names used to identify handlers and avoid duplicates
QT_GUI_HANDLER_NAME = "foxhole_qt_gui_handler"
APP_STREAM_HANDLER_NAME = "foxhole_app_stream_handler"
APP_FILE_HANDLER_NAME = "foxhole_app_file_handler"

_DEFAULT_FORMAT: Final[str] = "[%(asctime)s] %(levelname)s [%(name)s] %(message)s"

# httpx logs every request URL at INFO, and a webhook URL can be a credential
# (Discord's holds its token), so it only logs problems unless configured otherwise.
# The OAuth libraries log whole token responses at DEBUG, refresh token included.
_QUIET_LOGGERS: Final[dict[str, int]] = {
    "httpx": logging.WARNING,
    "oauthlib": logging.WARNING,
    "requests_oauthlib": logging.WARNING,
}


class LoggingConfig(Protocol):
    """The logging options ``setup_logging`` reads."""

    loggers: dict[str, str]
    log_level: str
    log_format: str
    date_format: str
    rotate_logs: bool
    log_file: str | None


def _get_handler_by_name(logger: logging.Logger, name: str) -> logging.Handler | None:
    """Get a handler by name from a logger.

    Args:
        logger: Logger to search
        name: Handler name to find

    Returns:
        Handler if found, None otherwise
    """
    for handler in logger.handlers:
        if getattr(handler, "name", None) == name:
            return handler
    return None


def _remove_handler_by_name(logger: logging.Logger, name: str) -> None:
    """Remove a handler by name from a logger.

    Args:
        logger: Logger to remove from
        name: Handler name to remove
    """
    handler = _get_handler_by_name(logger, name)
    if handler:
        logger.removeHandler(handler)
        handler.close()


def _to_level(name: str) -> int:
    """Read a level, which the user can write by hand.

    Args:
        name (str): The name of the level.

    Returns:
        int: The level, or INFO if there is none with that name.
    """
    return logging.getLevelNamesMapping().get(name.strip().upper(), logging.INFO)


def _build_formatter(log_format: str, date_format: str) -> logging.Formatter:
    """Build the format of the lines, checking that it can write one.

    Args:
        log_format (str): The configured format.
        date_format (str): The format of the dates.

    Returns:
        logging.Formatter: The configured format, or the default one if it is not valid.
    """
    sample = logging.LogRecord("", logging.INFO, "", 0, "", None, None)
    try:
        formatter = logging.Formatter(fmt=log_format, datefmt=date_format)
        formatter.format(sample)
    except (ValueError, KeyError, TypeError):
        return logging.Formatter(fmt=_DEFAULT_FORMAT)
    return formatter


def _build_handler(log_file: str | None, rotate: bool) -> logging.Handler:
    """Build the handler that writes the log.

    Args:
        log_file (str | None): The file, or None for the console.
        rotate (bool): Whether to start a new file each day.

    Returns:
        logging.Handler: The handler.

    Raises:
        OSError: If the file cannot be written.
    """
    if not log_file:
        console = logging.StreamHandler(sys.stdout)
        console.set_name(APP_STREAM_HANDLER_NAME)
        return console

    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    handler: logging.Handler
    if rotate:
        handler = PrivateRotatingFileHandler(filename=path, when="midnight", encoding="utf-8")
    else:
        handler = PrivateFileHandler(path, encoding="utf-8")
    handler.set_name(APP_FILE_HANDLER_NAME)
    return handler


def setup_logging(settings: LoggingConfig) -> None:
    """Setup logging configuration for the application.

    What is not valid is reported in the log and replaced by its default: the
    application must start, and be able to show the configuration, without it.

    Args:
        settings (LoggingConfig): Logging settings to configure logging.

    Note:
        This function manages handlers by name to avoid duplicates and preserve
        existing handlers (like the Qt GUI handler). It does NOT use force=True
        to avoid removing handlers added by other parts of the application.

        Handler level is set to the minimum of all configured levels so that
        child loggers with lower levels than root can still output messages.
    """
    root_logger = logging.getLogger()
    root_level = _to_level(settings.log_level)
    levels = {name: _to_level(level) for name, level in settings.loggers.items()}
    # Handlers must accept the messages of the loggers with lower levels than root.
    min_level = min([root_level, *levels.values()])
    root_logger.setLevel(root_level)

    # Remove any existing app handlers (we'll recreate them with new settings)
    _remove_handler_by_name(root_logger, APP_STREAM_HANDLER_NAME)
    _remove_handler_by_name(root_logger, APP_FILE_HANDLER_NAME)

    problem: OSError | None = None
    try:
        handler = _build_handler(log_file=settings.log_file, rotate=settings.rotate_logs)
    except OSError as e:
        problem = e
        handler = _build_handler(log_file=None, rotate=False)
    formatter = _build_formatter(log_format=settings.log_format, date_format=settings.date_format)
    handler.setFormatter(formatter)
    handler.setLevel(min_level)
    root_logger.addHandler(handler)

    # Update Qt GUI handler level if present
    qt_handler = _get_handler_by_name(root_logger, QT_GUI_HANDLER_NAME)
    if qt_handler:
        qt_handler.setLevel(min_level)

    for logger_name, quiet_level in _QUIET_LOGGERS.items():
        logging.getLogger(logger_name).setLevel(quiet_level)

    # Configure individual logger levels from settings
    for logger_name, level in levels.items():
        logging.getLogger(logger_name).setLevel(level)

    if problem is not None:
        logger.warning("Could not write the log to %s: %s", settings.log_file, problem)
