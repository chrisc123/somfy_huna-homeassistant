"""Coordinator for Somfy Huna blinds."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from bleak import BleakClient, BleakError
from bleak.backends.device import BLEDevice
from bleak_retry_connector import establish_connection, retry_bluetooth_connection_error
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.exceptions import ConfigEntryNotReady

from .auth import generate_challenge_response, bytes_to_position, position_to_bytes
from .const import (
    DOMAIN,
    SYSTEM_ID_UUID,
    CHALLENGE_UUID,
    CHALLENGE_RESPONSE_UUID,
    BLIND_POSITION_UUID,
    MOVEMENT_INFO_UUID,
    BLIND_ADJUST_COMMAND_UUID,
    BATTERY_SERVICE_UUID,
    BATTERY_LEVEL_UUID,
    CONNECTION_TIMEOUT,
    DISCONNECTION_DELAY,
    RETRY_ATTEMPTS,
    RETRY_DELAY,
    STOP_COMMAND,
    MOVE_TO_TOP_COMMAND,
    MOVE_TO_BOTTOM_COMMAND,
)

DEFAULT_ATTEMPTS = 3

_LOGGER = logging.getLogger(__name__)


class SomfyHunaCoordinator(DataUpdateCoordinator):
    """Coordinator for Somfy Huna blind."""

    def __init__(self, hass: HomeAssistant, address: str) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"Somfy Huna {address}",
            update_interval=timedelta(minutes=30),  # Infrequent updates to save battery
        )
        self.address = address
        self._client: BleakClient | None = None
        self._device: BLEDevice | None = None
        self._authenticated = False
        self._position: int = 0  # 0-100, where 0 = open, 100 = closed
        self._previous_position: int = 0  # Track previous position for direction
        self._is_moving = False
        self._is_opening = False  # Track movement direction
        self._battery_level: int | None = None  # Battery percentage 0-100
        self._connection_lock = asyncio.Lock()
        self._disconnect_task: asyncio.Task | None = None
        self._movement_timeout_task: asyncio.Task | None = None
        
    @property
    def device_info(self) -> dict[str, Any]:
        """Return device info."""
        return {
            "identifiers": {(DOMAIN, self.address)},
            "name": f"Somfy Huna {self.address[-5:]}",
            "manufacturer": "Somfy",
            "model": "Huna",
            "connections": {("bluetooth", self.address)},
        }

    @property
    def position(self) -> int:
        """Return current position (0-100)."""
        return self._position

    @property
    def is_moving(self) -> bool:
        """Return if blind is currently moving."""
        return self._is_moving

    @property
    def is_opening(self) -> bool:
        """Return if blind is currently opening (moving toward 0)."""
        return self._is_opening

    @property
    def battery_level(self) -> int | None:
        """Return current battery level (0-100%)."""
        return self._battery_level

    async def _async_update_data(self) -> dict[str, Any]:
        """Update data."""
        # Always try to get fresh position data during scheduled updates
        await self._refresh_position()
        
        # Refresh battery level during scheduled updates
        await self._refresh_battery_level()
        
        return {
            "position": self._position,
            "is_moving": self._is_moving,
            "is_opening": self._is_opening,
            "battery_level": self._battery_level,
        }

    async def _ensure_connection(self) -> None:
        """Ensure we have a valid connection."""
        async with self._connection_lock:
            if self._client and self._client.is_connected and self._authenticated:
                return

            # Cancel any pending disconnect
            if self._disconnect_task and not self._disconnect_task.done():
                self._disconnect_task.cancel()
                self._disconnect_task = None

            try:
                await self._connect_and_authenticate()
            except (BleakError, asyncio.TimeoutError) as err:
                raise UpdateFailed(f"Connection failed: {err}") from err

    async def _connect_and_authenticate(self) -> None:
        """Connect to device and perform authentication."""
        if not self._device:
            self._device = bluetooth.async_ble_device_from_address(
                self.hass, self.address
            )
            if not self._device:
                raise UpdateFailed(f"Device {self.address} not found")

        # Clean up existing client
        if self._client:
            if self._client.is_connected:
                await self._client.disconnect()
            self._client = None

        self._authenticated = False

        try:
            # Use retry connector for more reliable connection
            self._client = await establish_connection(
                BleakClient,
                self._device,
                self.address,
                disconnected_callback=self._on_disconnect,
                timeout=CONNECTION_TIMEOUT,
                max_attempts=3,
            )
            
            _LOGGER.debug("Connected to %s", self.address)

            # Verify connection before proceeding
            if not self._client.is_connected:
                raise UpdateFailed("Connection failed - client not connected")

            # Perform authentication
            await self._authenticate()
            
            self._authenticated = True
            _LOGGER.info("Successfully authenticated with %s", self.address)
            
            # Try to subscribe to movement notifications, but don't fail if it doesn't work
            try:
                await self._client.start_notify(
                    MOVEMENT_INFO_UUID, self._on_movement_notification
                )
                _LOGGER.debug("Subscribed to movement notifications for %s", self.address)
            except Exception as err:
                _LOGGER.debug("Could not subscribe to notifications (this is normal): %s", err)
                # This is OK - we'll get position updates when we send commands

        except (BleakError, asyncio.TimeoutError) as err:
            self._authenticated = False
            if self._client:
                try:
                    await self._client.disconnect()
                except Exception:
                    pass
                self._client = None
            raise UpdateFailed(f"Connection or authentication failed: {err}") from err

    async def _authenticate(self) -> None:
        """Perform the challenge-response authentication."""
        if not self._client or not self._client.is_connected:
            raise UpdateFailed("Client not connected for authentication")
            
        try:
            # Read system ID and challenge
            system_id = await self._client.read_gatt_char(SYSTEM_ID_UUID)
            challenge = await self._client.read_gatt_char(CHALLENGE_UUID)
            
            _LOGGER.debug(
                "Authentication: System ID %s, Challenge %s",
                system_id.hex(),
                challenge.hex(),
            )

            # Generate and send response
            response = generate_challenge_response(system_id, challenge)
            await self._client.write_gatt_char(CHALLENGE_RESPONSE_UUID, response)
            
            _LOGGER.debug("Sent authentication response: %s", response.hex())

        except (BleakError, ValueError) as err:
            raise UpdateFailed(f"Authentication failed: {err}") from err

    def _on_disconnect(self, client: BleakClient) -> None:
        """Handle disconnect callback."""
        # Only log if this is our current client to avoid spam from old clients
        if client == self._client:
            _LOGGER.info("Disconnect callback triggered for %s (client.is_connected=%s)", self.address, client.is_connected)
            self._authenticated = False
        else:
            _LOGGER.debug("Disconnect callback from old client for %s, ignoring", self.address)
        # Don't set self._client = None here as it might cause race conditions
        # The client will be cleaned up properly in _connect_and_authenticate

    async def _on_movement_notification(self, sender: int, data: bytes) -> None:
        """Handle movement info notifications."""
        if len(data) >= 6:
            # Parse position from first 2 bytes (reversed)
            position_bytes = bytes(reversed(data[0:2]))
            position = bytes_to_position(position_bytes)
            
            # Parse status from bytes 4-5
            status_value = int.from_bytes(data[4:6], "little")
            
            # Detect movement by position change - this is the most reliable indicator
            position_changed = abs(position - self._position) > 1
            
            # Simple logic: if position is changing significantly, we're moving
            # Only set moving=False when status_value=0 AND position isn't changing
            if position_changed:
                is_moving = True
            elif status_value == 0:  # 0 indicates stopped
                is_moving = False  
            else:
                # Keep current state - status values like 1, 512 might indicate movement states
                is_moving = self._is_moving
            
            _LOGGER.debug(
                "Movement notification: position=%d%% (was %d%%), moving=%s, position_changed=%s, status_value=%d, bytes_4_5=%s, raw_data=%s",
                position,
                self._position,
                is_moving,
                position_changed,
                status_value,
                data[4:6].hex(),
                data.hex(),
            )

            # Determine movement direction based on position change
            if position_changed and is_moving:
                # Opening means moving toward 0 (lower position values)
                self._is_opening = position < self._position
            elif not is_moving:
                # Reset direction when stopped
                self._is_opening = False

            # Update internal state
            self._previous_position = self._position
            self._position = position
            self._is_moving = is_moving
            
            # Cancel movement timeout if movement stopped
            if not is_moving and self._movement_timeout_task and not self._movement_timeout_task.done():
                self._movement_timeout_task.cancel()
                self._movement_timeout_task = None
                
                # Schedule disconnect now that movement has stopped
                _LOGGER.debug("Movement stopped, scheduling disconnect for %s", self.address)
                await self._schedule_disconnect()
            
            # Notify Home Assistant of the update
            self.async_set_updated_data({
                "position": self._position,
                "is_moving": self._is_moving,
                "is_opening": self._is_opening,
                "battery_level": self._battery_level,
            })

    async def _refresh_position(self) -> None:
        """Refresh current position from the device."""
        try:
            await self._ensure_connection()
            
            if not self._client or not self._client.is_connected:
                _LOGGER.debug("Cannot refresh position - not connected")
                return
            
            # Read current position from MOVEMENT_INFO characteristic
            # This will trigger onRead callback which updates our position
            position_data = await self._client.read_gatt_char(MOVEMENT_INFO_UUID)
            self._process_position_data(position_data)
            
            _LOGGER.debug("Refreshed position from device: %d%%", self._position)
            
        except Exception as err:
            _LOGGER.debug("Failed to refresh position: %s", err)
            # Don't raise - this is best effort
        finally:
            # Always schedule disconnect after any connection attempt to save battery
            await self._schedule_disconnect()

    async def _refresh_battery_level(self) -> None:
        """Refresh current battery level from the device."""
        try:
            await self._ensure_connection()
            
            if not self._client or not self._client.is_connected:
                _LOGGER.debug("Cannot refresh battery level - not connected")
                return
            
            # Read battery level from standard Bluetooth battery characteristic
            battery_data = await self._client.read_gatt_char(BATTERY_LEVEL_UUID)
            if len(battery_data) >= 1:
                new_battery_level = battery_data[0]  # Battery level is a single byte 0-100%
                
                # Only update if battery level changed significantly (avoid noise)
                if self._battery_level is None or abs(new_battery_level - self._battery_level) > 0:
                    self._battery_level = new_battery_level
                    _LOGGER.debug("Battery level updated to %d%%", self._battery_level)
            
        except Exception as err:
            _LOGGER.debug("Failed to refresh battery level: %s", err)
            # Don't raise - this is best effort, battery service might not be available
        finally:
            # Always schedule disconnect after any connection attempt to save battery
            await self._schedule_disconnect()

    def _process_position_data(self, data: bytes) -> None:
        """Process position data from MOVEMENT_INFO characteristic."""
        if len(data) >= 2:
            # Parse position from first 2 bytes (reversed), same as notification handler
            position_bytes = bytes(reversed(data[0:2]))
            
            # Handle special cases like in Android code
            if position_bytes == bytes([202, 0]):
                position_bytes = bytes([0, 0])
            elif position_bytes == bytes([202, 255]):
                position_bytes = bytes([200, 0])  # 51200 in bytes
            
            new_position = bytes_to_position(position_bytes)
            
            # Only update if position changed significantly (avoid noise)
            if abs(new_position - self._position) > 1:
                self._position = new_position
                _LOGGER.debug("Position updated to %d%% from device read", self._position)
                
                # Notify Home Assistant of the update
                self.async_set_updated_data({
                    "position": self._position,
                    "is_moving": self._is_moving,
                    "is_opening": self._is_opening,
                    "battery_level": self._battery_level,
                })

    async def _schedule_disconnect(self, delay_override: int | None = None) -> None:
        """Schedule disconnection after delay to save battery."""
        if self._disconnect_task and not self._disconnect_task.done():
            self._disconnect_task.cancel()
        
        # Use longer delay if blind is moving to keep getting position updates
        if delay_override is not None:
            delay = delay_override
        elif self._is_moving:
            delay = 50  # Keep connection alive during movement (longer than 45s movement timeout)
            _LOGGER.debug("Blind is moving, scheduling disconnect in %d seconds", delay)
        else:
            delay = DISCONNECTION_DELAY  # Normal 5 second delay for non-movement operations
        
        async def _delayed_disconnect():
            await asyncio.sleep(delay)
            async with self._connection_lock:
                # Double-check if blind is still moving before disconnecting
                if self._is_moving and delay_override is None:
                    _LOGGER.debug("Blind still moving, postponing disconnect for %s", self.address)
                    # Reschedule with normal delay since movement should finish soon
                    await self._schedule_disconnect(delay_override=10)
                    return
                    
                if self._client and self._client.is_connected:
                    try:
                        _LOGGER.debug("About to disconnect from %s (is_connected=%s, moving=%s)", 
                                    self.address, self._client.is_connected, self._is_moving)
                        
                        # Try multiple approaches to ensure disconnection
                        client_to_disconnect = self._client
                        
                        # Method 1: Standard disconnect
                        await client_to_disconnect.disconnect()
                        _LOGGER.debug("Called disconnect() on client for %s", self.address)
                        
                        # Method 2: Force cleanup immediately
                        self._client = None
                        self._authenticated = False
                        
                        # Method 3: Wait and verify
                        await asyncio.sleep(0.5)
                        if client_to_disconnect.is_connected:
                            _LOGGER.warning("Client for %s still shows connected, trying force disconnect", self.address)
                            # Try to disconnect again on the original client reference
                            try:
                                await client_to_disconnect.disconnect()
                            except Exception as e2:
                                _LOGGER.debug("Second disconnect attempt failed: %s", e2)
                        else:
                            _LOGGER.debug("Client for %s successfully disconnected", self.address)
                            
                    except Exception as err:
                        _LOGGER.debug("Error during auto-disconnect from %s: %s", self.address, err)
                        # Force cleanup even on error
                        self._client = None
                        self._authenticated = False
        
        self._disconnect_task = asyncio.create_task(_delayed_disconnect())

    async def _schedule_movement_timeout(self) -> None:
        """Schedule timeout to set moving=False after 45 seconds."""
        if self._movement_timeout_task and not self._movement_timeout_task.done():
            self._movement_timeout_task.cancel()
        
        async def _movement_timeout():
            await asyncio.sleep(45)  # 45 second timeout
            if self._is_moving:
                _LOGGER.info("Movement timeout reached, setting moving=False for %s", self.address)
                self._is_moving = False
                self.async_set_updated_data({
                    "position": self._position,
                    "is_moving": self._is_moving,
                    "is_opening": self._is_opening,
                    "battery_level": self._battery_level,
                })
                
                # Schedule disconnect now that movement timeout occurred
                _LOGGER.debug("Movement timeout, scheduling disconnect for %s", self.address)
                await self._schedule_disconnect()
        
        self._movement_timeout_task = asyncio.create_task(_movement_timeout())

    async def set_position(self, position: int) -> None:
        """Set blind position (0-100)."""
        position = max(0, min(100, position))
        await self._ensure_connection()
        
        if not self._client or not self._client.is_connected:
            raise UpdateFailed("Not connected to device")
        
        try:
            position_bytes = position_to_bytes(position)
            await self._client.write_gatt_char(BLIND_POSITION_UUID, position_bytes)
            _LOGGER.info("Set position to %d%% for %s", position, self.address)
            
            # Don't update position immediately - let movement notifications handle it
            # Just set moving state for logbook entries
            self._is_moving = True  # Assume we're moving when command is sent
            # Determine expected direction based on target vs current position
            self._is_opening = position < self._position
            
            # Notify Home Assistant immediately (keep current position, just set moving)
            self.async_set_updated_data({
                "position": self._position,
                "is_moving": self._is_moving,
                "is_opening": self._is_opening,
                "battery_level": self._battery_level,
            })
            
            # Schedule movement timeout
            await self._schedule_movement_timeout()
            
        except BleakError as err:
            raise UpdateFailed(f"Failed to set position: {err}") from err
        finally:
            # Always schedule disconnect after any connection attempt
            await self._schedule_disconnect()

    async def stop(self) -> None:
        """Stop blind movement."""
        await self._ensure_connection()
        
        if not self._client or not self._client.is_connected:
            raise UpdateFailed("Not connected to device")
        
        try:
            await self._client.write_gatt_char(BLIND_ADJUST_COMMAND_UUID, STOP_COMMAND)
            _LOGGER.info("Sent stop command to %s", self.address)
            
            # Update movement state immediately
            self._is_moving = False
            self._is_opening = False  # Reset direction when stopped
            
            # Notify Home Assistant immediately
            self.async_set_updated_data({
                "position": self._position,
                "is_moving": self._is_moving,
                "is_opening": self._is_opening,
                "battery_level": self._battery_level,
            })
            
        except BleakError as err:
            raise UpdateFailed(f"Failed to stop blind: {err}") from err
        finally:
            # Always schedule disconnect after any connection attempt
            await self._schedule_disconnect()

    async def open_blind(self) -> None:
        """Open blind fully."""
        await self._ensure_connection()
        
        if not self._client or not self._client.is_connected:
            raise UpdateFailed("Not connected to device")
        
        try:
            # Use explicit position command: 0 = fully open
            position_bytes = position_to_bytes(0)
            await self._client.write_gatt_char(BLIND_POSITION_UUID, position_bytes)
            _LOGGER.info("Sent open command (position 0) to %s", self.address)
            
            # Don't update position immediately - let movement notifications handle it
            # Just set moving state for logbook entries
            self._is_moving = True  # Assume we're moving when command is sent
            self._is_opening = True  # Opening command means moving toward 0
            
            # Notify Home Assistant immediately (keep current position, just set moving)
            self.async_set_updated_data({
                "position": self._position,
                "is_moving": self._is_moving,
                "is_opening": self._is_opening,
                "battery_level": self._battery_level,
            })
            
            # Schedule movement timeout
            await self._schedule_movement_timeout()
            
        except BleakError as err:
            raise UpdateFailed(f"Failed to open blind: {err}") from err
        finally:
            # Always schedule disconnect after any connection attempt
            await self._schedule_disconnect()

    async def close_blind(self) -> None:
        """Close blind fully."""
        await self._ensure_connection()
        
        if not self._client or not self._client.is_connected:
            raise UpdateFailed("Not connected to device")
        
        try:
            # Use explicit position command: 100 = fully closed
            position_bytes = position_to_bytes(100)
            await self._client.write_gatt_char(BLIND_POSITION_UUID, position_bytes)
            _LOGGER.info("Sent close command (position 100) to %s", self.address)
            
            # Don't update position immediately - let movement notifications handle it
            # Just set moving state for logbook entries
            self._is_moving = True  # Assume we're moving when command is sent
            self._is_opening = False  # Closing command means moving toward 100
            
            # Notify Home Assistant immediately (keep current position, just set moving)
            self.async_set_updated_data({
                "position": self._position,
                "is_moving": self._is_moving,
                "is_opening": self._is_opening,
                "battery_level": self._battery_level,
            })
            
            # Schedule movement timeout
            await self._schedule_movement_timeout()
            
        except BleakError as err:
            raise UpdateFailed(f"Failed to close blind: {err}") from err
        finally:
            # Always schedule disconnect after any connection attempt
            await self._schedule_disconnect()

    async def async_refresh_position(self) -> None:
        """Public method to refresh position on demand."""
        await self._refresh_position()

    async def async_refresh_battery_level(self) -> None:
        """Public method to refresh battery level on demand."""
        await self._refresh_battery_level()

    async def async_force_disconnect(self) -> None:
        """Force immediate disconnection for testing."""
        async with self._connection_lock:
            if self._disconnect_task and not self._disconnect_task.done():
                self._disconnect_task.cancel()
                self._disconnect_task = None
            
            if self._client:
                _LOGGER.info("Force disconnecting from %s (is_connected=%s)", self.address, self._client.is_connected)
                try:
                    if self._client.is_connected:
                        await self._client.disconnect()
                    await asyncio.sleep(1)  # Give it time
                    _LOGGER.info("After force disconnect: is_connected=%s", self._client.is_connected if self._client else "None")
                except Exception as err:
                    _LOGGER.error("Error in force disconnect: %s", err)
                finally:
                    self._client = None
                    self._authenticated = False

    async def async_shutdown(self) -> None:
        """Shutdown coordinator."""
        if self._disconnect_task and not self._disconnect_task.done():
            self._disconnect_task.cancel()
        
        if self._movement_timeout_task and not self._movement_timeout_task.done():
            self._movement_timeout_task.cancel()
        
        if self._client and self._client.is_connected:
            try:
                await self._client.disconnect()
            except BleakError:
                pass
            
        self._client = None
        self._authenticated = False
