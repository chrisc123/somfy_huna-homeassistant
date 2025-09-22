"""Constants for the Somfy Huna integration."""

DOMAIN = "somfy_huna"
MANUFACTURER = "Somfy"
MODEL = "Huna"

# GATT UUIDs
SYSTEM_ID_UUID = "00002a23-0000-1000-8000-00805f9b34fb"
CHALLENGE_UUID = "4ad9759f-6df4-40f7-b0ec-7c007cb8995c"
CHALLENGE_RESPONSE_UUID = "f322fa7d-f61e-4934-9e56-c2a50c3bf863"
BLIND_POSITION_UUID = "53667942-6c69-6e64-506f-736974696f6e"
MOVEMENT_INFO_UUID = "babedb8d-4360-40ce-8225-9fe48dbd83ac"  # Movement info characteristic  
BLIND_ADJUST_COMMAND_UUID = "53667942-6c69-6e64-4164-6a7374436d64"  # Adjust commands (stop, move, etc.)

# Standard Bluetooth Battery Service UUIDs
BATTERY_SERVICE_UUID = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"

# Authentication Constants
AES_KEY = bytes(range(16))
HARALD_XOR_BYTES = bytes([
    83, 79, 32, 72, 97, 114, 97, 108, 100, 66, 108, 197, 116, 97, 110, 100
])

# Position Constants
POSITION_SCALE = 51200  # 0 = fully open, 51200 = fully closed
POSITION_OPEN = 0
POSITION_CLOSED = POSITION_SCALE

# Commands
STOP_COMMAND = bytes([1])
MOVE_TO_TOP_COMMAND = bytes([2])
MOVE_TO_BOTTOM_COMMAND = bytes([3])
SET_BOTTOM_POSITION_COMMAND = bytes([4])
SET_TOP_POSITION_COMMAND = bytes([5])
INDICATE_DEVICE_COMMAND = bytes([6])

# Connection settings
CONNECTION_TIMEOUT = 30
DISCONNECTION_DELAY = 5  # Seconds to wait before disconnecting after command
RETRY_ATTEMPTS = 3
RETRY_DELAY = 2
