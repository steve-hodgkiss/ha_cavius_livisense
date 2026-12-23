"""Documented diagnostic values for hubs and detectors."""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DRILL_STATES, FIRE_DETECTOR_MODELS, SUPPORTED_MODELS, WARNINGS
from .coordinator import CaviusConfigEntry, LiviSenseCoordinator
from .entity import CaviusEntity, CaviusOnlineEntity

# Entities only read coordinator data, so updates need no limit.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CaviusConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add current entities, then any device that appears later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        entities: list[CaviusEntity] = []
        for hub_id, item in (coordinator.data or {}).items():
            if hub_id not in known:
                known.add(hub_id)
                entities += [LastUpdate(coordinator, hub_id), LastWebSocketMessage(coordinator, hub_id),
                             HubDrillState(coordinator, hub_id), LastFireDrill(coordinator, hub_id),
                             LastTested(coordinator, hub_id), LastHushedAlarm(coordinator, hub_id),
                             UnacknowledgedAlarms(coordinator, hub_id)]
            for device in item["hub"].get("devices", []):
                if (not isinstance(device, dict) or device.get("model") not in SUPPORTED_MODELS
                        or not isinstance(device.get("id"), str) or device["id"] in known):
                    continue
                known.add(device["id"])
                entities += [LastUpdate(coordinator, hub_id, device["id"]),
                             DeviceWarning(coordinator, hub_id, device["id"]),
                             LastTested(coordinator, hub_id, device["id"]),
                             LastTestResult(coordinator, hub_id, device["id"])]
                if device["model"] in FIRE_DETECTOR_MODELS:
                    entities.append(SignalStrength(coordinator, hub_id, device["id"]))
        if entities:
            async_add_entities(entities)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


def _unix_datetime(value: Any) -> datetime | None:
    """Convert unix seconds, rejecting anything that is not a finite number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _iso_datetime(value: Any) -> datetime | None:
    """Convert an ISO string that carries a time zone."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (ValueError, OverflowError):
        return None


class LastUpdate(CaviusOnlineEntity, SensorEntity):
    """When the cloud last updated the hub or device record."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_cloud_update"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str | None = None) -> None:
        super().__init__(coordinator, hub_id, device_id, "last_cloud_update")

    @property
    def native_value(self) -> datetime | None:
        return _unix_datetime(self.record_state.get("updatedAt"))


class LastWebSocketMessage(CaviusEntity, SensorEntity):
    """When the event stream last delivered a message."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # Changes on every message, so new installations opt in.
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "last_websocket_message"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "last_websocket_message")

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_websocket_message


class HubDrillState(CaviusOnlineEntity, SensorEntity):
    """Fire drill lifecycle from live events."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = list(DRILL_STATES.values())
    _attr_translation_key = "fire_drill_state"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "fire_drill_state")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.drill_states.get(self.hub_id)


class LastFireDrill(CaviusOnlineEntity, SensorEntity):
    """Last fire drill time reported by the cloud."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_fire_drill"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "last_fire_drill")

    @property
    def native_value(self) -> datetime | None:
        extras = self.record.get("extras")
        return _iso_datetime(extras.get("lastFireDrillAt")) if isinstance(extras, dict) else None


class LastHushedAlarm(CaviusOnlineEntity, SensorEntity):
    """When a fire alarm was last hushed. Only null has been captured."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "last_hushed_alarm"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "last_hushed_alarm")

    @property
    def native_value(self) -> datetime | None:
        extras = self.record.get("extras")
        return _iso_datetime(extras.get("lastHushedFireAlarmAt")) if isinstance(extras, dict) else None


class UnacknowledgedAlarms(CaviusOnlineEntity, SensorEntity):
    """How many alarms still need acknowledging in the app."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "unacknowledged_alarms"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "unacknowledged_alarms")

    @property
    def native_value(self) -> int | None:
        return self.coordinator.unacknowledged.get(self.hub_id)


class LastTested(CaviusOnlineEntity, SensorEntity):
    """When the whole system, or one device, was last tested."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_tested"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str | None = None) -> None:
        super().__init__(coordinator, hub_id, device_id, "last_tested")

    @property
    def native_value(self) -> datetime | None:
        source = self.record if self.device_id else self.record.get("extras")
        return _iso_datetime(source.get("lastTestedAt")) if isinstance(source, dict) else None


class LastTestResult(CaviusOnlineEntity, SensorEntity):
    """Result text of the last test. Only "passed" has been captured."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_test_result"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str) -> None:
        super().__init__(coordinator, hub_id, device_id, "last_test_result")

    @property
    def native_value(self) -> str | None:
        extras = self.record.get("extras")
        result = extras.get("lastTestResult") if isinstance(extras, dict) else None
        return result if isinstance(result, str) and result else None


class DeviceWarning(CaviusOnlineEntity, SensorEntity):
    """The single warning the cloud currently reports for a device."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = list(WARNINGS.values())
    _attr_translation_key = "warning"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str) -> None:
        super().__init__(coordinator, hub_id, device_id, "warning")

    @property
    def native_value(self) -> str | None:
        state = self.record_state
        if "warning" not in state:
            return None
        warning = state["warning"]
        return WARNINGS.get(warning) if warning is None or isinstance(warning, str) else None


class SignalStrength(CaviusOnlineEntity, SensorEntity):
    """Cloud reported value. Its scale is undocumented, so no unit is claimed."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # Null on every captured Stealth4 hub, so new installations opt in.
    _attr_entity_registry_enabled_default = False
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "signal_strength"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str) -> None:
        super().__init__(coordinator, hub_id, device_id, "signal_strength")

    @property
    def native_value(self) -> float | None:
        value = self.record_state.get("signalStrength")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        return value
