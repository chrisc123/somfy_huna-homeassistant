"""Authentication utilities for Somfy Huna blinds."""
from __future__ import annotations

import struct
from Crypto.Cipher import AES

from .const import AES_KEY, HARALD_XOR_BYTES


def generate_input_vector(system_id: bytes, challenge: bytes) -> bytes:
    """Generate the AES initialization vector from system ID and challenge."""
    id_central = bytes(8)  # All zeros for central device
    iv = bytearray(16)

    iv[0] = id_central[7] ^ HARALD_XOR_BYTES[0]
    iv[1] = id_central[6] ^ HARALD_XOR_BYTES[1]
    iv[2] = id_central[5] ^ HARALD_XOR_BYTES[2]
    iv[3] = id_central[4] ^ HARALD_XOR_BYTES[3]
    iv[4] = id_central[3] ^ HARALD_XOR_BYTES[4]
    iv[5] = system_id[7] ^ HARALD_XOR_BYTES[5]
    iv[6] = system_id[6] ^ HARALD_XOR_BYTES[6]
    iv[7] = system_id[5] ^ HARALD_XOR_BYTES[7]
    iv[8] = system_id[4] ^ HARALD_XOR_BYTES[8]
    iv[9] = system_id[3] ^ HARALD_XOR_BYTES[9]
    iv[10] = challenge[0] ^ HARALD_XOR_BYTES[10]
    iv[11] = challenge[2] ^ HARALD_XOR_BYTES[11]
    iv[12] = challenge[4] ^ HARALD_XOR_BYTES[12]
    iv[13] = challenge[8] ^ HARALD_XOR_BYTES[13]
    iv[14] = challenge[10] ^ HARALD_XOR_BYTES[14]
    iv[15] = challenge[12] ^ HARALD_XOR_BYTES[15]

    return bytes(iv)


def generate_challenge_response(system_id: bytes, challenge: bytes) -> bytes:
    """Generate the challenge response for authentication."""
    iv = generate_input_vector(system_id, challenge)
    cipher = AES.new(AES_KEY, AES.MODE_CBC, iv)
    encrypted_data = cipher.encrypt(challenge)
    
    # Return with leading zero byte as seen in the protocol
    return b'\x00' + encrypted_data[:16]


def position_to_bytes(position_percent: int) -> bytes:
    """Convert position percentage (0-100) to protocol bytes.
    
    Args:
        position_percent: 0 = fully open, 100 = fully closed
        
    Returns:
        2-byte big-endian position value
    """
    # Clamp position to valid range
    position_percent = max(0, min(100, position_percent))
    
    # Convert to protocol scale (0-51200)
    position_value = int((position_percent / 100.0) * 51200)
    
    return struct.pack('>H', position_value)


def bytes_to_position(data: bytes) -> int:
    """Convert protocol bytes to position percentage.
    
    Args:
        data: 2-byte big-endian position value
        
    Returns:
        Position percentage: 0 = fully open, 100 = fully closed
    """
    if len(data) < 2:
        return 0
        
    position_value = struct.unpack('>H', data[:2])[0]
    position_percent = round((position_value / 51200.0) * 100)
    
    return max(0, min(100, position_percent))
