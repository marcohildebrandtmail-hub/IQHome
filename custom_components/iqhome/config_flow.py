"""Config flow for IQHome."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries

from .const import DOMAIN, NAME


class IQHomeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Single-instance setup flow for IQHome. Everything else is set in the panel."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})
        return self.async_show_form(step_id="user")
