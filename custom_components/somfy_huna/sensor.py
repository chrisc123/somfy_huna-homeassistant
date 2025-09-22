"""Sensor platform for Somfy Huna blinds."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SomfyHunaCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Somfy Huna sensors based on a config entry."""
    coordinator: SomfyHunaCoordinator = hass.data[DOMAIN][entry.entry_id]
    
    async_add_entities([
        SomfyHunaBatterySensor(coordinator, entry),
    ])


class SomfyHunaBatterySensor(CoordinatorEntity, SensorEntity):
    """Battery sensor for Somfy Huna blind."""

    def __init__(self, coordinator: SomfyHunaCoordinator, entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_battery"
        self._attr_name = f"Somfy Huna {coordinator.address[-5:]} Battery"
        self._attr_device_class = SensorDeviceClass.BATTERY
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_suggested_display_precision = 0

    @property
    def device_info(self):
        """Return device info."""
        return self.coordinator.device_info

    @property
    def native_value(self) -> int | None:
        """Return the battery level."""
        return self.coordinator.battery_level

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return self.coordinator.last_update_success and self.coordinator.battery_level is not None
