"""Shared lifecycle of an input method that runs on a hotkey or as a monitor."""

import logging

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from foxhole_stockpiles.enums.capture_mode import CaptureMode
from foxhole_stockpiles.gui.controllers.pipeline_host import PipelineHost
from foxhole_stockpiles.gui.utils.clipboard_monitor_worker import ClipboardMonitorWorker
from foxhole_stockpiles.gui.utils.clipboard_scan_worker import ClipboardScanWorker
from foxhole_stockpiles.gui.utils.sav_monitor_worker import SavMonitorWorker
from foxhole_stockpiles.gui.utils.sav_scan_worker import SavScanWorker
from foxhole_stockpiles.i18n import t

logger = logging.getLogger(__name__)

# How long to wait, when the application quits, for a send that is under way.
WORKER_WAIT_MS = 10_000


class MonitorPipeline(QObject):
    """Run one input method in manual (hotkey) or monitor (polling) mode.

    Subclasses set the class attributes below, read their mode from settings,
    and build their workers.
    """

    output_failed = Signal(str, str, int)  # OnOutputFailure, from the thread of a worker

    _log_tag = ""
    _monitor_name = ""
    _armed_key = ""
    _disarmed_key = ""
    _monitor_started_key = ""
    _monitor_stopped_key = ""
    _error_key = ""

    def __init__(self, host: PipelineHost, parent: QWidget) -> None:
        """Initialize the pipeline in manual mode.

        Args:
            host (PipelineHost): The widget this pipeline reports to.
            parent (QWidget): Owner of this pipeline and parent of its dialogs.
        """
        super().__init__(parent)
        self._host = host
        self._parent = parent
        self.mode = CaptureMode.MANUAL
        self.listening = False
        self.monitoring = False
        self._scan_worker: SavScanWorker | ClipboardScanWorker | None = None
        self._monitor_worker: SavMonitorWorker | ClipboardMonitorWorker | None = None
        self._restart_monitor = False
        self.output_failed.connect(host.on_output_failure)

    def _read_mode(self) -> CaptureMode:
        """Read the configured mode from settings.

        Returns:
            CaptureMode: The configured mode.

        Raises:
            NotImplementedError: If the subclass does not override this.
        """
        raise NotImplementedError

    def start_monitor(self) -> None:
        """Start polling for changes.

        Raises:
            NotImplementedError: If the subclass does not override this.
        """
        raise NotImplementedError

    def apply_mode(self) -> None:
        """Read the configured mode and reconfigure the method.

        Switching mode stops any active listening/monitoring so the method never
        has two pipelines running at once.
        """
        try:
            mode = self._read_mode()
        except Exception as e:  # noqa: BLE001 - default to manual if settings fail to load
            logger.warning("Could not read %s mode: %s", self._monitor_name, e)
            mode = CaptureMode.MANUAL

        if mode != self.mode:
            if self._host.is_active():
                self._host.stop_all()
            self.mode = mode

        self._host.refresh_controls()

    def arm(self, key: str) -> None:
        """Mark the hotkey as armed and report it.

        Args:
            key (str): The hotkey bound to this method.
        """
        self.listening = True
        logger.info("%s hotkey armed (hotkey: %s)", self._log_tag, key)
        self._host.feed(t(self._armed_key, hotkey=key))

    def disarm(self) -> None:
        """Mark the hotkey as no longer armed and report it, if it was armed."""
        if self.listening:
            self.listening = False
            self._host.feed(t(self._disarmed_key))

    def stop_monitor(self) -> None:
        """Stop polling for changes."""
        if self._monitor_worker:
            logger.info("Stopping %s monitor...", self._monitor_name)
            self._monitor_worker.stop()

        self.monitoring = False
        self._restart_monitor = False
        self._host.refresh_controls()
        self._host.feed(t(self._monitor_stopped_key))

    def shutdown(self) -> None:
        """Stop the workers and wait for them."""
        self.listening = False
        self._restart_monitor = False

        if self._monitor_worker and self._monitor_worker.isRunning():
            self._monitor_worker.stop()
            self._monitor_worker.wait(WORKER_WAIT_MS)

        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.wait(WORKER_WAIT_MS)

    def _scan_running(self) -> bool:
        """Return whether a one-shot scan is in progress.

        Returns:
            bool: True if a scan worker is running.
        """
        return self._scan_worker is not None and self._scan_worker.isRunning()

    def _monitor_running(self) -> bool:
        """Return whether a monitor thread is still alive.

        Returns:
            bool: True if a monitor worker is running.
        """
        return self._monitor_worker is not None and self._monitor_worker.isRunning()

    def _start_when_stopped(self) -> bool:
        """Leave the start for later if the previous monitor is still stopping.

        Returns:
            bool: True if there is nothing to start now.
        """
        if not self._monitor_running():
            return False
        if self.monitoring:
            return True
        logger.info("The %s monitor starts once the previous one stops", self._monitor_name)
        self._restart_monitor = True
        self.monitoring = True
        self._host.refresh_controls()
        return True

    def _mark_monitoring(self) -> None:
        """Flag the monitor as running and report it."""
        self.monitoring = True
        self._host.refresh_controls()
        self._host.feed(t(self._monitor_started_key))

    def _launch_scan(self, worker: SavScanWorker | ClipboardScanWorker) -> None:
        """Connect the signals every scan worker shares and start it.

        Args:
            worker (SavScanWorker | ClipboardScanWorker): The worker to start.
        """
        self._scan_worker = worker
        worker.error.connect(self._on_error)
        worker.output_response.connect(self._host.on_output_response)
        # The one of QThread: dropping the worker before its thread ends would crash.
        worker.finished.connect(self._on_scan_finished)
        worker.start()

    def _launch_monitor(self, worker: SavMonitorWorker | ClipboardMonitorWorker) -> None:
        """Connect the signals every monitor worker shares and start it.

        Args:
            worker (SavMonitorWorker | ClipboardMonitorWorker): The worker to start.
        """
        self._monitor_worker = worker
        worker.error.connect(self._on_error)
        worker.output_response.connect(self._host.on_output_response)
        worker.finished.connect(self._on_monitor_finished)
        worker.start()

    def _on_scan_finished(self) -> None:
        """Forget the one-shot scan worker once its thread ended."""
        self._scan_worker = None

    def _on_monitor_finished(self) -> None:
        """Forget the monitor once its thread ended, and start the next one if asked."""
        if self.sender() is not self._monitor_worker:
            return
        self._monitor_worker = None
        self.monitoring = False
        if self._restart_monitor:
            self._restart_monitor = False
            self.start_monitor()
        self._host.refresh_controls()

    def _on_error(self, error_msg: str) -> None:
        """Log and report a processing error.

        Args:
            error_msg (str): Error message.
        """
        logger.error("[%s] %s", self._log_tag, error_msg)
        self._host.feed(t(self._error_key, error=error_msg))
