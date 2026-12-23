"""Cavius LiviSense integration."""
from __future__ import annotations

from inspect import signature

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import device_registry as dr

from .api import LiviSenseClient
from .const import DOMAIN, PLATFORMS, SUPPORTED_MODELS
from .coordinator import CaviusConfigEntry, LiviSenseCoordinator
from .websocket import LiviSenseWebSocket

async def async_setup_entry(hass: HomeAssistant, entry: CaviusConfigEntry) -> bool:
    client = LiviSenseClient(async_get_clientsession(hass), entry.data["email"], entry.data["password"])
    coordinator = LiviSenseCoordinator(hass, client, entry)
    cache = hass.data.setdefault(DOMAIN + "_fault_cache", {})
    if entry.entry_id in cache:
        coordinator.faults = cache.pop(entry.entry_id)
    # The coordinator raises ConfigEntryAuthFailed or ConfigEntryNotReady itself.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _register_devices(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.websocket = LiviSenseWebSocket(client, coordinator, entry)
    coordinator.websocket.start()
    entry.async_on_unload(coordinator.async_add_listener(lambda: _register_devices(hass, entry, coordinator)))
    return True

def _register_devices(hass: HomeAssistant, entry: CaviusConfigEntry, coordinator: LiviSenseCoordinator) -> None:
    if not coordinator.last_update_success:
        return
    registry = dr.async_get(hass)
    supports_via_device_id = "via_device_id" in signature(registry.async_get_or_create).parameters
    for hub_id, item in coordinator.data.items():
        hub = item["hub"]
        hub_device = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, hub_id)}, name=hub.get("name"), manufacturer="Cavius", model=hub.get("model"), serial_number=hub.get("serialNo"))
        for device in hub.get("devices", []):
            if not isinstance(device, dict) or device.get("model") not in SUPPORTED_MODELS or not isinstance(device.get("id"), str):
                continue
            relationship = {"via_device_id": hub_device.id} if supports_via_device_id else {}
            device_entry = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, device["id"])}, name=device.get("name"), manufacturer="Cavius", model=device.get("model"), serial_number=device.get("serialNo"), **relationship)
            # HA 2025.1 accepts the registry ID only through async_update_device.
            if not supports_via_device_id and device_entry.via_device_id != hub_device.id:
                registry.async_update_device(device_entry.id, via_device_id=hub_device.id)

async def async_unload_entry(hass: HomeAssistant, entry: CaviusConfigEntry) -> bool:
    await entry.runtime_data.websocket.stop()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.setdefault(DOMAIN + "_fault_cache", {})[entry.entry_id] = entry.runtime_data.faults
    return unloaded


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: CaviusConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Let the user delete a hub or device the cloud no longer reports."""
    coordinator = entry.runtime_data
    if not coordinator.last_update_success:
        return False
    current = set(coordinator.data)
    for item in coordinator.data.values():
        current.update(device["id"] for device in item["hub"].get("devices", [])
                       if isinstance(device, dict) and isinstance(device.get("id"), str))
    return not any(domain == DOMAIN and identifier in current
                   for domain, identifier in device_entry.identifiers)
