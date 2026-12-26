"""ISC-027BW over Wi-Fi (Tuya data points), captured on a real unit (product kw0ar2i1ftgjkmnh,
Tuya protocol 3.3).

  101  raw, 9 bytes: the Bluetooth FFF2 frame. 4x uint16 LE °F x10 (pit, probe 1-3,
       6000 = no probe) + fan output %. Sent every ~36 s and on every change.
  107  raw, 42 bytes, settings. Also used to WRITE (send it back with the changes):
         0      regulation on (1) / off (0), follows the button on the controller
         6-7    uint16 LE pit target °F x10 (confirmed: 140 °C read, 20 °C write took effect)
         34-39  Bluetooth MAC address
         40-41  CRC16/Modbus over bytes 0-39, little endian (required, writes without it
                are ignored)
         rest unknown (probe alarms probably in 8-19), sent back as is
  108  int: bits 8-11 set = no probe in pit / probe 1 / probe 2 / probe 3.
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import struct
from dataclasses import dataclass

from . import frames

PRODUCT_ID = "kw0ar2i1ftgjkmnh"
DP_LIVE, DP_SETTINGS, DP_PROBES = "101", "107", "108"
DP_LIST = [101, 107, 108]
SETTINGS_LEN = 42
# A real frame (regulation on, 140.6 °C, no probe alarms). Used as the base for a write until
# the controller has sent its own (it only sends DP 107 when a setting changes).
TEMPLATE = bytes.fromhex(
    "010000000000220b0c1758160c170c17feff581600000000010100000000000000004924040902b61900"
)


def _b64(value: object) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        return base64.b64decode(value)
    except (binascii.Error, ValueError):
        return None


@dataclass
class Settings027:
    raw: bytes
    fan_on: bool
    pit_target_c: float | None


def decode_live(value: object) -> frames.Temps | None:
    data = _b64(value)
    return None if data is None else frames.decode_027_temps(data)


def decode_settings(value: object) -> Settings027 | None:
    data = _b64(value)
    if data is None or len(data) != SETTINGS_LEN:
        return None
    if struct.unpack_from("<H", data, 40)[0] != frames.crc16_modbus(data[:40]):
        return None
    target = struct.unpack_from("<H", data, 6)[0]
    return Settings027(raw=data, fan_on=bool(data[0]), pit_target_c=frames._raw_c(target))


def encode_settings(
    base: bytes, *, fan_on: bool | None = None, pit_target_c: float | None = None
) -> str:
    """Base64 DP 107 value: the last frame from the controller with the changes applied."""
    payload = bytearray(base[:SETTINGS_LEN])
    if len(payload) != SETTINGS_LEN:
        raise ValueError("settings frame has the wrong length")
    if fan_on is not None:
        payload[0] = 1 if fan_on else 0
    if pit_target_c is not None:
        struct.pack_into("<H", payload, 6, max(680, min(5720, frames.c_to_f10(pit_target_c))))
    struct.pack_into("<H", payload, 40, frames.crc16_modbus(bytes(payload[:40])))
    return base64.b64encode(bytes(payload)).decode()


def template(ble_address: str | None, fan_on: bool | None) -> bytes:
    payload = bytearray(TEMPLATE)
    if ble_address:
        with contextlib.suppress(ValueError):
            payload[34:40] = bytes.fromhex(ble_address.replace(":", ""))
    if fan_on is not None:
        payload[0] = 1 if fan_on else 0
    return bytes(payload)


def missing_probes(value: object) -> list[bool] | None:
    """[pit, probe 1, probe 2, probe 3]: True = nothing plugged in."""
    if not isinstance(value, int):
        return None
    return [bool(value >> (8 + i) & 1) for i in range(4)]
