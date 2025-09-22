"""Cover platform for Somfy Huna blinds."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SomfyHunaCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Somfy Huna cover from config entry."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    
    async_add_entities([
        SomfyHunaCover(coordinator, config_entry.data[CONF_ADDRESS])
    ])


class SomfyHunaCover(CoordinatorEntity[SomfyHunaCoordinator], CoverEntity):
    """Representation of a Somfy Huna blind cover."""

    _attr_device_class = CoverDeviceClass.BLIND
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
    )

    def __init__(self, coordinator: SomfyHunaCoordinator, address: str) -> None:
        """Initialize the cover."""
        super().__init__(coordinator)
        self._address = address
        self._attr_unique_id = address
        self._attr_name = f"Somfy Huna {address[-5:]}"
        self._attr_device_info = coordinator.device_info

    @property
    def current_cover_position(self) -> int | None:
        """Return current position of cover.
        
        For Home Assistant:
        - 0 means closed
        - 100 means open
        
        Our internal representation:
        - 0 means open  
        - 100 means closed
        
        So we need to invert the value.
        """
        if self.coordinator.data is None:
            return None
        return 100 - self.coordinator.position

    @property
    def is_opening(self) -> bool:
        """Return if the cover is opening."""
        return self.coordinator.is_moving and self.coordinator.is_opening

    @property
    def is_closing(self) -> bool:
        """Return if the cover is closing."""
        return self.coordinator.is_moving and not self.coordinator.is_opening

    @property
    def is_closed(self) -> bool | None:
        """Return if the cover is closed."""
        if self.current_cover_position is None:
            return None
        return self.current_cover_position == 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes."""
        attributes = {}
        
        if self.coordinator.battery_level is not None:
            attributes["battery_level"] = self.coordinator.battery_level
            
        return attributes



    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the cover."""
        try:
            await self.coordinator.open_blind()
        except Exception as err:
            _LOGGER.error("Failed to open cover %s: %s", self._address, err)
            raise

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close cover."""
        try:
            await self.coordinator.close_blind()
        except Exception as err:
            _LOGGER.error("Failed to close cover %s: %s", self._address, err)
            raise

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        """Move the cover to a specific position."""
        position = kwargs[ATTR_POSITION]
        
        # Convert Home Assistant position (0=closed, 100=open) 
        # to our internal position (0=open, 100=closed)
        internal_position = 100 - position
        
        try:
            await self.coordinator.set_position(internal_position)
        except Exception as err:
            _LOGGER.error(
                "Failed to set cover position to %d for %s: %s",
                position,
                self._address,
                err,
            )
            raise

    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Stop the cover."""
        try:
            await self.coordinator.stop()
        except Exception as err:
            _LOGGER.error("Failed to stop cover %s: %s", self._address, err)
            raise

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return self.coordinator.last_update_success
