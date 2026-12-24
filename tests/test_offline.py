"""Tests that run without Home Assistant: protocol + presets, on real captured frames."""

import base64
import importlib.util
import pathlib
import sys

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


p = load("protocol")
pr = load("presets")

# Frames captured from a real ISC-029BW (Tuya DP 102), regulation off / on
SETTINGS_OFF = base64.b64decode(
    "AAAAAAAAAAABAADKCAwXDBcMFwIIAggAAAAAAAAAAAAAAAAAAAAAAAAAAAEBAQAAAAAAAAAAAAgBAbIHAAAIAQGyBwAACAEBsgcAAAgBAbIHAAAIAQGyBwAAAAABAZ4bCBAmICAJCRAmIL7uwDjBpAEEAAAAAABzkA=="
)
SETTINGS_ON = base64.b64decode(
    "AQAAAAAAAAABAADKCAwXDBcMFwIIAggAAAAAAAAAAAAAAAAAAAAAAAAAAAEBAQAAAAAAAAAAAAgBAbIHAAAIAQGyBwAACAEBsgcAAAgBAbIHAAAIAQGyBwAAAAABAZ4bCBAmICAJCRAmIL7uwDjBpAEEAAAAAABikQ=="
)
# Bluetooth FFF2 notification (pit 20.2 °C, regulation on, fan 100 %)
LIVE = bytes.fromhex("ab02cf02701770177017640100ca08010164640101001000 00ff36".replace(" ", ""))


def test_live_frames():
    f = LIVE
    live = p.decode_live_bytes(f)
    assert live and live.fan_pct == 100 and live.fan_on
    assert round((live.probes_f[0] - 32) / 1.8, 1) == 20.2
    assert p.decode_live_bytes(f[:-1] + bytes([f[-1] ^ 1])) is None  # bad CRC rejected


# Real frame while wireless probe 4 was charging (49 %) and probe 3 was full
LIVE_CHARGING = bytes.fromhex(
    "5303701770177017701700000 0ca080101643101010018000054f5".replace(" ", "")
)


# Real frames: probe 3 in the charger and probe 4 out (25.7 °C); both in the charger
LIVE_P4_OUT = bytes.fromhex(
    "70177017701770170e03ff0000fc0801016464010000 1c00007f2f".replace(" ", "")
)
LIVE_BOTH_DOCKED = bytes.fromhex(
    "70177017701770177017ff0000fc0801016464010100 1c00000c58".replace(" ", "")
)


def test_probe_docked():
    out = p.decode_live_bytes(LIVE_P4_OUT)
    assert out.probe_docked == [True, False] and round((out.probes_f[4] - 32) / 1.8, 1) == 25.7
    assert p.decode_live_bytes(LIVE_BOTH_DOCKED).probe_docked == [True, True]


def test_probe_battery():
    assert p.decode_live_bytes(LIVE).probe_battery == [100, 100]
    assert p.decode_live_bytes(LIVE_CHARGING).probe_battery == [100, 49]


def test_settings_roundtrip():
    assert p.decode_settings_bytes(SETTINGS_OFF) is not None
    assert (
        p.encode_settings(SETTINGS_OFF, fan_on=True) == SETTINGS_ON
    )  # matches the controller's own frame
    t = p.encode_settings(SETTINGS_OFF, grill_target_f10=p.c_to_f10(115))
    s = p.decode_settings_bytes(t)
    assert s and round((s.grill_target_f - 32) / 1.8) == 115


def test_presets():
    got = pr.parse_presets(
        "Brisket wrap: 110 / 70\nbad line\nKip: 150/74\nBrisket wrap: 1 / 2\nRibs: 121,5 / 93"
    )
    assert [(x.name, x.pit, x.core) for x in got] == [
        ("Brisket wrap", 110, 70),
        ("Kip", 150, 74),
        ("Ribs", 121.5, 93),
    ]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)


# ISC-029BW, 23-12-2026: the frame the Inkbird app wrote for a probe 3 alarm at 30 °C (probe
# beeps AND flashes) and the same controller with that alarm cleared from Home Assistant.
APP_P3_ALARM = bytes.fromhex(
    "0000000000000000010001ca0858160c170c175c0302084001000000005c03000000000000000000000000010101000000000000000000080101b2070000080101b2070000080101b2070000080101b2070000080101b207000000000101af1b08102620970b09102620bbe2dc38c1a4010400020002009f61"
)
HA_P3_CLEARED = bytes.fromhex(
    "0000000000000000010000ca0858160c170c170c1702084001000000000000000000000000000000000000010101000000000000000000080101b2070000080101b2070000080101b2070000080101b2070000080101b207000000000101af1b08102620970b09102620bbe2dc38c1a4010400020000009141"
)


def test_029_probe_alarm_matches_the_inkbird_app():
    assert p.encode_settings(HA_P3_CLEARED, alarms_f10={2: 860}) == APP_P3_ALARM
    assert p.encode_settings(APP_P3_ALARM, alarms_f10={2: None}) == HA_P3_CLEARED


def test_029_live_frame_carries_the_state_flags():
    # Wi-Fi DP 101 on 23-12-2026: bytes 21-22 hold the same flags as DP 103 (0x1C00 then)
    live = p.decode_live("cBdwF3AXxAJwF/8AAMoIAQBkAAAAABwAANO1")
    assert live is not None and live.state == 0x1C00
    live = p.decode_live_bytes(
        bytes.fromhex("e8028003d802af02b702000000ca080101646400000000000042a0")
    )
    assert live is not None and live.state == 0


def test_029_wireless_probe_in_the_charger():
    # 23-12-2026: probe 3 out (21.5 °C, 100 %), probe 4 asleep in the charger
    live = p.decode_live("cBdwF3AXxAJwF/8AAMoIAQBkAAAAABwAANO1")
    assert live.probe_battery == [100, None]
    assert live.probe_docked == [False, True]
