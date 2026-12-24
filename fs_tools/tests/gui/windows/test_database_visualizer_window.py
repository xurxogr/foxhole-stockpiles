"""Tests for DatabaseVisualizerWindow."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidgetItem, QMessageBox

from foxhole_stockpiles.enums.item_category import ItemCategory
from foxhole_stockpiles.enums.item_faction import ItemFaction
from foxhole_stockpiles.enums.supported_resolution import SupportedResolution
from foxhole_stockpiles.i18n import t
from fs_tools.gui.utils.database_loader_worker import DatabaseLoaderWorker
from fs_tools.gui.windows.database_visualizer_window import DatabaseVisualizerWindow
from fs_tools.models.icon_template import IconTemplate

MODULE = "fs_tools.gui.windows.database_visualizer_window"
ACTIONS = "fs_tools.gui.utils.template_icon_actions"


@pytest.fixture
def mock_template() -> IconTemplate:
    """Create a mock template for testing.

    Returns:
        IconTemplate: A mock template instance.
    """
    return IconTemplate(
        code="TestItem",
        faction=ItemFaction.NEUTRAL,
        category=ItemCategory.Item,
        mod="vanilla",
        crated=False,
        resolution=SupportedResolution.R_1080,
        image=np.zeros((32, 32, 3), dtype=np.uint8),
        phash=0,
    )


@pytest.fixture
def mock_crated_template() -> IconTemplate:
    """Create a mock crated template for testing.

    Returns:
        IconTemplate: A mock crated template instance.
    """
    return IconTemplate(
        code="TestItem",
        faction=ItemFaction.COLONIALS,
        category=ItemCategory.Vehicle,
        mod="testmod",
        crated=True,
        resolution=SupportedResolution.R_1080,
        image=np.zeros((32, 32, 3), dtype=np.uint8),
        phash=0,
    )


@pytest.fixture
def mock_database(
    mock_template: IconTemplate, mock_crated_template: IconTemplate
) -> list[IconTemplate]:
    """Create the templates of one resolution.

    Args:
        mock_template (IconTemplate): Mock template fixture.
        mock_crated_template (IconTemplate): Mock crated template fixture.

    Returns:
        list[IconTemplate]: The templates stored for one resolution.
    """
    return [mock_template, mock_crated_template]


@pytest.fixture
def visualizer_window(qtbot: Any) -> DatabaseVisualizerWindow:
    """Create a DatabaseVisualizerWindow instance without loading.

    Args:
        qtbot: PyQt test fixture.

    Returns:
        DatabaseVisualizerWindow: Window instance.
    """
    window = DatabaseVisualizerWindow(parent=None, database_path=None)
    qtbot.addWidget(window)
    return window


class TestDatabaseVisualizerWindowInitialization:
    """Tests for DatabaseVisualizerWindow initialization."""

    def test_initialization_without_path(self, qtbot: Any) -> None:
        """Test window initialization without database path.

        Args:
            qtbot: PyQt test fixture.
        """
        window = DatabaseVisualizerWindow(parent=None, database_path=None)
        qtbot.addWidget(window)

        assert window.database_path is None
        assert window.all_databases == {}
        assert window.current_resolution is None
        assert window.current_templates is None
        assert window.filtered_templates == []
        assert window.all_templates == []

    def test_initialization_with_path(self, qtbot: Any) -> None:
        """Test window initialization with database path starts loading.

        Args:
            qtbot: PyQt test fixture.
        """
        with patch.object(DatabaseVisualizerWindow, "load_databases") as mock_load:
            window = DatabaseVisualizerWindow(parent=None, database_path="/path/to/db.h5")
            qtbot.addWidget(window)

            assert window.database_path == "/path/to/db.h5"
            mock_load.assert_called_once()

    def test_window_title(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test initial window title.

        Args:
            visualizer_window: Window fixture.
        """
        assert t("database_visualizer.title") in visualizer_window.windowTitle()

    def test_minimum_size(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test window minimum size.

        Args:
            visualizer_window: Window fixture.
        """
        assert visualizer_window.minimumWidth() >= 1200
        assert visualizer_window.minimumHeight() >= 700


class TestDatabaseVisualizerWindowUI:
    """Tests for DatabaseVisualizerWindow UI components."""

    def test_filter_widgets_exist(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test that filter widgets are created.

        Args:
            visualizer_window: Window fixture.
        """
        assert visualizer_window.resolution_filter is not None
        assert visualizer_window.code_filter is not None
        assert visualizer_window.faction_filter is not None
        assert visualizer_window.category_filter is not None
        assert visualizer_window.mod_filter is not None
        assert visualizer_window.crated_all is not None
        assert visualizer_window.crated_normal is not None
        assert visualizer_window.crated_crated is not None

    def test_image_labels_exist(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test that image display labels are created.

        Args:
            visualizer_window: Window fixture.
        """
        assert visualizer_window.detail_panel.current_image is not None
        assert visualizer_window.detail_panel.highest_image is not None
        assert visualizer_window.detail_panel.info_label_left is not None
        assert visualizer_window.detail_panel.info_label_right is not None

    def test_progress_bar_hidden_initially(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test that progress bar is hidden initially.

        Args:
            visualizer_window: Window fixture.
        """
        assert not visualizer_window.progress_bar.isVisible()

    def test_faction_filter_options(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test faction filter has all options.

        Args:
            visualizer_window: Window fixture.
        """
        # Should have "All" plus all factions
        assert visualizer_window.faction_filter.count() >= len(ItemFaction) + 1
        assert visualizer_window.faction_filter.itemText(0) == t("common.all")

    def test_category_filter_options(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test category filter has all options.

        Args:
            visualizer_window: Window fixture.
        """
        # Should have "All" plus all categories
        assert visualizer_window.category_filter.count() >= len(ItemCategory) + 1
        assert visualizer_window.category_filter.itemText(0) == t("common.all")

    def test_crated_all_checked_initially(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test crated 'All' checkbox is checked initially.

        Args:
            visualizer_window: Window fixture.
        """
        assert visualizer_window.crated_all.isChecked()
        assert not visualizer_window.crated_normal.isChecked()
        assert not visualizer_window.crated_crated.isChecked()


class TestDatabaseVisualizerWindowFilters:
    """Tests for filter functionality."""

    def test_clear_filters(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test clearing all filters.

        Args:
            visualizer_window: Window fixture.
        """
        # Set some filter values
        visualizer_window.code_filter.setText("test")
        visualizer_window.faction_filter.setCurrentIndex(1)
        visualizer_window.crated_all.setChecked(False)
        visualizer_window.crated_normal.setChecked(True)

        # Clear filters
        visualizer_window._clear_filters()

        # Verify all reset
        assert visualizer_window.code_filter.text() == ""
        assert visualizer_window.faction_filter.currentIndex() == 0
        assert visualizer_window.crated_all.isChecked()
        assert not visualizer_window.crated_normal.isChecked()
        assert not visualizer_window.crated_crated.isChecked()

    def test_crated_all_toggle_unchecks_others(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test that checking 'All' unchecks normal and crated.

        Args:
            visualizer_window: Window fixture.
        """
        # First uncheck All and check others
        visualizer_window.crated_all.setChecked(False)
        visualizer_window.crated_normal.setChecked(True)
        visualizer_window.crated_crated.setChecked(True)

        # Now check All
        visualizer_window.crated_all.setChecked(True)

        # Others should be unchecked
        assert not visualizer_window.crated_normal.isChecked()
        assert not visualizer_window.crated_crated.isChecked()

    def test_apply_filters_no_database(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test apply filters does nothing without database.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.current_templates = None
        visualizer_window._apply_filters()
        # Should not raise, just return early

    def test_apply_filters_code_filter(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test code filter functionality.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
            mock_crated_template: Mock crated template.
        """
        visualizer_window.current_templates = [mock_template, mock_crated_template]
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]

        # Filter by code
        visualizer_window.code_filter.setText("TestItem")
        visualizer_window._apply_filters()

        # Both should match
        assert len(visualizer_window.filtered_templates) == 2

        # Filter by non-existing code
        visualizer_window.code_filter.setText("NonExistent")
        visualizer_window._apply_filters()

        assert len(visualizer_window.filtered_templates) == 0

    def test_apply_filters_faction_filter(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test faction filter functionality.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template (NEUTRAL).
            mock_crated_template: Mock crated template (COLONIALS).
        """
        visualizer_window.current_templates = [mock_template, mock_crated_template]
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]

        # Filter by COLONIALS
        visualizer_window.faction_filter.setCurrentIndex(
            visualizer_window.faction_filter.findData(ItemFaction.COLONIALS)
        )
        visualizer_window._apply_filters()

        # Only crated template should match
        assert len(visualizer_window.filtered_templates) == 1
        assert visualizer_window.filtered_templates[0][1].faction == ItemFaction.COLONIALS

    def test_apply_filters_crated_filter(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test crated filter functionality.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template (not crated).
            mock_crated_template: Mock crated template.
        """
        visualizer_window.current_templates = [mock_template, mock_crated_template]
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]

        # Show only crated
        visualizer_window.crated_all.setChecked(False)
        visualizer_window.crated_crated.setChecked(True)
        visualizer_window._apply_filters()

        assert len(visualizer_window.filtered_templates) == 1
        assert visualizer_window.filtered_templates[0][1].crated is True

        # Show only normal
        visualizer_window.crated_crated.setChecked(False)
        visualizer_window.crated_normal.setChecked(True)
        visualizer_window._apply_filters()

        assert len(visualizer_window.filtered_templates) == 1
        assert visualizer_window.filtered_templates[0][1].crated is False


class TestDatabaseVisualizerWindowDatabaseLoading:
    """Tests for database loading functionality."""

    def test_load_databases_no_path(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test load_databases with no path shows message.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.database_path = None
        visualizer_window.load_databases()

        assert t("database_visualizer.no_database_path") in visualizer_window.results_label.text()

    def test_load_databases_starts_thread(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test load_databases starts loader thread.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.database_path = "/path/to/db.h5"

        with patch.object(DatabaseLoaderWorker, "start") as mock_start:
            visualizer_window.load_databases()

            assert visualizer_window.loader_thread is not None
            # Progress bar should be visible after load_databases is called
            # (check the property was set, not visibility which requires event processing)
            assert visualizer_window.results_label.text() == t(
                "database_visualizer.loading_databases"
            )
            mock_start.assert_called_once()

    def test_on_databases_loaded(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_database: list[IconTemplate],
    ) -> None:
        """Test successful database load handling.

        Args:
            visualizer_window: Window fixture.
            mock_database: Mock database.
        """
        all_databases: Any = {
            SupportedResolution.R_1080: mock_database,
            SupportedResolution.R_1440: mock_database,
        }

        visualizer_window.progress_bar.setVisible(True)
        visualizer_window._on_databases_loaded(all_databases)

        # Progress bar should be hidden
        assert not visualizer_window.progress_bar.isVisible()

        # Resolution filter should be populated
        assert visualizer_window.resolution_filter.count() == 2

        # Databases should be stored
        assert visualizer_window.all_databases == all_databases

    def test_on_database_error(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test database error handling.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.progress_bar.setVisible(True)
        visualizer_window._on_database_error("Test error message")

        assert not visualizer_window.progress_bar.isVisible()
        # The error message should contain the translated error prefix
        error_text = visualizer_window.results_label.text()
        assert "Test error message" in error_text


class TestDatabaseVisualizerWindowResolutionChange:
    """Tests for resolution change handling."""

    def test_on_resolution_changed(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_database: list[IconTemplate],
        mock_template: IconTemplate,
    ) -> None:
        """Test resolution change updates database and filters.

        Args:
            visualizer_window: Window fixture.
            mock_database: Mock database.
            mock_template: Mock template.
        """
        visualizer_window.all_databases = {SupportedResolution.R_1080: mock_database}

        # Add resolution to filter
        visualizer_window.resolution_filter.clear()
        visualizer_window.resolution_filter.addItem("1080p", SupportedResolution.R_1080)
        visualizer_window.resolution_filter.setCurrentIndex(0)

        # Trigger resolution change
        visualizer_window._on_resolution_changed()

        assert visualizer_window.current_resolution == SupportedResolution.R_1080
        assert visualizer_window.current_templates == mock_database
        assert "1080p" in visualizer_window.windowTitle()


class TestDatabaseVisualizerWindowTemplateSelection:
    """Tests for template selection."""

    def test_update_template_list(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test template list update.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
            mock_crated_template: Mock crated template.
        """
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]
        visualizer_window.filtered_templates = [(0, mock_template), (1, mock_crated_template)]

        visualizer_window._update_template_list()

        assert visualizer_window.template_list.count() == 2
        # Check that the result label shows the count (format varies by language)
        assert "2" in visualizer_window.results_label.text()

    def test_on_template_selected(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_database: list[IconTemplate],
    ) -> None:
        """Test template selection updates info label.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
            mock_database: Mock database.
        """
        visualizer_window.all_databases = {SupportedResolution.R_1080: mock_database}

        # Create list item with template data
        item = QListWidgetItem("TestItem")
        item.setData(Qt.ItemDataRole.UserRole, (0, mock_template))

        visualizer_window._on_template_selected(item)

        # Info labels should contain template details
        info_text_left = visualizer_window.detail_panel.info_label_left.text()
        assert "TestItem" in info_text_left
        assert "neutral" in info_text_left
        assert "vanilla" in info_text_left


class TestDatabaseVisualizerWindowFiltersAdvanced:
    """Additional tests for filter edge cases."""

    def test_apply_filters_category_filter(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test category filter functionality.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template (Item category).
            mock_crated_template: Mock crated template (Vehicle category).
        """
        visualizer_window.current_templates = [mock_template, mock_crated_template]
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]

        # Filter by Vehicle category
        visualizer_window.category_filter.setCurrentIndex(
            visualizer_window.category_filter.findData(ItemCategory.Vehicle)
        )
        visualizer_window._apply_filters()

        # Only crated template (Vehicle) should match
        assert len(visualizer_window.filtered_templates) == 1
        assert visualizer_window.filtered_templates[0][1].category == ItemCategory.Vehicle

    def test_apply_filters_mod_filter(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test mod filter functionality.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template (vanilla mod).
            mock_crated_template: Mock crated template (testmod mod).
        """
        visualizer_window.current_templates = [mock_template, mock_crated_template]
        visualizer_window.all_templates = [(0, mock_template), (1, mock_crated_template)]

        # Add mods to filter
        visualizer_window.mod_filter.clear()
        visualizer_window.mod_filter.addItem("All", "")
        visualizer_window.mod_filter.addItem("vanilla", "vanilla")
        visualizer_window.mod_filter.addItem("testmod", "testmod")

        # Filter by testmod
        visualizer_window.mod_filter.setCurrentIndex(
            visualizer_window.mod_filter.findData("testmod")
        )
        visualizer_window._apply_filters()

        # Only crated template (testmod) should match
        assert len(visualizer_window.filtered_templates) == 1
        assert visualizer_window.filtered_templates[0][1].mod == "testmod"

    def test_on_resolution_changed_restores_mod_selection(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_database: list[IconTemplate],
        mock_template: IconTemplate,
    ) -> None:
        """Test resolution change restores mod selection if available.

        Args:
            visualizer_window: Window fixture.
            mock_database: Mock database.
            mock_template: Mock template.
        """
        visualizer_window.all_databases = {SupportedResolution.R_1080: mock_database}

        # Set up mod filter with a selection
        visualizer_window.mod_filter.clear()
        visualizer_window.mod_filter.addItem("All", "")
        visualizer_window.mod_filter.addItem("vanilla", "vanilla")
        visualizer_window.mod_filter.setCurrentIndex(1)  # Select "vanilla"

        # Add resolution to filter
        visualizer_window.resolution_filter.clear()
        visualizer_window.resolution_filter.addItem("1080p", SupportedResolution.R_1080)
        visualizer_window.resolution_filter.setCurrentIndex(0)

        # Trigger resolution change - should restore mod selection
        visualizer_window._on_resolution_changed()

        # Mod filter should have "vanilla" selected if it exists
        assert visualizer_window.mod_filter.currentData() == "vanilla"


class TestDatabaseVisualizerWindowTemplateSelectionAdvanced:
    """Additional tests for template selection edge cases."""

    def test_on_template_selected_highest_not_found(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test template selection when highest resolution template not found.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
        """
        # Create a database with different template (won't match)
        different_template = IconTemplate(
            code="DifferentItem",
            faction=ItemFaction.WARDENS,
            category=ItemCategory.Shippable,
            mod="othermod",
            crated=True,
            resolution=SupportedResolution.R_1080,
            image=np.zeros((32, 32, 3), dtype=np.uint8),
            phash=0,
        )
        visualizer_window.all_databases = {SupportedResolution.R_1080: [different_template]}

        # Create list item with template data
        item = QListWidgetItem("TestItem")
        item.setData(Qt.ItemDataRole.UserRole, (0, mock_template))

        visualizer_window._on_template_selected(item)

        # Right info label should indicate highest resolution not found
        info_text_right = visualizer_window.detail_panel.info_label_right.text()
        # Check for the resolution (1080px) in the not found message
        assert "1080" in info_text_right


class TestDatabaseVisualizerWindowImageDisplay:
    """Tests for image display functionality."""

    def test_display_comparison_images_no_template(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test display does nothing with no template.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.detail_panel.display_comparison_images(None, None)
        # Should not raise

    def test_display_comparison_images_with_template(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test display with template shows image.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
        """
        # Create a non-zero image for display
        mock_template.image = np.ones((32, 32, 3), dtype=np.uint8) * 128

        visualizer_window.detail_panel.display_comparison_images(mock_template, None)

        # Current image should have a pixmap
        assert not visualizer_window.detail_panel.current_image.pixmap().isNull()

        # Highest should show not found text (check translation key)
        assert (
            t("database_visualizer.template_not_found")
            in visualizer_window.detail_panel.highest_image.text()
        )

    def test_display_comparison_images_with_both(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test display with both templates shows comparison.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
        """
        # Create images
        mock_template.image = np.ones((32, 32, 3), dtype=np.uint8) * 128

        highest_template = IconTemplate(
            code="TestItem",
            faction=ItemFaction.NEUTRAL,
            category=ItemCategory.Item,
            mod="vanilla",
            crated=False,
            resolution=SupportedResolution.R_1440,
            image=np.ones((48, 48, 3), dtype=np.uint8) * 200,
            phash=0,
        )

        visualizer_window.detail_panel.display_comparison_images(mock_template, highest_template)

        # Both images should have pixmaps
        assert not visualizer_window.detail_panel.current_image.pixmap().isNull()
        assert not visualizer_window.detail_panel.highest_image.pixmap().isNull()


class TestDatabaseVisualizerWindowReplaceIcon:
    """Tests for replace icon functionality."""

    def test_replace_button_disabled_initially(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test that replace button is disabled on init.

        Args:
            visualizer_window: Window fixture.
        """
        assert not visualizer_window.detail_panel.replace_button.isEnabled()
        assert visualizer_window.selected_template is None

    def test_template_selection_enables_replace_button(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_database: list[IconTemplate],
    ) -> None:
        """Test selecting a template enables replace button.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
            mock_database: Mock database.
        """
        visualizer_window.all_databases = {SupportedResolution.R_1080: mock_database}

        item = QListWidgetItem("TestItem")
        item.setData(Qt.ItemDataRole.UserRole, (0, mock_template))

        visualizer_window._on_template_selected(item)

        assert visualizer_window.detail_panel.replace_button.isEnabled()
        assert visualizer_window.selected_template == (0, mock_template)

    def test_resolution_change_clears_selection(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_database: list[IconTemplate],
    ) -> None:
        """Test resolution change clears selected template.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
            mock_database: Mock database.
        """
        visualizer_window.all_databases = {SupportedResolution.R_1080: mock_database}
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.detail_panel.replace_button.setEnabled(True)

        visualizer_window.resolution_filter.clear()
        visualizer_window.resolution_filter.addItem("1080p", SupportedResolution.R_1080)

        visualizer_window._on_resolution_changed()

        assert visualizer_window.selected_template is None
        assert not visualizer_window.detail_panel.replace_button.isEnabled()

    def test_replace_icon_no_selection_returns_early(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test replace icon does nothing without selection.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.selected_template = None

        with patch("fs_tools.gui.utils.template_icon_actions.QFileDialog") as mock_dialog:
            visualizer_window.icon_actions.on_replace_icon()
            mock_dialog.getOpenFileName.assert_not_called()

    def test_replace_icon_cancelled_dialog_returns_early(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test replace icon returns early when dialog cancelled.

        Args:
            visualizer_window: Window fixture.
            mock_template: Mock template.
        """
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/path/to/db.h5"

        with patch(
            f"{ACTIONS}.QFileDialog.getOpenFileName",
            return_value=("", ""),
        ):
            with patch(f"{ACTIONS}.replace_icon") as mock_replace:
                visualizer_window.icon_actions.on_replace_icon()
                mock_replace.assert_not_called()

    def test_replace_icon_passes_file_path(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test replace icon hands the chosen file to replace_icon, reloads and reports.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
            mock_template (IconTemplate): Mock template.
        """
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/path/to/db.h5"

        with (
            patch(
                f"{ACTIONS}.QFileDialog.getOpenFileName",
                return_value=("/path/to/icon.png", "PNG Files (*.png)"),
            ),
            patch(f"{ACTIONS}.replace_icon") as mock_replace,
            patch.object(visualizer_window, "reload_current_resolution") as mock_reload,
            patch(f"{ACTIONS}.QMessageBox.information") as mock_info,
        ):
            visualizer_window.icon_actions.on_replace_icon()

        mock_replace.assert_called_once_with(
            Path("/path/to/db.h5"), mock_template, Path("/path/to/icon.png")
        )
        mock_reload.assert_called_once()
        mock_info.assert_called_once()

    def test_replace_icon_error_shows_replace_error(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test a replace_icon failure surfaces through _show_replace_error.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
            mock_template (IconTemplate): Mock template.
        """
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/path/to/db.h5"

        with (
            patch(
                f"{ACTIONS}.QFileDialog.getOpenFileName",
                return_value=("/path/to/icon.png", ""),
            ),
            patch(f"{ACTIONS}.replace_icon", side_effect=RuntimeError("Replace failed")),
            patch.object(visualizer_window.icon_actions, "_show_replace_error") as mock_show_error,
            patch.object(visualizer_window, "reload_current_resolution") as mock_reload,
            patch(f"{ACTIONS}.QMessageBox.information") as mock_info,
        ):
            visualizer_window.icon_actions.on_replace_icon()

        mock_show_error.assert_called_once_with("Replace failed")
        mock_reload.assert_not_called()
        mock_info.assert_not_called()

    def test_reload_current_resolution(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
        mock_crated_template: IconTemplate,
    ) -> None:
        """Test reloading re-reads the current resolution and refreshes the list.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
            mock_template (IconTemplate): Mock template.
            mock_crated_template (IconTemplate): Mock crated template.
        """
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/path/to/db.h5"
        visualizer_window.all_databases = {
            SupportedResolution.R_1080: [mock_template, mock_crated_template]
        }
        reloaded = [mock_crated_template]

        with patch(f"{MODULE}.read_resolution", return_value=reloaded) as mock_read:
            visualizer_window.reload_current_resolution()

        mock_read.assert_called_once_with(Path("/path/to/db.h5"), SupportedResolution.R_1080)
        assert visualizer_window.all_databases[SupportedResolution.R_1080] == reloaded
        assert visualizer_window.current_templates == reloaded
        assert visualizer_window.all_templates == [(0, mock_crated_template)]
        assert visualizer_window.template_list.count() == 1

    def test_reload_current_resolution_without_resolution(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test reloading does nothing without a current resolution.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
        """
        visualizer_window.current_resolution = None
        visualizer_window.database_path = "/path/to/db.h5"

        with patch(f"{MODULE}.read_resolution") as mock_read:
            visualizer_window.reload_current_resolution()

        mock_read.assert_not_called()

    def test_show_replace_error(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test error display helper.

        Args:
            visualizer_window: Window fixture.
        """
        with patch(
            "fs_tools.gui.utils.template_icon_actions.QMessageBox.critical"
        ) as mock_critical:
            visualizer_window.icon_actions._show_replace_error("Test error")

            mock_critical.assert_called_once()
            call_args = mock_critical.call_args[0]
            assert "Test error" in call_args[2]


class TestDatabaseVisualizerWindowLanguageChange:
    """Tests for language change handling."""

    def test_on_language_changed(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test language change triggers retranslate.

        Args:
            visualizer_window: Window fixture.
        """
        with patch.object(visualizer_window, "retranslate") as mock_retranslate:
            visualizer_window._on_language_changed("es")
            mock_retranslate.assert_called_once()


class TestDatabaseVisualizerWindowSaveIcon:
    """Tests for save icon functionality."""

    def test_save_button_disabled_initially(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test save button is disabled when no template selected.

        Args:
            visualizer_window: Window fixture.
        """
        assert not visualizer_window.detail_panel.save_button.isEnabled()

    def test_save_icon_no_selection_returns_early(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test save icon returns early when no template selected.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.selected_template = None

        with patch(
            "fs_tools.gui.utils.template_icon_actions.QFileDialog.getSaveFileName"
        ) as mock_dialog:
            visualizer_window.icon_actions.on_save_icon()
            mock_dialog.assert_not_called()

    def test_save_icon_cancelled_dialog_returns_early(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test save icon returns early when dialog cancelled.

        Args:
            visualizer_window: Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        mock_template.resolution.value = "1080"
        visualizer_window.selected_template = (0, mock_template)

        with patch(
            "fs_tools.gui.utils.template_icon_actions.QFileDialog.getSaveFileName",
            return_value=("", ""),
        ):
            with patch("fs_tools.gui.utils.template_icon_actions.write_bgr") as mock_write:
                visualizer_window.icon_actions.on_save_icon()
                mock_write.assert_not_called()

    def test_save_icon_success(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test successful icon save.

        Args:
            visualizer_window: Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        mock_template.crated = False
        mock_template.resolution.value = "1080"
        mock_template.image = np.zeros((32, 32, 3), dtype=np.uint8)
        visualizer_window.selected_template = (0, mock_template)

        with patch(
            "fs_tools.gui.utils.template_icon_actions.QFileDialog.getSaveFileName",
            return_value=("/tmp/test.png", ""),
        ) as mock_dialog:
            with patch("fs_tools.gui.utils.template_icon_actions.write_bgr") as mock_write:
                with patch(
                    "fs_tools.gui.utils.template_icon_actions.QMessageBox.information"
                ) as mock_info:
                    visualizer_window.icon_actions.on_save_icon()

                    # Verify default filename doesn't have _crated
                    call_args = mock_dialog.call_args
                    assert call_args[0][2] == "TestItem_1080p.png"

                    mock_write.assert_called_once()
                    mock_info.assert_called_once()

    def test_save_icon_crated_filename(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test save icon uses _crated suffix for crated items.

        Args:
            visualizer_window: Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        mock_template.crated = True
        mock_template.resolution.value = "1080"
        mock_template.image = np.zeros((32, 32, 3), dtype=np.uint8)
        visualizer_window.selected_template = (0, mock_template)

        with patch(
            "fs_tools.gui.utils.template_icon_actions.QFileDialog.getSaveFileName",
            return_value=("/tmp/test.png", ""),
        ) as mock_dialog:
            with patch("fs_tools.gui.utils.template_icon_actions.write_bgr"):
                with patch("fs_tools.gui.utils.template_icon_actions.QMessageBox.information"):
                    visualizer_window.icon_actions.on_save_icon()

                    # Verify default filename has _crated suffix
                    call_args = mock_dialog.call_args
                    assert call_args[0][2] == "TestItem_crated_1080p.png"

    def test_save_icon_error(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test error handling when save fails.

        Args:
            visualizer_window: Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        mock_template.resolution.value = "1080"
        mock_template.image = np.zeros((32, 32, 3), dtype=np.uint8)
        visualizer_window.selected_template = (0, mock_template)

        with patch(
            "fs_tools.gui.utils.template_icon_actions.QFileDialog.getSaveFileName",
            return_value=("/tmp/test.png", ""),
        ):
            with patch(
                "fs_tools.gui.utils.template_icon_actions.write_bgr",
                side_effect=Exception("Write failed"),
            ):
                with patch(
                    "fs_tools.gui.utils.template_icon_actions.QMessageBox.critical"
                ) as mock_critical:
                    visualizer_window.icon_actions.on_save_icon()
                    mock_critical.assert_called_once()


class TestDatabaseVisualizerWindowDeleteIcon:
    """Tests for delete icon functionality."""

    def test_delete_button_disabled_initially(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test delete button is disabled when no template selected.

        Args:
            visualizer_window: Window fixture.
        """
        assert not visualizer_window.detail_panel.delete_button.isEnabled()

    def test_delete_icon_no_selection_returns_early(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test delete icon returns early when no template selected.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.selected_template = None

        with patch("fs_tools.gui.utils.template_icon_actions.QMessageBox.question") as mock_dialog:
            visualizer_window.icon_actions.on_delete_icon()
            mock_dialog.assert_not_called()

    def test_delete_icon_cancelled_returns_early(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test delete icon returns early when user cancels confirmation.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/tmp/test.h5"

        with patch(
            f"{ACTIONS}.QMessageBox.question",
            return_value=QMessageBox.StandardButton.No,
        ):
            with patch(f"{ACTIONS}.delete_icon") as mock_delete:
                visualizer_window.icon_actions.on_delete_icon()
                mock_delete.assert_not_called()

    def test_delete_icon_success(
        self,
        visualizer_window: DatabaseVisualizerWindow,
        mock_template: IconTemplate,
    ) -> None:
        """Test successful icon delete calls delete_icon and reloads.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
            mock_template (IconTemplate): Mock template.
        """
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/tmp/test.h5"
        visualizer_window.all_databases = {SupportedResolution.R_1080: [mock_template]}
        visualizer_window.current_templates = [mock_template]

        with (
            patch(
                f"{ACTIONS}.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Yes,
            ),
            patch(f"{ACTIONS}.delete_icon") as mock_delete,
            patch(f"{MODULE}.read_resolution", return_value=[]) as mock_read,
            patch(f"{ACTIONS}.QMessageBox.information") as mock_info,
        ):
            visualizer_window.icon_actions.on_delete_icon()

        mock_delete.assert_called_once_with(Path("/tmp/test.h5"), mock_template)
        mock_info.assert_called_once()
        mock_read.assert_called_once_with(Path("/tmp/test.h5"), SupportedResolution.R_1080)

        # Verify selection was cleared, buttons disabled and the list reloaded
        assert visualizer_window.selected_template is None
        assert not visualizer_window.detail_panel.save_button.isEnabled()
        assert not visualizer_window.detail_panel.replace_button.isEnabled()
        assert not visualizer_window.detail_panel.delete_button.isEnabled()
        assert visualizer_window.all_databases[SupportedResolution.R_1080] == []
        assert visualizer_window.current_templates == []

    def test_delete_icon_error(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test error handling when delete fails.

        Args:
            visualizer_window (DatabaseVisualizerWindow): Window fixture.
        """
        mock_template = MagicMock()
        mock_template.code = "TestItem"
        visualizer_window.selected_template = (0, mock_template)
        visualizer_window.current_resolution = SupportedResolution.R_1080
        visualizer_window.database_path = "/tmp/test.h5"

        with (
            patch(
                f"{ACTIONS}.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Yes,
            ),
            patch(f"{ACTIONS}.delete_icon", side_effect=Exception("Delete failed")),
            patch(f"{ACTIONS}.QMessageBox.critical") as mock_critical,
            patch.object(visualizer_window, "reload_current_resolution") as mock_reload,
        ):
            visualizer_window.icon_actions.on_delete_icon()

        mock_critical.assert_called_once()
        mock_reload.assert_not_called()


class TestDatabaseVisualizerWindowCloseEvent:
    """Tests for window close event."""

    def test_close_event_waits_for_thread(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test close event waits for loader thread.

        Args:
            visualizer_window: Window fixture.
        """
        mock_thread = MagicMock()
        mock_thread.isRunning.return_value = True
        visualizer_window.loader_thread = mock_thread

        mock_event = MagicMock()

        visualizer_window.closeEvent(mock_event)

        mock_thread.wait.assert_called_once()
        mock_event.accept.assert_called_once()

    def test_close_event_no_thread(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test close event with no loader thread.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.loader_thread = None

        mock_event = MagicMock()

        visualizer_window.closeEvent(mock_event)

        mock_event.accept.assert_called_once()


class TestDatabaseVisualizerWindowBrowseDatabase:
    """Tests for browse database functionality."""

    def test_browse_database_cancelled(self, visualizer_window: DatabaseVisualizerWindow) -> None:
        """Test browse database when user cancels dialog.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.database_path = "/original/path.h5"

        with patch(
            "fs_tools.gui.windows.database_visualizer_window.QFileDialog.getOpenFileName",
            return_value=("", ""),
        ):
            visualizer_window._on_browse_database()

        # Path should remain unchanged
        assert visualizer_window.database_path == "/original/path.h5"

    def test_browse_database_selects_new_file(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test browse database when user selects a new file.

        Args:
            visualizer_window: Window fixture.
        """
        visualizer_window.database_path = "/original/path.h5"
        visualizer_window.all_databases = {SupportedResolution.R_1080: MagicMock()}
        visualizer_window.all_templates = [(0, MagicMock())]
        visualizer_window.filtered_templates = [(0, MagicMock())]

        with patch(
            "fs_tools.gui.windows.database_visualizer_window.QFileDialog.getOpenFileName",
            return_value=("/new/path.h5", ""),
        ):
            with patch.object(visualizer_window, "load_databases") as mock_load:
                visualizer_window._on_browse_database()

                # Path should be updated
                assert visualizer_window.database_path == "/new/path.h5"
                assert visualizer_window.database_path_edit.text() == "/new/path.h5"

                # State should be cleared
                assert visualizer_window.all_databases == {}
                assert visualizer_window.all_templates == []
                assert visualizer_window.filtered_templates == []
                assert visualizer_window.selected_template is None
                assert visualizer_window.current_templates is None
                assert visualizer_window.current_resolution is None

                # load_databases should be called
                mock_load.assert_called_once()

    def test_database_path_edit_shows_initial_path(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test that database path edit shows initial path.

        Args:
            visualizer_window: Window fixture.
        """
        # The fixture creates with database_path=None, so it should be empty
        assert visualizer_window.database_path_edit.text() == ""

    def test_database_path_edit_is_readonly(
        self, visualizer_window: DatabaseVisualizerWindow
    ) -> None:
        """Test that database path edit is read-only.

        Args:
            visualizer_window: Window fixture.
        """
        assert visualizer_window.database_path_edit.isReadOnly()


def _template(
    code: str,
    faction: ItemFaction = ItemFaction.NEUTRAL,
    category: ItemCategory = ItemCategory.Item,
    mod: str = "vanilla",
    crated: bool = False,
) -> IconTemplate:
    """Build a template to filter.

    Args:
        code (str): Its code, which tells it apart from the others.
        faction (ItemFaction): Its faction.
        category (ItemCategory): Its category.
        mod (str): Its mod.
        crated (bool): Whether it is crated.

    Returns:
        IconTemplate: The template.
    """
    return IconTemplate(
        code=code,
        faction=faction,
        category=category,
        mod=mod,
        crated=crated,
        resolution=SupportedResolution.R_1080,
        image=np.zeros((32, 32, 3), dtype=np.uint8),
    )


def _filtered_codes(window: DatabaseVisualizerWindow) -> list[str]:
    """Apply the filters to a fixed set of templates.

    Args:
        window (DatabaseVisualizerWindow): The window, with its filters set.

    Returns:
        list[str]: The codes of the templates that pass.
    """
    window.current_templates = MagicMock()
    window.all_templates = list(
        enumerate(
            [
                _template("Rifle"),
                _template("RifleCrate", crated=True),
                _template("Warden", faction=ItemFaction.WARDENS),
                _template("Truck", category=ItemCategory.Vehicle),
                _template("Modded", mod="other"),
            ]
        )
    )
    window._apply_filters()
    return [template.code for _, template in window.filtered_templates]


def test_no_filter_keeps_every_template(visualizer_window: DatabaseVisualizerWindow) -> None:
    """With the filters at their defaults nothing is hidden."""
    assert _filtered_codes(visualizer_window) == [
        "Rifle",
        "RifleCrate",
        "Warden",
        "Truck",
        "Modded",
    ]


def test_code_filter_ignores_case(visualizer_window: DatabaseVisualizerWindow) -> None:
    """Part of the code is enough, in any case."""
    visualizer_window.code_filter.setText("rIfLe")

    assert _filtered_codes(visualizer_window) == ["Rifle", "RifleCrate"]


def test_combo_filters_keep_what_matches(visualizer_window: DatabaseVisualizerWindow) -> None:
    """Each combo keeps only its value."""
    visualizer_window.faction_filter.setCurrentText(ItemFaction.WARDENS.value)
    assert _filtered_codes(visualizer_window) == ["Warden"]

    visualizer_window.faction_filter.setCurrentIndex(0)
    visualizer_window.category_filter.setCurrentText(ItemCategory.Vehicle.value)
    assert _filtered_codes(visualizer_window) == ["Truck"]


def test_crated_filter_separates_crated_from_normal(
    visualizer_window: DatabaseVisualizerWindow,
) -> None:
    """Without "all", choosing crated or normal hides the other kind."""
    visualizer_window.crated_all.setChecked(False)
    visualizer_window.crated_crated.setChecked(True)
    assert _filtered_codes(visualizer_window) == ["RifleCrate"]

    visualizer_window.crated_crated.setChecked(False)
    visualizer_window.crated_normal.setChecked(True)
    assert "RifleCrate" not in _filtered_codes(visualizer_window)
    assert "Rifle" in _filtered_codes(visualizer_window)


@pytest.mark.parametrize("error_type", [RuntimeError, ValueError, FileNotFoundError])
def test_a_failed_reload_is_shown_and_keeps_the_list(
    visualizer_window: DatabaseVisualizerWindow,
    mock_template: IconTemplate,
    error_type: type[Exception],
) -> None:
    """The edit already succeeded, so a failed re-read must not end the action midway."""
    visualizer_window.current_resolution = SupportedResolution.R_1080
    visualizer_window.database_path = "/path/to/db.h5"
    visualizer_window.all_templates = [(0, mock_template)]

    with patch(
        "fs_tools.gui.windows.database_visualizer_window.read_resolution",
        side_effect=error_type("cannot read"),
    ):
        visualizer_window.reload_current_resolution()

    assert visualizer_window.all_templates == [(0, mock_template)]
    assert "cannot read" in visualizer_window.results_label.text()


def test_choosing_a_kind_of_icon_replaces_all(visualizer_window: DatabaseVisualizerWindow) -> None:
    """'All' used to stay checked, and the choice did nothing."""
    visualizer_window.crated_crated.setChecked(True)
    assert not visualizer_window.crated_all.isChecked()

    visualizer_window.crated_crated.setChecked(False)
    assert visualizer_window.crated_all.isChecked()


def test_browse_waits_for_the_database(visualizer_window: DatabaseVisualizerWindow) -> None:
    """A second load would drop the first thread while it runs, and crash."""
    visualizer_window.database_path = "db.h5"
    with patch("fs_tools.gui.windows.database_visualizer_window.DatabaseLoaderWorker"):
        visualizer_window.load_databases()
    assert not visualizer_window.browse_button.isEnabled()

    visualizer_window._on_database_error("broken")
    assert visualizer_window.browse_button.isEnabled()
