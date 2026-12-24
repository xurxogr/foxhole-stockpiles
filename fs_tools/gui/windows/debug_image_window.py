"""Debug image viewer window for analyzing screenshot scanning results."""

import logging
from html import escape
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from foxhole_stockpiles.enums.supported_resolution import SupportedResolution
from foxhole_stockpiles.i18n import on_language_changed, t
from fs_tools.gui.utils.bgr_pixmap import bgr_to_pixmap
from fs_tools.gui.utils.database_loader_worker import DatabaseLoaderWorker
from fs_tools.gui.utils.image_scan_worker import ImageScanWorker
from fs_tools.gui.widgets.icon_comparison_panel import IconComparisonPanel
from fs_tools.models.detected_icon_info import DetectedIconInfo
from fs_tools.models.icon_template import IconTemplate
from fs_tools.models.scan_result import ScanResult

logger = logging.getLogger(__name__)


def _draw_box(
    image: np.ndarray,
    x: int,
    y: int,
    size: int,
    color: tuple[int, int, int] = (0, 255, 0),
    thickness: int = 3,
) -> None:
    """Draw a hollow rectangle outline on a BGR image, in place.

    Args:
        image (np.ndarray): BGR image to draw on (modified in place).
        x (int): Left coordinate of the box.
        y (int): Top coordinate of the box.
        size (int): Box width/height in pixels.
        color (tuple[int, int, int]): BGR color. Defaults to green.
        thickness (int): Border thickness in pixels. Defaults to 3.
    """
    h, w = image.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + size, w), min(y + size, h)
    if x1 <= x0 or y1 <= y0:
        return
    image[y0 : min(y0 + thickness, y1), x0:x1] = color
    image[max(y1 - thickness, y0) : y1, x0:x1] = color
    image[y0:y1, x0 : min(x0 + thickness, x1)] = color
    image[y0:y1, max(x1 - thickness, x0) : x1] = color


