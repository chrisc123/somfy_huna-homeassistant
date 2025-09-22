"""Config flow for Somfy Huna integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .const import DOMAIN, MANUFACTURER, MODEL

_LOGGER = logging.getLogger(__name__)


class SomfyHunaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Somfy Huna."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_devices: dict[str, str] = {}
        self._selected_device: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        # Discover Bluetooth devices
        if not self._discovered_devices:
            await self._async_discover_devices()

        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            name = user_input.get(CONF_NAME, f"Somfy Huna {address[-5:]}")
            
            # Validate the device
            if address and self._is_valid_address(address):
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_ADDRESS: address,
                        CONF_NAME: name,
                    },
                )
            else:
                errors["base"] = "invalid_address"

        # Create device selection schema
        device_options = {**self._discovered_devices}
        if not device_options:
            device_options["manual"] = "Enter address manually"

        schema = vol.Schema({
            vol.Required(CONF_ADDRESS): vol.In(device_options),
        })

        # If manual entry selected, show address input
        if user_input and user_input.get(CONF_ADDRESS) == "manual":
            schema = vol.Schema({
                vol.Required(CONF_ADDRESS): str,
                vol.Optional(CONF_NAME): str,
            })

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle bluetooth discovery."""
        address = discovery_info.address
        name = discovery_info.name or f"Somfy Huna {address[-5:]}"
        
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        
        self.context["title_placeholders"] = {"name": name}
        self._selected_device = address
        
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm bluetooth discovery."""
        if user_input is not None and self._selected_device:
            name = f"Somfy Huna {self._selected_device[-5:]}"
            
            return self.async_create_entry(
                title=name,
                data={
                    CONF_ADDRESS: self._selected_device,
                    CONF_NAME: name,
                },
            )

        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self.context["title_placeholders"]["name"]},
        )

    async def _async_discover_devices(self) -> None:
        """Discover Somfy Huna devices via Bluetooth."""
        try:
            discovered = bluetooth.async_discovered_service_info(self.hass)
            for info in discovered:
                if self._is_somfy_huna_device(info):
                    name = info.name or f"Somfy Huna {info.address[-5:]}"
                    self._discovered_devices[info.address] = name
        except Exception as err:
            _LOGGER.debug("Error discovering devices: %s", err)

    def _is_somfy_huna_device(self, info: bluetooth.BluetoothServiceInfoBleak) -> bool:
        """Check if device is a Somfy Huna blind."""
        # Check device name
        if info.name and "huna" in info.name.lower():
            return True
            
        # Check manufacturer data
        if info.manufacturer_data:
            # Look for Somfy manufacturer ID (1037) with specific data pattern
            if 1037 in info.manufacturer_data:
                data = info.manufacturer_data[1037]
                if len(data) >= 2 and data[0] == 77 and data[1] == 32:
                    return True
        
        return False

    def _is_valid_address(self, address: str) -> bool:
        """Validate Bluetooth MAC address format."""
        if not address:
            return False
        
        # Basic MAC address format check
        parts = address.split(":")
        if len(parts) != 6:
            return False
            
        for part in parts:
            if len(part) != 2:
                return False
            try:
                int(part, 16)
            except ValueError:
                return False
                
        return True
