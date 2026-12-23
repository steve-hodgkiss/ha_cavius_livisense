"""UI configuration and reauthentication."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import ApiError, AuthError, ConnectionError, LiviSenseClient
from .const import DOMAIN

SCHEMA = vol.Schema({
    vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")),
    vol.Required(CONF_PASSWORD): TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")),
})


class CaviusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, data: dict) -> tuple[str, str]:
        client = LiviSenseClient(async_get_clientsession(self.hass), data["email"], data["password"])
        user = await client.login()
        uid = user.get("id")
        identity = str(uid) if isinstance(uid, str) and uid else data["email"].strip().casefold()
        return identity, str(user.get("email") or data["email"]).strip()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                identity, title = await self._validate(user_input)
            except AuthError:
                errors["base"] = "invalid_auth"
            except ConnectionError:
                errors["base"] = "cannot_connect"
            except ApiError:
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(identity)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title, data=user_input)
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._update_credentials("reauth_confirm", self._get_reauth_entry(), user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._update_credentials("reconfigure", self._get_reconfigure_entry(), user_input)

    async def _update_credentials(self, step_id, entry, user_input):
        """Replace the credentials of an entry, for the same account only."""
        errors = {}
        if user_input is not None:
            try:
                identity, _ = await self._validate(user_input)
            except AuthError:
                errors["base"] = "invalid_auth"
            except ConnectionError:
                errors["base"] = "cannot_connect"
            except ApiError:
                errors["base"] = "unknown"
            else:
                if identity == entry.unique_id:
                    return self.async_update_reload_and_abort(entry, data_updates=user_input)
                errors["base"] = "wrong_account"
        schema = self.add_suggested_values_to_schema(SCHEMA, {CONF_EMAIL: entry.data.get(CONF_EMAIL)})
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)
