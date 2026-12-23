"""Alarm, fault and connectivity binary sensors."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import FIRE_DETECTOR_MODELS, SUPPORTED_MODELS
from .coordinator import CaviusConfigEntry, LiviSenseCoordinator
from .entity import CaviusEntity, CaviusOnlineEntity

# Entities only read coordinator data, so updates need no limit.
PARALLEL_UPDATES = 0

# Flags the cloud states explicitly in the device's warning field.
WARNING_FLAGS = {"battery": "lowBattery", "signal": "signalLost"}

# Attribute names for the lists in the hub health response.
HEALTH_LISTS = {
    "issues": "issues",
    "untested_devices": "untestedDevices",
    "devices_with_warnings": "devicesWithWarnings",
}

FLAGS: dict[str, BinarySensorEntityDescription] = {
    description.key: description
    for description in (
        BinarySensorEntityDescription(
            key="smoke", translation_key="smoke_alarm", device_class=BinarySensorDeviceClass.SMOKE),
        BinarySensorEntityDescription(
            key="heat", translation_key="heat_alarm", device_class=BinarySensorDeviceClass.HEAT),
        BinarySensorEntityDescription(
            key="battery", translation_key="battery_low", device_class=BinarySensorDeviceClass.BATTERY,
            entity_category=EntityCategory.DIAGNOSTIC),
        BinarySensorEntityDescription(
            key="signal", translation_key="signal_loss", device_class=BinarySensorDeviceClass.PROBLEM,
            entity_category=EntityCategory.DIAGNOSTIC),
        BinarySensorEntityDescription(
            key="trouble", translation_key="sensor_trouble", device_class=BinarySensorDeviceClass.PROBLEM,
            entity_category=EntityCategory.DIAGNOSTIC),
    )
}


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
                entities += [HubOnline(coordinator, hub_id), WebSocketConnectivity(coordinator, hub_id),
                             HubHealth(coordinator, hub_id)]
            for device in item["hub"].get("devices", []):
                if (not isinstance(device, dict) or device.get("model") not in SUPPORTED_MODELS
                        or not isinstance(device.get("id"), str) or device["id"] in known):
                    continue
                known.add(device["id"])
                if device["model"] in FIRE_DETECTOR_MODELS:
                    keys = ("heat" if device["model"] == "HEATCAVIUS" else "smoke", "battery", "signal", "trouble")
                else:
                    keys = ("battery",)
                entities += [DetectorFlag(coordinator, hub_id, device["id"], key) for key in keys]
        if entities:
            async_add_entities(entities)

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class HubOnline(CaviusEntity, BinarySensorEntity):
    """Whether the cloud reports the hub online."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "connectivity"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "connectivity")

    @property
    def available(self) -> bool:
        return super().available and self.hub_status is not None

    @property
    def is_on(self) -> bool:
        return self.hub_status == "online"


class WebSocketConnectivity(CaviusEntity, BinarySensorEntity):
    """Whether the cloud event stream is connected."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "websocket_connectivity"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "websocket_connectivity")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.websocket_connected


class HubHealth(CaviusOnlineEntity, BinarySensorEntity):
    """Whether the cloud lists anything that needs attention."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "health_problem"

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str) -> None:
        super().__init__(coordinator, hub_id, None, "health_problem")

    def _counts(self) -> dict[str, int]:
        health = self.coordinator.health.get(self.hub_id, {})
        return {name: len(health[key]) for name, key in HEALTH_LISTS.items()
                if isinstance(health.get(key), list)}

    @property
    def is_on(self) -> bool | None:
        counts = self._counts()
        if any(counts.values()):
            return True
        healthy = self.coordinator.health.get(self.hub_id, {}).get("status") == "ok"
        return False if healthy and len(counts) == len(HEALTH_LISTS) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._counts()


class DetectorFlag(CaviusOnlineEntity, BinarySensorEntity):
    """Read-only detector alarm or diagnostic flag."""

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str, key: str) -> None:
        super().__init__(coordinator, hub_id, device_id, key)
        self.key = key
        self.entity_description = FLAGS[key]

    @property
    def available(self) -> bool:
        models = SUPPORTED_MODELS if self.key == "battery" else FIRE_DETECTOR_MODELS
        return super().available and self.record.get("model") in models

    @property
    def is_on(self) -> bool | None:
        if self.key in ("smoke", "heat"):
            return self.coordinator.alarm_state(self.hub_id, self.device_id)
        if self.key in WARNING_FLAGS and "warning" in self.record_state:
            warning = self.record_state["warning"]
            if warning == WARNING_FLAGS[self.key]:
                return True
            # Only one warning is reported, so another one may hide this one.
            return False if warning is None else None
        return self.coordinator.faults.value(self.hub_id, self.device_id, self.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.key in ("smoke", "heat"):
            return None
        return self.coordinator.faults.attributes(self.hub_id, self.device_id, self.key)
