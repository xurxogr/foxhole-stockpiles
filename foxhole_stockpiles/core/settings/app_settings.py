"""Application settings."""

from pathlib import Path
from typing import Any

from pydantic import Field, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from foxhole_stockpiles.core.settings.config_migrator import ConfigMigrator
from foxhole_stockpiles.core.settings.config_path import (
    default_config_path,
    migrate_legacy_config_file,
)
from foxhole_stockpiles.core.settings.json_settings_source import Utf8JsonConfigSettingsSource
from foxhole_stockpiles.core.settings.sections import (
    ClipboardSettings,
    DatabaseBuilderSettings,
    GUISettings,
    LoggingSettings,
    OutputSettings,
    SavProcessingSettings,
    ScannerSettings,
)

_config_path = default_config_path()


class AppSettings(BaseSettings):
    """Application Settings."""

    config_version: int = Field(
        default=ConfigMigrator.CURRENT_VERSION,
        description="Configuration format version for migration purposes",
    )
    logging: LoggingSettings = Field(
        description="Logging settings", default_factory=LoggingSettings
    )
    output: OutputSettings = Field(description="Output settings", default_factory=OutputSettings)
    scanner: ScannerSettings = Field(
        description="Stockpile scanner settings", default_factory=ScannerSettings
    )
    database_builder: DatabaseBuilderSettings = Field(
        description="Database builder settings", default_factory=DatabaseBuilderSettings
    )
    gui: GUISettings = Field(description="GUI settings", default_factory=GUISettings)
    sav_processing: SavProcessingSettings = Field(
        description="SAV file processing settings", default_factory=SavProcessingSettings
    )
    clipboard: ClipboardSettings = Field(
        description="Clipboard processing settings", default_factory=ClipboardSettings
    )
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_prefix="FS_",
        json_file=str(_config_path),
        hide_input_in_errors=True,  # the config holds webhook URLs and tokens
    )

    @classmethod
    def from_file(cls, path: Path) -> "AppSettings":
        """Load the settings of a file, instead of those of the personal one.

        Args:
            path (Path): The JSON configuration file.

        Returns:
            AppSettings: Its settings. Environment variables still override them.
        """

        class _FileSettings(cls):  # type: ignore[valid-type, misc]
            """The settings with another file."""

            model_config = SettingsConfigDict(json_file=str(path))

        settings: AppSettings = _FileSettings()
        return settings

    @model_validator(mode="before")
    @classmethod
    def migrate_config(cls, data: Any) -> Any:
        """Migrate configuration from older versions to current version.

        Args:
            data: Raw configuration data

        Returns:
            Migrated configuration data
        """
        if not isinstance(data, dict):
            return data

        return ConfigMigrator.apply_migrations(data)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Customise settings sources to include JSON config file.

        Args:
            settings_cls: The settings class
            init_settings: Init settings source
            env_settings: Environment settings source
            dotenv_settings: Dotenv settings source
            file_secret_settings: File secret settings source

        Returns:
            tuple: Settings sources in priority order (highest to lowest)
        """
        migrate_legacy_config_file(_config_path)
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            Utf8JsonConfigSettingsSource(settings_cls),
            file_secret_settings,
        )