class DebugImageWindow(QDialog):
    """Debug window for analyzing screenshot scanning results.

    Allows users to:
    1. Load a screenshot
    2. Run the scanning pipeline
    3. View detected items in a clickable list
    4. Click an item to highlight it in the screenshot and compare with templates
    """

    def __init__(self, parent: QWidget | None = None, database_path: str | None = None) -> None:
        """Initialize the debug image window.

        Args:
            parent (QWidget | None): Parent widget.
            database_path (str | None): Path to the database file to load.
        """
        super().__init__(parent)
        self.database_path = database_path
        self.all_databases: dict[SupportedResolution, list[IconTemplate]] = {}
        self.scan_result: ScanResult | None = None
        self.selected_icon: DetectedIconInfo | None = None

        self.loader_thread: DatabaseLoaderWorker | None = None
        self.scan_worker: ImageScanWorker | None = None

        self.init_ui()

        if database_path:
            self.load_databases()

        # Connect to language change signal with cleanup
        on_language_changed(self._on_language_changed)

    def _on_language_changed(self, _language: str) -> None:
        """Handle language change event."""
        self.retranslate()

    def retranslate(self) -> None:
        """Update all translatable strings."""
        self.setWindowTitle(t("debug_viewer.title"))
        self.browse_button.setText(t("common.browse"))
        self.items_group.setTitle(t("debug_viewer.detected_items"))
        self.screenshot_group.setTitle(t("debug_viewer.screenshot"))
        self.comparison_panel.retranslate()

    def init_ui(self) -> None:
        """Initialize the user interface."""
        self.setMinimumSize(1400, 800)
        self.resize(1600, 900)

        main_layout = QVBoxLayout(self)

        # Top bar: Browse button and path (single line height)
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        self.browse_button = QPushButton()
        self.browse_button.clicked.connect(self._on_browse_screenshot)
        top_bar.addWidget(self.browse_button)

        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        top_bar.addWidget(self.path_edit, stretch=1)

        main_layout.addLayout(top_bar)

        # Top content: items list (left) + screenshot (right)
        top_content = QHBoxLayout()

        # Left panel: Detected items list (fixed width)
        left_panel = self._create_left_panel()
        top_content.addWidget(left_panel)

        # Screenshot panel (expandable)
        screenshot_panel = self._create_screenshot_panel()
        top_content.addWidget(screenshot_panel, stretch=1)

        main_layout.addLayout(top_content, stretch=1)

        # Bottom: Icon comparison (full width)
        self.comparison_panel = IconComparisonPanel()
        main_layout.addWidget(self.comparison_panel)

        # Apply translations
        self.retranslate()

    def _create_left_panel(self) -> QWidget:
        """Create the left panel with detected items list.

        Returns:
            QWidget: The left panel widget.
        """
        panel = QWidget()
        panel.setFixedWidth(350)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self.items_group = QGroupBox()
        items_layout = QVBoxLayout(self.items_group)

        self.items_list = QListWidget()
        self.items_list.currentItemChanged.connect(self._on_item_changed)
        items_layout.addWidget(self.items_list)

        layout.addWidget(self.items_group)
        return panel

    def _create_screenshot_panel(self) -> QWidget:
        """Create the screenshot display panel.

        Returns:
            QWidget: The screenshot panel widget.
        """
        self.screenshot_group = QGroupBox()
        screenshot_layout = QVBoxLayout(self.screenshot_group)

        # Summary line (stockpile type, name, shard, time) - single line only
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(False)
        self.summary_label.setFixedHeight(20)
        self.summary_label.setStyleSheet("QLabel { color: palette(text); padding: 2px; }")
        screenshot_layout.addWidget(self.summary_label)

        screenshot_scroll = QScrollArea()
        screenshot_scroll.setWidgetResizable(True)
        self.screenshot_label = QLabel()
        self.screenshot_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.screenshot_label.setStyleSheet("QLabel { background-color: palette(base); }")
        screenshot_scroll.setWidget(self.screenshot_label)
        screenshot_layout.addWidget(screenshot_scroll)

        return self.screenshot_group

    def _on_browse_screenshot(self) -> None:
        """Handle browse screenshot button click."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("debug_viewer.select_screenshot"),
            "",
            t("common.image_filter"),
        )
        if file_path:
            self.load_image(file_path)

    def load_image(self, file_path: str) -> None:
        """Scan a screenshot and show what is detected.

        Args:
            file_path (str): Path to the screenshot file.
        """
        self.path_edit.setText(file_path)
        self._scan_screenshot(file_path)

    def _scan_screenshot(self, file_path: str) -> None:
        """Start scanning the screenshot.

        Args:
            file_path (str): Path to the screenshot file.
        """
        if not self.database_path:
            QMessageBox.warning(
                self,
                t("tools_window.no_database_title"),
                t("tools_window.no_database_message"),
            )
            return

        # Clear previous results
        self.items_list.clear()
        self.screenshot_label.clear()
        self.comparison_panel.clear()
        self.scan_result = None
        self.selected_icon = None

        # A second scan would replace this one while its thread is alive.
        self.browse_button.setEnabled(False)
        self.scan_worker = ImageScanWorker(file_path, Path(self.database_path))
        self.scan_worker.scan_finished.connect(self._on_scan_finished)
        self.scan_worker.error.connect(self._on_scan_error)
        self.scan_worker.start()

    def _on_scan_finished(self, result: ScanResult) -> None:
        """Handle successful scan completion.

        Args:
            result (ScanResult): The scan result containing stockpile and icons.
        """
        self.browse_button.setEnabled(True)
        self.scan_result = result

        # Update summary line
        self._update_summary(result)

        # Populate items list
        for icon_info in result.detected_icons:
            crated_str = " [Crated]" if icon_info.crated else ""
            item_text = (
                f"{icon_info.index:03d}: {icon_info.code}{crated_str} "
                f"x{icon_info.quantity} ({icon_info.confidence:.1%})"
            )
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, icon_info)
            self.items_list.addItem(item)

        # Display screenshot
        self._display_screenshot(result.original_image)

        # Auto-select first item
        if self.items_list.count() > 0:
            self.items_list.setCurrentRow(0)
            self.items_list.setFocus()

    def _update_summary(self, result: ScanResult) -> None:
        """Update the summary label with stockpile info.

        Args:
            result (ScanResult): The scan result containing stockpile data.
        """
        stockpile = result.stockpile
        parts = []

        # Stockpile type (may be enum or string depending on serialization)
        if stockpile.type:
            type_str = (
                stockpile.type.value if hasattr(stockpile.type, "value") else str(stockpile.type)
            )
        else:
            type_str = t("debug_viewer.unknown")
        parts.append(f"<b>{t('debug_viewer.summary_type')}:</b> {escape(type_str)}")

        # Stockpile name (if present)
        if stockpile.name:
            parts.append(f"<b>{t('debug_viewer.summary_name')}:</b> {escape(stockpile.name)}")

        # Shard
        if stockpile.shard:
            parts.append(f"<b>{t('debug_viewer.summary_shard')}:</b> {escape(stockpile.shard)}")

        # In-game time
        if stockpile.ingame_timestamp:
            timestamp = escape(stockpile.ingame_timestamp)
            parts.append(f"<b>{t('debug_viewer.summary_time')}:</b> {timestamp}")

        self.summary_label.setText("  |  ".join(parts))

    def _on_scan_error(self, error_msg: str) -> None:
        """Handle scan error.

        Args:
            error_msg (str): Error message.
        """
        self.browse_button.setEnabled(True)
        logger.error("Scan failed: %s", error_msg)
        QMessageBox.warning(
            self,
            t("debug_viewer.scan_error_title"),
            error_msg,
        )

    def _display_screenshot(
        self, image: np.ndarray, highlight_icon: DetectedIconInfo | None = None
    ) -> None:
        """Display the screenshot with optional icon highlight.

        Args:
            image (np.ndarray): Image to display (BGR format).
            highlight_icon (DetectedIconInfo | None): Icon to highlight with green box.
        """
        display_image = image.copy()

        # Draw green rectangle around highlighted icon
        if highlight_icon:
            x, y = highlight_icon.position
            size = highlight_icon.size
            _draw_box(display_image, x, y, size)

        # Scale to fit while maintaining aspect ratio
        scaled_pixmap = bgr_to_pixmap(display_image).scaled(
            self.screenshot_label.width() - 20,
            self.screenshot_label.height() - 20,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        self.screenshot_label.setPixmap(scaled_pixmap)

    def _on_item_changed(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        """Handle item selection change in the list (click or keyboard).

        Args:
            current (QListWidgetItem | None): The newly selected item.
            _previous (QListWidgetItem | None): The previously selected item.
        """
        if current is None:
            return

        icon_info: DetectedIconInfo = current.data(Qt.ItemDataRole.UserRole)
        self.selected_icon = icon_info

        # Highlight icon in screenshot
        if self.scan_result:
            self._display_screenshot(self.scan_result.original_image, icon_info)

        # Update comparison panel
        self._update_comparison(icon_info)

    def _update_comparison(self, icon_info: DetectedIconInfo) -> None:
        """Compare an icon with the templates of the resolution of the screenshot.

        Args:
            icon_info (DetectedIconInfo): The selected icon information.
        """
        resolution = self._get_screenshot_resolution()
        if resolution is None or resolution not in self.all_databases:
            self.comparison_panel.clear()
            return
        self.comparison_panel.show_icon(icon=icon_info, templates=self.all_databases[resolution])

    def _get_screenshot_resolution(self) -> SupportedResolution | None:
        """Get the SupportedResolution matching the screenshot.

        Returns:
            SupportedResolution | None: Matching resolution or None if not found.
        """
        if not self.scan_result or not self.scan_result.stockpile.resolution:
            return None

        # Resolution is like "1920x1080", extract height
        try:
            height_str = self.scan_result.stockpile.resolution.split("x")[1]
            height = int(height_str)

            # Find matching SupportedResolution
            for res in SupportedResolution:
                if int(res.value) == height:
                    return res
        except (IndexError, ValueError):
            pass

        return None

    def load_databases(self) -> None:
        """Load all template databases in background thread."""
        if not self.database_path:
            return

        self.loader_thread = DatabaseLoaderWorker(self.database_path)
        self.loader_thread.databases_loaded.connect(self._on_databases_loaded)
        self.loader_thread.error.connect(self._on_database_error)
        self.loader_thread.start()

    def _on_databases_loaded(
        self, all_databases: dict[SupportedResolution, list[IconTemplate]]
    ) -> None:
        """Handle successful database loading.

        Args:
            all_databases (dict): Dictionary of resolution to database mappings.
        """
        self.all_databases = all_databases
        # The scan may have ended first.
        if self.selected_icon is not None:
            self._update_comparison(self.selected_icon)

    def _on_database_error(self, error_msg: str) -> None:
        """Handle database loading error.

        Args:
            error_msg (str): Error message.
        """
        logger.error("Failed to load database: %s", error_msg)
        QMessageBox.warning(
            self,
            t("debug_viewer.database_error_title"),
            error_msg,
        )

    def resizeEvent(self, event: object) -> None:
        """Handle window resize event to update screenshot display.

        Args:
            event (object): Resize event.
        """
        super().resizeEvent(event)  # type: ignore[arg-type]

        # Re-display screenshot if we have one
        if self.scan_result and self.scan_result.original_image is not None:
            self._display_screenshot(self.scan_result.original_image, self.selected_icon)

    def closeEvent(self, event: object) -> None:
        """Handle window close event.

        Args:
            event (object): Close event.
        """
        self._wait_for_workers()

        if hasattr(event, "accept"):
            event.accept()

    def done(self, result: int) -> None:
        """Close the dialog with Escape, which sends no close event.

        Args:
            result (int): The result of the dialog.
        """
        self._wait_for_workers()
        super().done(result)

    def _wait_for_workers(self) -> None:
        """Wait for the threads, which cannot outlive the window."""
        for worker in (self.loader_thread, self.scan_worker):
            if worker is not None and worker.isRunning():
                worker.wait()
