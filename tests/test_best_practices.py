"""Identity, translation, icon, account and device removal behaviour."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cavius_livisense import async_remove_config_entry_device
from custom_components.cavius_livisense.api import AuthError
from custom_components.cavius_livisense.const import DOMAIN

ROOT = Path(__file__).parent.parent / "custom_components" / DOMAIN
CLIENT = "custom_components.cavius_livisense.api.LiviSenseClient"
CREDENTIALS = {"email": "test@example.com", "password": "new-secret"}

# Released entity IDs by unique ID. Changing either side breaks existing users.
ENTITY_IDS = {
    "hub_connectivity": "binary_sensor.home_connectivity",
    "hub_websocket_connectivity": "binary_sensor.home_websocket_connectivity",
    "hub_last_cloud_update": "sensor.home_last_cloud_update",
    "hub_last_websocket_message": "sensor.home_last_websocket_message",
    "hub_fire_drill_state": "sensor.home_fire_drill_state",
    "hub_last_fire_drill": "sensor.home_last_fire_drill",
    "smoke_smoke": "binary_sensor.hall_smoke_alarm",
    "smoke_battery": "binary_sensor.hall_battery_low",
    "smoke_signal": "binary_sensor.hall_signal_loss",
    "smoke_trouble": "binary_sensor.hall_sensor_trouble",
    "smoke_last_cloud_update": "sensor.hall_last_cloud_update",
    "smoke_last_tested": "sensor.hall_last_tested",
    "smoke_last_test_result": "sensor.hall_last_test_result",
    "heat_heat": "binary_sensor.kitchen_heat_alarm",
    "remote_battery": "binary_sensor.torch_battery_low",
}


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Permit loading this custom integration."""


@pytest.fixture(autouse=True)
def verify_cleanup():
    """Same HA 2025 safe-shutdown fixture workaround as test_integration."""
    yield


def device(device_id, name, model):
    return {"id": device_id, "name": name, "model": model, "state": {"alarm": None, "updatedAt": 100}}


@pytest.fixture
async def entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="account", data={"email": "test@example.com", "password": "old"})
    entry.add_to_hass(hass)
    hub = {"id": "hub", "name": "Home", "state": {"status": "online", "updatedAt": 100}, "devices": [
        device("smoke", "Hall", "MAINSSMOKECAVIUS"), device("heat", "Kitchen", "HEATCAVIUS"),
        device("remote", "Torch", "REMOTECAVIUS")]}
    with (
        patch(f"{CLIENT}.profile", return_value={"hubIds": ["hub"]}),
        patch(f"{CLIENT}.hub", return_value=hub),
        patch(f"{CLIENT}.unacknowledged_alarms", return_value=[]),
        patch(f"{CLIENT}.activity", return_value=[]),
        patch(f"{CLIENT}.health", return_value={"status": "ok", "issues": [], "untestedDevices": [], "devicesWithWarnings": []}),
        patch("custom_components.cavius_livisense.websocket.LiviSenseWebSocket.start"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield entry
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_released_identities_are_unchanged(hass, entry):
    entries = {e.unique_id: e for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert {key: entries[key].entity_id for key in ENTITY_IDS} == ENTITY_IDS
    assert all(e.has_entity_name and e.translation_key for e in entries.values())


async def test_every_entity_is_translated_with_valid_icons(hass, entry):
    strings = json.loads((ROOT / "strings.json").read_text())
    assert json.loads((ROOT / "translations" / "en.json").read_text()) == strings
    icons = json.loads((ROOT / "icons.json").read_text())["entity"]
    used = {(e.domain, e.translation_key)
            for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert used == {(domain, key) for domain, keys in strings["entity"].items() for key in keys}
    assert {(domain, key) for domain, keys in icons.items() for key in keys} <= used


@pytest.mark.parametrize("source", ["reauth", "reconfigure"])
async def test_update_credentials(hass, entry, source):
    start = entry.start_reauth_flow if source == "reauth" else entry.start_reconfigure_flow
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    login = "custom_components.cavius_livisense.config_flow.LiviSenseClient.login"
    for outcome, error in (({"side_effect": AuthError()}, "invalid_auth"),
                           ({"return_value": {"id": "other"}}, "wrong_account")):
        with patch(login, **outcome):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDENTIALS)
        assert result["errors"] == {"base": error}
        assert entry.data["password"] == "old"
    with patch(login, return_value={"id": "account"}):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDENTIALS)
        await hass.async_block_till_done()
    assert result["reason"] == f"{source}_successful"
    assert entry.data == CREDENTIALS


async def test_only_missing_devices_can_be_removed(hass, entry):
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 4
    for current in devices:
        assert not await async_remove_config_entry_device(hass, entry, current)
    stale = SimpleNamespace(identifiers={(DOMAIN, "gone")})
    assert await async_remove_config_entry_device(hass, entry, stale)
    entry.runtime_data.last_update_success = False
    assert not await async_remove_config_entry_device(hass, entry, stale)
    entry.runtime_data.last_update_success = True
