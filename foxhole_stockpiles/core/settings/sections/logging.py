"""Logging settings."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoggingSettings(BaseModel):
    """Settings for logging."""

    loggers: dict[str, str] = Field(description="Loggers and their levels", default_factory=dict)
    log_level: str = Field(description="Logging level", default="INFO")
    log_format: str = Field(
        description="Logging format",
        default="[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
    )
    date_format: str = Field(description="Logging date format", default="%Y-%m-%d %H:%M:%S")
    rotate_logs: bool = Field(description="Rotate logs daily", default=False)
    log_file: str | None = Field(description="Log file to write to", default=None)

    @field_validator("log_level")
    @classmethod
    def _uppercase_level(cls, value: str) -> str:
        """Accept a level in lowercase.

        Args:
            value (str): The level.

        Returns:
            str: The level as the logging library names it.
        """
        return value.strip().upper()

    @field_validator("loggers")
    @classmethod
    def _uppercase_levels(cls, value: dict[str, str]) -> dict[str, str]:
        """Accept the levels of the loggers in lowercase.

        Args:
            value (dict[str, str]): The level of each logger.

        Returns:
            dict[str, str]: The levels as the logging library names them.
        """
        return {name: level.strip().upper() for name, level in value.items()}

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "loggers": {"foxhole_stockpiles": "DEBUG", "httpx": "WARNING"},
                "log_level": "INFO",
                "log_format": "[%(asctime)s] %(levelname)s [%(name)s] %(message)s",
                "date_format": "%Y-%m-%d %H:%M:%S",
                "rotate_logs": False,
                "log_file": None,
            }
        },
    )
