"""Shared entity behaviour for hubs and their devices."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LiviSenseCoordinator


class CaviusEntity(CoordinatorEntity[LiviSenseCoordinator]):
    """Entity attached to a hub, or to a device behind that hub.

    Unique IDs combine the immutable cloud UUID with a fixed key. They must not
    change: Home Assistant ties entity IDs, history and user settings to them.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: LiviSenseCoordinator, hub_id: str, device_id: str | None, key: str) -> None:
        super().__init__(coordinator)
        self.hub_id = hub_id
        self.device_id = device_id
        self._attr_unique_id = f"{device_id or hub_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device_id or hub_id)})

    @property
    def hub(self) -> dict[str, Any]:
        """Return the cached hub, or an empty mapping when it is gone."""
        item = (self.coordinator.data or {}).get(self.hub_id)
        return item["hub"] if item else {}

    @property
    def hub_status(self) -> str | None:
        """Return the reported hub status when it is a usable string."""
        state = self.hub.get("state")
        status = state.get("status") if isinstance(state, dict) else None
        return status if isinstance(status, str) and status else None

    @property
    def record(self) -> dict[str, Any]:
        """Return the cached hub or device this entity describes."""
        if self.device_id is None:
            return self.hub
        return next((device for device in self.hub.get("devices", [])
                     if isinstance(device, dict) and device.get("id") == self.device_id), {})

    @property
    def record_state(self) -> dict[str, Any]:
        """Return the state mapping of the hub or device."""
        state = self.record.get("state")
        return state if isinstance(state, dict) else {}


class CaviusOnlineEntity(CaviusEntity):
    """Entity whose value is only meaningful while its hub is online."""

    @property
    def available(self) -> bool:
        return super().available and self.hub_status == "online" and bool(self.record)
