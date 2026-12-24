"""Capture control panel: screenshot capture + local scanning, plus SAV tools.

Replaces the former server control panel. Instead of starting a REST server, the
panel runs the OCR engine in-process: a global hotkey (or the *Scan a file* menu
action) captures the Foxhole window, scans it locally, and routes the result to
the configured output handlers.
"""

import json
import logging
from collections.abc import Callable
from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from foxhole_stockpiles.core.settings.app_settings import AppSettings
from foxhole_stockpiles.enums.capture_mode import CaptureMode
from foxhole_stockpiles.gui.controllers.clip_pipeline import ClipPipeline
from foxhole_stockpiles.gui.controllers.ocr_pipeline import OcrPipeline
from foxhole_stockpiles.gui.controllers.sav_pipeline import SavPipeline
from foxhole_stockpiles.gui.utils.capture_availability import (
    capture_fingerprint,
    catalog_available,
    database_available,
    sav_file_available,
)
from foxhole_stockpiles.gui.utils.hotkey_listener import (
    HotkeyListener,
    global_hotkeys_supported,
    to_global_hotkey,
)
from foxhole_stockpiles.i18n import on_language_changed, t

logger = logging.getLogger(__name__)


class CapturePanel(QWidget):
    """Panel for capturing screenshots, scanning them locally, and SAV tools."""

    capture_triggered = Signal()
    sav_capture_triggered = Signal()
    clip_capture_triggered = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize the capture control panel.

        Args:
            parent (QWidget | None): Parent widget. Defaults to None.
        """
        super().__init__(parent)
        self.capturing = False
        # One listener dispatches every configured hotkey method (OCR / manual
        # SAV / manual clipboard) — a single OS keyboard hook, not one per method.
        self._hotkey_listener: HotkeyListener | None = None
        # Global hotkeys only work on Windows with the capture extra; when
        # unavailable, the hotkey-driven methods are disabled.
        self._hotkeys_available = global_hotkeys_supported()

        self.ocr_pipeline = OcrPipeline(host=self, parent=self)
        self.sav_pipeline = SavPipeline(host=self, parent=self)
        self.clip_pipeline = ClipPipeline(host=self, parent=self)

        # Tracks whether the "no method configured" hint has been shown so it is
        # not repeated on every settings refresh while still unconfigured.
        self._get_started_shown = False
        self._applied_settings = self._read_fingerprint()

        self.init_ui()

        if not self._hotkeys_available:
            logger.warning(
                "Global hotkeys require Windows with the 'capture' extra installed; "
                "screenshot and manual-SAV capture are disabled. Use the Windows "
                "build for hotkeys, or the File menu / SAV monitor mode instead."
            )

        # Run the capture-and-scan on the GUI thread when a hotkey fires.
        self.capture_triggered.connect(self.ocr_pipeline.on_capture_triggered)
        self.sav_capture_triggered.connect(self.sav_pipeline.on_capture_triggered)
        self.clip_capture_triggered.connect(self.clip_pipeline.on_capture_triggered)

        # Connect to language changes with cleanup on destruction
        on_language_changed(self._on_language_changed)

        # On first run nothing is configured yet; point the user at Settings.
        self._maybe_prompt_setup()

    def _stop_all_workers(self) -> None:
        """Stop the hotkey listener and all SAV/clipboard workers; wait for them."""
        if self._hotkey_listener is not None:
            self._hotkey_listener.stop()
            self._hotkey_listener = None
        self.capturing = False

        self.ocr_pipeline.shutdown()
        self.sav_pipeline.shutdown()
        self.clip_pipeline.shutdown()

    def _on_language_changed(self, _language: str) -> None:
        """Handle language change event.

        Args:
            _language: The new language code (unused).
        """
        self.retranslate()

    def init_ui(self) -> None:
        """Initialize the user interface."""
        layout = QVBoxLayout(self)

        # Top section: a single control that enables/disables every configured
        # input method at once, plus one read-only status group per method
        # (OCR / SAV / Clipboard) showing its key, "monitoring", or that it is
        # not configured.
        top_layout = QHBoxLayout()
        top_layout.addWidget(self._build_controls_group(), 1)
        self.capture_group, self.ocr_status = self._build_status_group()
        self.sav_group, self.sav_status = self._build_status_group()
        self.clip_group, self.clip_status = self._build_status_group()
        top_layout.addWidget(self.capture_group, 1)
        top_layout.addWidget(self.sav_group, 1)
        top_layout.addWidget(self.clip_group, 1)
        layout.addLayout(top_layout)

        layout.addWidget(self._build_logs_group(), 1)

        self.retranslate()
        self.sav_pipeline.apply_mode()
        self.clip_pipeline.apply_mode()

    def _build_controls_group(self) -> QGroupBox:
        """Build the single button that governs all configured methods.

        Returns:
            QGroupBox: The controls group box.
        """
        self.controls_group = QGroupBox("")
        self.controls_group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        controls_layout = QVBoxLayout(self.controls_group)
        self.start_stop_button = QPushButton("")
        self.start_stop_button.clicked.connect(self.toggle_all)
        controls_layout.addWidget(self.start_stop_button)
        return self.controls_group

    @staticmethod
    def _build_status_group() -> tuple[QGroupBox, QLabel]:
        """Build the group showing the status of one capture method.

        Returns:
            tuple[QGroupBox, QLabel]: The group box and its status label.
        """
        group = QGroupBox("")
        group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        status = QLabel("")
        QVBoxLayout(group).addWidget(status)
        return group, status

    def _build_logs_group(self) -> QGroupBox:
        """Build the activity feed group.

        A plain, read-only text view of friendly, user-facing messages — not
        the technical log, which still flows through `logging` to wherever
        the user configured it. Always shown; fills the space under the
        fixed-height status groups.

        Returns:
            QGroupBox: The activity feed group box.
        """
        self.logs_group = QGroupBox("")
        logs_layout = QVBoxLayout()
        self.logs_group.setLayout(logs_layout)

        self.activity_feed = QPlainTextEdit()
        self.activity_feed.setReadOnly(True)
        # Cap the buffer so a long-running session does not grow unbounded.
        self.activity_feed.setMaximumBlockCount(1000)
        self.activity_feed.setStyleSheet(
            "QPlainTextEdit { background-color: #1E1E1E; color: #DDDDDD; }"
        )
        logs_layout.addWidget(self.activity_feed)

        log_controls = QHBoxLayout()
        self.clear_logs_button = QPushButton("")
        self.clear_logs_button.clicked.connect(self.clear_logs)
        log_controls.addStretch()
        log_controls.addWidget(self.clear_logs_button)
        logs_layout.addLayout(log_controls)

        return self.logs_group

    def refresh_db_info(self) -> None:
        """Apply the settings again, restarting what is running if they changed."""
        was_active = self.is_active()
        changed = self._apply_changed_settings()
        self.refresh_controls()
        self._maybe_prompt_setup()
        if changed and was_active:
            self._start_all()

    def _apply_changed_settings(self) -> bool:
        """Stop and set up again the input methods, only if their settings changed.

        The services keep what an output still has to receive, which setting them up
        again loses.

        Returns:
            bool: Whether the settings changed.
        """
        applied = self._read_fingerprint()
        if applied is not None and applied == self._applied_settings:
            return False
        self._applied_settings = applied
        if self.is_active():
            self.stop_all()
        self.ocr_pipeline.reset_service()
        self.clip_pipeline.reset_service()
        self.sav_pipeline.apply_mode()
        self.clip_pipeline.apply_mode()
        return True

    @staticmethod
    def _read_fingerprint() -> tuple[object, ...] | None:
        """Identify the settings that are saved now.

        Returns:
            tuple[object, ...] | None: What identifies them, or None if they cannot be read.
        """
        try:
            return capture_fingerprint(AppSettings())
        except Exception as e:  # noqa: BLE001 - a broken file is reported where it is used
            logger.warning("Could not read the settings: %s", e)
            return None

    def is_active(self) -> bool:
        """Return whether any input method is currently running.

        Returns:
            bool: True if a hotkey listener or monitor is active.
        """
        return (
            self.capturing
            or self.sav_pipeline.listening
            or self.sav_pipeline.monitoring
            or self.clip_pipeline.listening
            or self.clip_pipeline.monitoring
        )

    def _ocr_ready(self, settings: AppSettings) -> bool:
        """Return whether screenshots can be captured.

        Args:
            settings (AppSettings): The settings to evaluate.

        Returns:
            bool: True if there is a database and a key that works here.
        """
        return (
            database_available(settings)
            and bool(settings.scanner.capture_key)
            and self._hotkeys_available
        )

    def _sav_ready(self, settings: AppSettings) -> bool:
        """Return whether the SAV method can run in its mode.

        Args:
            settings (AppSettings): The settings to evaluate.

        Returns:
            bool: True if there is a file to monitor, or a key that works here.
        """
        if self.sav_pipeline.mode == CaptureMode.MONITOR:
            return sav_file_available(settings)
        return bool(settings.sav_processing.sav_capture_key) and self._hotkeys_available

    def _clip_ready(self, settings: AppSettings) -> bool:
        """Return whether the clipboard method can run in its mode.

        Args:
            settings (AppSettings): The settings to evaluate.

        Returns:
            bool: True if there is a catalog, and a key that works here unless it monitors.
        """
        if not catalog_available(settings):
            return False
        if self.clip_pipeline.mode == CaptureMode.MONITOR:
            return True
        return bool(settings.clipboard.clip_capture_key) and self._hotkeys_available

    @staticmethod
    def _status_text(ready: bool, mode: CaptureMode, key: str | None, configured: bool) -> str:
        """Describe the state of an input method.

        Args:
            ready (bool): Whether it can run.
            mode (CaptureMode): Its mode.
            key (str | None): Its hotkey, if it has one.
            configured (bool): Whether the files it needs are set.

        Returns:
            str: Its key, "monitoring", "unavailable" or "not configured".
        """
        if ready:
            monitors = mode == CaptureMode.MONITOR
            return t("server_panel.status_monitoring") if monitors else str(key)
        if configured and key and mode == CaptureMode.MANUAL:
            return t("server_panel.status_unavailable")
        return t("server_panel.status_not_configured")

    def refresh_controls(self) -> None:
        """Refresh the per-method status labels and the single Start/Stop button.

        The button is labelled for its next action (start vs stop) and enabled
        when at least one method is usable or something is already running.
        """
        try:
            settings: AppSettings | None = AppSettings()
        except Exception:  # noqa: BLE001 - keep the UI responsive if settings fail
            settings = None

        if settings is not None:
            self.ocr_status.setText(
                self._status_text(
                    ready=self._ocr_ready(settings),
                    mode=CaptureMode.MANUAL,
                    key=settings.scanner.capture_key,
                    configured=database_available(settings),
                )
            )
            self.sav_status.setText(
                self._status_text(
                    ready=self._sav_ready(settings),
                    mode=self.sav_pipeline.mode,
                    key=settings.sav_processing.sav_capture_key,
                    configured=True,
                )
            )
            self.clip_status.setText(
                self._status_text(
                    ready=self._clip_ready(settings),
                    mode=self.clip_pipeline.mode,
                    key=settings.clipboard.clip_capture_key,
                    configured=catalog_available(settings),
                )
            )
            any_usable = self._any_method_usable(settings)
        else:
            unset = t("server_panel.status_not_configured")
            self.ocr_status.setText(unset)
            self.sav_status.setText(unset)
            self.clip_status.setText(unset)
            any_usable = False

        active = self.is_active()
        self.start_stop_button.setText(
            t("server_panel.stop_all") if active else t("server_panel.start_all")
        )
        self.start_stop_button.setEnabled(any_usable or active)

    def toggle_all(self) -> None:
        """Enable or disable every configured input method with one action."""
        if self.is_active():
            self.stop_all()
        else:
            self._start_all()

    def _collect_hotkeys(
        self, settings: AppSettings
    ) -> list[tuple[str, Callable[[], None], Callable[[str], None]]]:
        """Collect the hotkey of every configured key-driven method.

        A key that cannot be used is reported, and does not stop the other methods.

        Args:
            settings (AppSettings): The current app settings.

        Returns:
            list[tuple[str, Callable[[], None], Callable[[str], None]]]: For each method,
                its key, what the key calls, and what to call once it is listening.
        """
        methods = (
            (
                self._ocr_ready(settings),
                settings.scanner.capture_key,
                self.capture_triggered.emit,
                self._arm_capture,
            ),
            (
                self.sav_pipeline.mode == CaptureMode.MANUAL and self._sav_ready(settings),
                settings.sav_processing.sav_capture_key,
                self.sav_capture_triggered.emit,
                self.sav_pipeline.arm,
            ),
            (
                self.clip_pipeline.mode == CaptureMode.MANUAL and self._clip_ready(settings),
                settings.clipboard.clip_capture_key,
                self.clip_capture_triggered.emit,
                self.clip_pipeline.arm,
            ),
        )
        hotkeys: list[tuple[str, Callable[[], None], Callable[[str], None]]] = []
        for ready, key, trigger, arm in methods:
            if not ready or not key:
                continue
            try:
                to_global_hotkey(key)
            except ValueError as e:
                logger.error("%s", e)
                self.feed(t("activity.hotkey_unusable", hotkey=key))
                continue
            hotkeys.append((key, trigger, arm))
        return hotkeys

    def _arm_capture(self, key: str) -> None:
        """Mark the screenshot hotkey as armed and report it.

        Args:
            key (str): The hotkey bound to the screenshot capture.
        """
        self.capturing = True
        logger.info("Capture armed (hotkey: %s)", key)
        self.feed(t("activity.capture_started", hotkey=key))

    def _start_all(self) -> None:
        """Arm one hotkey listener for all key methods, then start any monitors."""
        self._apply_changed_settings()
        try:
            settings = AppSettings()
        except Exception as e:  # noqa: BLE001 - surface config errors in the log
            logger.error("Cannot read settings to start capture: %s", e)
            self.feed(t("activity.start_error", error=str(e)))
            return

        # Collect the bindings for every configured key-driven method into one
        # listener (a single OS hook), noting what to announce once it starts.
        hotkeys = self._collect_hotkeys(settings)

        if hotkeys:
            try:
                self._hotkey_listener = HotkeyListener([(key, call) for key, call, _ in hotkeys])
                self._hotkey_listener.start()
            except (RuntimeError, ValueError) as e:
                logger.error("Could not start hotkey listener: %s", e)
                self.feed(t("activity.start_error", error=str(e)))
                self._hotkey_listener = None
                hotkeys = []

        for key, _, arm in hotkeys:
            arm(key)

        # Monitors are independent pollers, not hotkey listeners.
        if self.sav_pipeline.mode == CaptureMode.MONITOR and self._sav_ready(settings):
            self.sav_pipeline.start_monitor()
        if self.clip_pipeline.mode == CaptureMode.MONITOR and self._clip_ready(settings):
            self.clip_pipeline.start_monitor()

        self.refresh_controls()

    def stop_all(self) -> None:
        """Stop the shared hotkey listener and any running monitors."""
        if self._hotkey_listener is not None:
            self._hotkey_listener.stop()
            self._hotkey_listener = None

        if self.capturing:
            self.capturing = False
            self.feed(t("activity.capture_stopped"))
        self.sav_pipeline.disarm()
        self.clip_pipeline.disarm()

        if self.sav_pipeline.monitoring:
            self.sav_pipeline.stop_monitor()
        if self.clip_pipeline.monitoring:
            self.clip_pipeline.stop_monitor()

        self.refresh_controls()

    # ==================== Activity feed ====================

    def feed(self, message: str) -> None:
        """Append a timestamped, user-facing line to the activity feed.

        Args:
            message (str): The friendly message to show.
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.activity_feed.appendPlainText(f"[{timestamp}] {message}")

    def feed_detail(self, message: str) -> None:
        """Append an indented detail line (e.g. one scanned structure).

        Args:
            message (str): The detail line to show, indented under a summary.
        """
        self.activity_feed.appendPlainText(f"    {message}")

    def on_output_response(self, response: object) -> None:
        """Write the first return/webhook handler's response to the feed.

        Args:
            response (object): The output coordinator's response — a list of
                webhook messages (one line each), a dict (return / sheets)
                rendered as JSON text, or None when nothing was returned.
        """
        if response is None:
            return
        if isinstance(response, list):
            for message in response:
                self.feed(t("activity.output_response", text=str(message)))
        elif isinstance(response, dict):
            text = json.dumps(response, ensure_ascii=False)
            self.feed(t("activity.output_response", text=text))
        else:
            self.feed(t("activity.output_response", text=str(response)))

    def on_output_failure(self, name: str, error: str, pending: int) -> None:
        """Show that an output failed.

        Args:
            name (str): The name of the output.
            error (str): Why it failed, or empty if its response says it.
            pending (int): How many stockpiles it still has to receive.
        """
        if error:
            self.feed(t("activity.output_error", name=name, error=error))
        if pending:
            self.feed(t("activity.output_pending", name=name, count=pending))

    def _any_method_usable(self, settings: AppSettings) -> bool:
        """Return whether at least one input method is ready to run.

        Args:
            settings (AppSettings): The settings to evaluate.

        Returns:
            bool: True if screenshot, SAV, or clipboard capture can run.
        """
        return self._ocr_ready(settings) or self._sav_ready(settings) or self._clip_ready(settings)

    def _maybe_prompt_setup(self) -> None:
        """Show a one-time 'no method configured' hint when nothing is usable.

        When the user goes from *nothing configured* to *a method configured*,
        the feed is cleared so the now-stale get-started hint (and any earlier
        "not ready" noise) does not linger and confuse them. Changing settings
        that were already usable leaves the feed untouched.
        """
        try:
            settings = AppSettings()
        except Exception:  # noqa: BLE001 - if settings can't load, stay quiet
            return

        if self._any_method_usable(settings):
            # Only wipe on the unconfigured -> configured transition, i.e. when
            # the get-started hint had been shown. Edits to an already-usable
            # setup keep their activity history.
            if self._get_started_shown:
                self.clear_logs()
                self._get_started_shown = False
            return

        if not self._get_started_shown:
            has_key = (
                settings.scanner.capture_key
                or settings.sav_processing.sav_capture_key
                or settings.clipboard.clip_capture_key
            )
            hotkeys_missing = has_key and not self._hotkeys_available
            self.feed(
                t("activity.hotkeys_unavailable" if hotkeys_missing else "activity.get_started")
            )
            self._get_started_shown = True

    def clear_logs(self) -> None:
        """Clear the activity feed."""
        self.activity_feed.clear()

    def retranslate(self) -> None:
        """Update all translatable strings."""
        self.controls_group.setTitle(t("server_panel.controls_group_title"))
        self.capture_group.setTitle(t("server_panel.capture_group_title"))
        self.sav_group.setTitle(t("server_panel.sav_group_title"))
        self.clip_group.setTitle(t("server_panel.clip_group_title"))

        # The button label and per-method status strings are translatable.
        self.refresh_controls()

        self.activity_feed.setPlaceholderText(t("activity.feed_placeholder"))
        self.clear_logs_button.setText(t("common.clear_logs"))
