"""Catalog builder window for building item catalog from PAK files."""

import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from foxhole_stockpiles.core.settings import get_settings
from foxhole_stockpiles.core.settings.app_settings import AppSettings
from foxhole_stockpiles.i18n import on_language_changed, t
from fs_tools.core.pak_directory import default_pak_directory
from fs_tools.gui.utils.catalog_builder_worker import CatalogBuilderWorker
from fs_tools.gui.windows.process_log_window import ProcessLogWindow

logger = logging.getLogger(__name__)


class CatalogBuilderWindow(ProcessLogWindow):
    """Window for building item catalog from PAK files."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the catalog builder window.

        Args:
            parent (QWidget | None): Parent widget. Defaults to None.
        """
        # The launcher only enables this window once it is configured, so the
        # full UI is always built.
        super().__init__(settings=get_settings(), log_module="catalog_builder", parent=parent)
        self.build_worker: CatalogBuilderWorker | None = None
        self.pak_file: str | None = None
        self._cancelled = False

        self.init_ui()

    def init_ui(self) -> None:
        """Initialize the user interface."""
        self.setGeometry(100, 100, 800, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)

        # PAK File Section
        self.pak_group = QGroupBox()
        pak_layout = QVBoxLayout()
        self.pak_group.setLayout(pak_layout)

        # Info text
        self.pak_info = QLabel()
        self.pak_info.setWordWrap(True)
        pak_layout.addWidget(self.pak_info)

        # PAK file path display
        pak_path_layout = QHBoxLayout()
        self.pak_display = QLineEdit()
        self.pak_display.setReadOnly(True)
        pak_path_layout.addWidget(self.pak_display)

        self.pak_browse_button = QPushButton()
        self.pak_browse_button.clicked.connect(self.select_pak_file)
        pak_path_layout.addWidget(self.pak_browse_button)

        pak_layout.addLayout(pak_path_layout)
        layout.addWidget(self.pak_group)

        # Output Section
        self.output_group = QGroupBox()
        output_layout = QVBoxLayout()
        self.output_group.setLayout(output_layout)

        # Output path
        output_path_layout = QHBoxLayout()
        self.catalog_file_label = QLabel()
        output_path_layout.addWidget(self.catalog_file_label)
        self.output_path_input = QLineEdit()
        self.output_path_input.setText("catalog.json")
        output_path_layout.addWidget(self.output_path_input)

        self.output_browse_button = QPushButton()
        self.output_browse_button.clicked.connect(self.select_output_path)
        output_path_layout.addWidget(self.output_browse_button)

        output_layout.addLayout(output_path_layout)

        # Full catalog keeps audio, visual and engine-internal fields; the
        # default catalog drops them.
        self.full_checkbox = QCheckBox()
        output_layout.addWidget(self.full_checkbox)

        layout.addWidget(self.output_group)

        layout.addWidget(self.logs_group, stretch=1)

        # Action Buttons
        action_buttons_layout = QHBoxLayout()

        self.start_button = QPushButton()
        self.start_button.clicked.connect(self.start_build)
        action_buttons_layout.addWidget(self.start_button)

        self.cancel_button = QPushButton()
        self.cancel_button.clicked.connect(self.cancel_build)
        self.cancel_button.setEnabled(False)
        action_buttons_layout.addWidget(self.cancel_button)

        action_buttons_layout.addStretch()

        self.clear_logs_button = QPushButton()
        self.clear_logs_button.clicked.connect(self.clear_logs)
        action_buttons_layout.addWidget(self.clear_logs_button)

        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.close)
        action_buttons_layout.addWidget(self.close_button)

        layout.addLayout(action_buttons_layout)

        # Apply translations
        self.retranslate()

        # Connect to language change signal with cleanup
        on_language_changed(self._on_language_changed)

    def _on_language_changed(self, _language: str) -> None:
        """Handle language change event."""
        self.retranslate()

    def retranslate(self) -> None:
        """Update all translatable strings."""
        self.setWindowTitle(t("catalog_builder.title"))
        self.pak_group.setTitle(t("catalog_builder.pak_group"))
        self.pak_info.setText(t("catalog_builder.pak_info"))
        self.pak_display.setPlaceholderText(t("catalog_builder.no_pak_selected"))
        self.pak_browse_button.setText(t("common.browse"))
        self.output_group.setTitle(t("catalog_builder.output_group"))
        self.catalog_file_label.setText(t("catalog_builder.catalog_file"))
        self.output_path_input.setPlaceholderText(t("catalog_builder.catalog_placeholder"))
        self.output_browse_button.setText(t("common.browse"))
        self.full_checkbox.setText(t("catalog_builder.full_catalog"))
        self.full_checkbox.setToolTip(t("catalog_builder.full_catalog_tooltip"))
        self.logs_group.setTitle(t("catalog_builder.process_logs"))
        self.log_display.retranslate()
        self.start_button.setText(t("catalog_builder.build_catalog"))
        self.cancel_button.setText(t("common.cancel"))
        self.clear_logs_button.setText(t("common.clear_logs"))
        self.close_button.setText(t("common.close"))

    @staticmethod
    def requirements_met(settings: AppSettings) -> bool:
        """Return whether the catalog builder has everything it needs.

        The catalog is built straight from the PAK, so nothing has to be
        configured.

        Args:
            settings (AppSettings): The settings to check.

        Returns:
            bool: Always True.
        """
        return True

    def select_pak_file(self) -> None:
        """Open file dialog to select PAK file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("catalog_builder.select_pak"),
            default_pak_directory(),
            t("catalog_builder.pak_filter"),
        )
        if file_path:
            self.pak_file = file_path
            self.pak_display.setText(file_path)

    def select_output_path(self) -> None:
        """Open file dialog to select output catalog path."""
        current_path = self.output_path_input.text().strip()
        start_dir = str(Path(current_path).parent) if current_path else str(Path.cwd())

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            t("catalog_builder.select_output"),
            start_dir,
            t("catalog_builder.json_filter"),
        )
        if file_path:
            if not file_path.endswith(".json"):
                file_path += ".json"
            self.output_path_input.setText(file_path)

    def validate_inputs(self) -> tuple[bool, str]:
        """Validate user inputs before starting build.

        Returns:
            tuple[bool, str]: (is_valid, error_message)
        """
        if not self.pak_file:
            return False, t("catalog_builder.validation.select_pak")

        if not Path(self.pak_file).exists():
            return False, t("catalog_builder.validation.pak_not_exist")

        output_path = self.output_path_input.text().strip()
        if not output_path:
            return False, t("catalog_builder.validation.specify_output")

        return True, ""

    def start_build(self) -> None:
        """Start the catalog build process."""
        is_valid, error_msg = self.validate_inputs()
        if not is_valid:
            QMessageBox.warning(self, t("common.validation_error"), error_msg)
            return

        self._cancelled = False

        # Disable inputs
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.pak_browse_button.setEnabled(False)
        self.output_path_input.setEnabled(False)
        self.full_checkbox.setEnabled(False)

        # Clear logs
        self.clear_logs()

        self.start_log_capture()

        # Create and start worker
        self.build_worker = CatalogBuilderWorker(
            pak_file=Path(self.pak_file),  # type: ignore[arg-type]
            output_path=Path(self.output_path_input.text().strip()),
            full=self.full_checkbox.isChecked(),
        )
        self.build_worker.finished.connect(self.on_build_finished)
        self.build_worker.error.connect(self.on_build_error)
        self.build_worker.progress.connect(self.on_build_progress)
        self.build_worker.start()

        logger.info("Catalog build process started")

    def cancel_build(self) -> None:
        """Cancel the running build process."""
        if self.build_worker and self.build_worker.isRunning():
            logger.warning("User requested build cancellation")
            # The worker reports its end, which can take until its next step.
            self.cancel_button.setEnabled(False)
            self._cancelled = True
            self.build_worker.stop()

    def on_build_finished(self, success: bool) -> None:
        """Handle build process completion.

        Args:
            success (bool): Whether the build was successful
        """
        self.stop_log_capture()

        if success:
            self.log_success(t("catalog_builder.build_completed"))
        elif self._cancelled:
            self.log_warning(t("catalog_builder.build_cancelled"))
        # Otherwise it failed, and the error is already shown.

        # Re-enable inputs
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.pak_browse_button.setEnabled(True)
        self.output_path_input.setEnabled(True)
        self.full_checkbox.setEnabled(True)

    def on_build_error(self, error_msg: str) -> None:
        """Handle build process error.

        Args:
            error_msg (str): Error message
        """
        self.log_error(t("catalog_builder.build_error", error=error_msg))

    def on_build_progress(self, message: str) -> None:
        """Handle build progress update.

        Args:
            message (str): Progress message
        """
        self.log_info(message)

    def closeEvent(self, event: object) -> None:
        """Handle window close event.

        Args:
            event (object): Close event
        """
        if self.build_worker and self.build_worker.isRunning():
            reply = QMessageBox.question(
                self,
                t("catalog_builder.build_in_progress_title"),
                t("catalog_builder.build_in_progress_message"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )

            if reply == QMessageBox.StandardButton.Yes:
                self.build_worker.stop()
                self.build_worker.wait()
                self._cleanup_and_accept(event)
            else:
                event.ignore()  # type: ignore[attr-defined]
        else:
            self._cleanup_and_accept(event)
