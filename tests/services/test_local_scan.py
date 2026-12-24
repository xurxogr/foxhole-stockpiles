"""Tests for the local scan service."""

import asyncio
import threading
from unittest.mock import AsyncMock, MagicMock, patch

from foxhole_stockpiles.services.local_scan import LocalScanService


@patch("foxhole_stockpiles.services.local_scan.OutputCoordinator")
@patch("foxhole_stockpiles.services.local_scan.build_scanner")
def test_scan_routes_to_outputs(mock_build_scanner: MagicMock, mock_oc_cls: MagicMock) -> None:
    """scan() scans the image and dispatches the result to the outputs."""
    scanner = MagicMock()
    stockpile = MagicMock()
    scanner.scan_sync.return_value = stockpile
    mock_build_scanner.return_value = scanner

    coordinator = MagicMock()
    coordinator.handle_output = AsyncMock(return_value=["Stockpile received"])
    mock_oc_cls.return_value = coordinator

    service = LocalScanService(MagicMock())
    result_stockpile, response = service.scan(b"image-bytes")

    assert result_stockpile is stockpile
    assert response == ["Stockpile received"]
    scanner.scan_sync.assert_called_once_with(b"image-bytes", faction=None)
    coordinator.handle_output.assert_awaited_once_with(stockpiles=[stockpile])


@patch("foxhole_stockpiles.services.local_scan.OutputCoordinator")
@patch("foxhole_stockpiles.services.local_scan.build_scanner")
def test_outputs_run_one_scan_at_a_time(_scanner: MagicMock, mock_oc_cls: MagicMock) -> None:
    """The coordinator tracks what is pending, and two threads would lose part of it."""
    running = 0
    most = 0

    async def handle_output(**_kwargs: object) -> None:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.02)
        running -= 1

    mock_oc_cls.return_value.handle_output = handle_output
    service = LocalScanService(MagicMock())
    threads = [threading.Thread(target=service.scan, args=(b"x",)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert most == 1
