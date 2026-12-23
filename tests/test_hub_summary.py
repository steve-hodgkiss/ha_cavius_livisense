"""Hub summary sensors, shaped like a redacted capture from a Stealth4 hub."""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.cavius_livisense import binary_sensor, sensor
from custom_components.cavius_livisense.api import ApiError, AuthError, ConnectionError
from custom_components.cavius_livisense.coordinator import LiviSenseCoordinator

HEALTHY = {"status": "ok", "label": "hub.health.status_ok", "issues": [], "isUpdated": True,
           "unacknowledgedEvents": [], "untestedDevices": [], "devicesWithWarnings": []}


@pytest.fixture
def coordinator(hass):
    client = MagicMock()
    client.profile = AsyncMock(return_value={"hubIds": ["hub"]})
    client.hub = AsyncMock(side_effect=lambda hub_id: {
        "id": hub_id, "model": "Stealth4", "state": {"alarm": None, "status": "online", "mode": "disarm"},
        "extras": {"lastTestedAt": "2026-01-02T09:00:00.500Z", "lastFireDrillAt": None, "lastHushedFireAlarmAt": None},
        "devices": [{"id": "remote", "model": "REMOTECAVIUS", "lastTestedAt": "2026-01-02T10:00:00.400+01:00",
                     "extras": {"lastTestResult": "passed"},
                     "state": {"alarm": None, "warning": None, "batteryLevel": None, "signalStrength": None}}]})
    client.health = AsyncMock(return_value=HEALTHY)
    client.unacknowledged_alarms = AsyncMock(return_value=[])
    client.activity = AsyncMock(return_value=[])
    return LiviSenseCoordinator(hass, client)


async def test_captured_values(coordinator):
    await coordinator.async_refresh()
    assert sensor.LastTested(coordinator, "hub").native_value == datetime(2026, 1, 2, 9, 0, 0, 500000, UTC)
    assert sensor.LastTested(coordinator, "hub", "remote").native_value == datetime(2026, 1, 2, 9, 0, 0, 400000, UTC)
    assert sensor.LastTestResult(coordinator, "hub", "remote").native_value == "passed"
    assert sensor.LastHushedAlarm(coordinator, "hub").native_value is None
    assert sensor.UnacknowledgedAlarms(coordinator, "hub").native_value == 0
    assert binary_sensor.HubHealth(coordinator, "hub").is_on is False


async def test_unacknowledged_count_excludes_retained_fire(coordinator):
    """The alarm logic keeps acknowledged fires; the count must not."""
    entity = sensor.UnacknowledgedAlarms(coordinator, "hub")
    assert entity.native_value is None
    coordinator.client.unacknowledged_alarms.return_value = [{"id": "a", "code": 1110}, {"id": "b", "code": 1130}]
    await coordinator.async_refresh()
    assert entity.native_value == 2
    coordinator.client.unacknowledged_alarms.return_value = []
    coordinator.request_alarm_reconciliation()
    await coordinator.async_refresh()
    assert coordinator.alarm_events["hub"]
    assert entity.native_value == 0


@pytest.mark.parametrize(("changes", "expected"), [
    ({"issues": [{}]}, True), ({"untestedDevices": [{}]}, True), ({"devicesWithWarnings": [{}, {}]}, True),
    ({"status": "other"}, None), ({"issues": None}, None), ({"issues": None, "untestedDevices": [{}]}, True),
])
async def test_health_problem(coordinator, changes, expected):
    coordinator.client.health.return_value = HEALTHY | changes
    await coordinator.async_refresh()
    entity = binary_sensor.HubHealth(coordinator, "hub")
    assert entity.is_on is expected
    if "devicesWithWarnings" in changes:
        assert entity.extra_state_attributes == {"issues": 0, "untested_devices": 0, "devices_with_warnings": 2}


async def test_health_is_polled_rarely_and_failure_is_optional(coordinator, freezer):
    freezer.move_to("2026-01-02T12:00:00Z")
    entity = binary_sensor.HubHealth(coordinator, "hub")
    health = coordinator.client.health
    for _ in range(6):
        await coordinator.async_refresh()
        freezer.tick(timedelta(minutes=5))
    assert health.await_count == 1
    for error in (ApiError(), ConnectionError()):
        health.side_effect = error
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert entity.is_on is None
    health.side_effect = None
    await coordinator.async_refresh()
    assert health.await_count == 4
    assert entity.is_on is False


async def test_health_rejecting_credentials_fails_the_update(coordinator):
    coordinator.client.health.side_effect = AuthError()
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
