"""Coordinator frame handling and writes per model, with a minimal stand-in for Home Assistant.

Home Assistant itself is not needed: the few pieces the coordinator imports are
replaced by tiny stubs, so the per-model logic can be tested anywhere.
"""

import asyncio
import base64
import contextlib
import pathlib
import struct
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components"


def _stub_homeassistant():
    if "homeassistant" in sys.modules and getattr(sys.modules["homeassistant"], "_stub", False):
        return

    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    class HomeAssistantError(Exception):
        def __init__(self, *args, translation_domain=None, translation_key=None, **kw):
            super().__init__(*args or (translation_key,))
            self.translation_key = translation_key

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, name=None, config_entry=None):
            self.hass = hass
            self.updates = 0

        def __class_getitem__(cls, item):
            return cls

        def async_set_updated_data(self, data):
            self.data = data
            self.updates += 1

        def async_update_listeners(self):
            pass

    class Store:
        def __init__(self, *a, **k):
            pass

        async def async_load(self):
            return None

        async def async_save(self, data):
            pass

        def async_delay_save(self, fn, delay):
            pass

    ha = mod("homeassistant")
    ha._stub = True
    mod("homeassistant.config_entries", ConfigEntry=object)
    mod("homeassistant.const", CONF_HOST="host")
    mod("homeassistant.core", HomeAssistant=object, callback=lambda f: f, CALLBACK_TYPE=object)
    mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
    mod("homeassistant.helpers")
    mod("homeassistant.helpers.event", async_track_time_interval=lambda *a, **k: lambda: None)
    mod("homeassistant.helpers.storage", Store=Store)
    mod("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=DataUpdateCoordinator)
    mod("homeassistant.components")
    mod("homeassistant.components.bluetooth")
    mod("bleak")
    mod("bleak.backends")
    mod("bleak.backends.device", BLEDevice=object)
    mod("bleak.exc", BleakError=type("BleakError", (Exception,), {}))
    mod("bleak_retry_connector", BleakClientWithServiceCache=object, establish_connection=None)
    mod("tinytuya")
    pkg = types.ModuleType("inkbird_smoker")
    pkg.__path__ = [str(ROOT / "inkbird_smoker")]
    sys.modules["inkbird_smoker"] = pkg


_stub_homeassistant()
from inkbird_smoker import coordinator as co  # noqa: E402
from inkbird_smoker import frames  # noqa: E402


class FakeBle:
    def __init__(self):
        self.connected = True
        self.writes = []

    async def async_write(self, short, frame):
        self.writes.append((short, frame))


class FakeHass:
    def __init__(self):
        self.bus = types.SimpleNamespace(async_fire=lambda *a, **k: None)
        self.tasks = []

    def async_create_task(self, coro):
        self.tasks.append(coro)

    def run_tasks(self):
        while self.tasks:
            asyncio.run(self.tasks.pop(0))


def make(model):
    c = co.InkbirdCoordinator.__new__(co.InkbirdCoordinator)
    co.DataUpdateCoordinator.__init__(c, FakeHass(), None)
    c.model = co.get_model(model)
    c.data = co.InkbirdState()
    c._wifi = None
    c._settings_lock = co.asyncio.Lock()
    c._written = None
    c._lid_paused = False
    c.lid_pause_enabled = True
    c._lid_writing = False
    c._fan_reported = None
    c._fan_reported_at = 0.0
    c._resume = {}
    c._offline_since = None
    c._offline_alerted = False
    c._stored = {}

    async def _save(data):
        c._saved = data

    c._store = types.SimpleNamespace(async_delay_save=lambda fn, delay: fn(), async_save=_save)
    c._settings_restored = False
    c._dp107_fresh = False
    c._settings_reported = co.asyncio.Event()
    c._ble = FakeBle()
    c.analyzer = co.CookAnalyzer(co.MEAT_PROBES)
    c._store = co.Store()
    c._cook_store = co.Store()
    c._cook_saved = 0.0
    c.targets_fn = lambda: [None] * co.MEAT_PROBES
    c.preset_fn = lambda: None
    c.guard = co.OvershootGuard()
    c._guard_store = co.Store()
    c._guard_written = None
    c._guard_write_at = 0.0
    return c


def test_027_frames_and_writes():
    c = make("isc027bw")
    c._ble_frame("fff2", struct.pack("<HHHHB", 2300, 1500, 6000, 1200, 40) + bytes(11))
    assert c.data.probes_f == [230.0, 150.0, None, 120.0, None] and c.data.fan_pct == 40
    assert round(c.data.probe_c(0)) == 110
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), False))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=107, alarms_c={0: 90}))
    assert c.data.fan_on is False and round(c.data.grill_target_c) == 107
    assert c.data.device_alarms_c[0] == 90.0
    asyncio.run(c.async_write_settings(fan_on=True))
    asyncio.run(c.async_write_settings(grill_target_f10=frames.c_to_f10(121)))
    asyncio.run(c.async_write_device_alarm(1, 95))
    shorts = [s for s, _ in c._ble.writes]
    assert shorts == ["fff1", "fff3", "fff3"]
    assert c.data.fan_on is True and round(c.data.grill_target_c) == 121
    assert c.data.device_alarms_c[:2] == [90.0, 95.0]


def test_007_frames_and_writes():
    c = make("isc007bw")
    c._ble_frame("fff6", struct.pack("<HHHB", 2300, 1500, 6000, 25) + bytes(13))
    assert c.data.probes_f[:3] == [230.0, 150.0, None] and c.data.probes_f[3:] == [None, None]
    c._ble_frame("fff1", bytes([0, 1, 0, 0, 0, 1, 10] + [0] * 13))
    c._ble_frame("fff3", frames.encode_007_targets(bytes(20), pit_target_c=110))
    asyncio.run(c.async_write_settings(fan_on=True, grill_target_f10=frames.c_to_f10(120)))
    assert [s for s, _ in c._ble.writes] == ["fff1", "fff3"]
    assert c.data.fan_on is True and round(c.data.grill_target_c) == 120


def test_writes_need_a_base_frame():
    c = make("isc027bw")
    try:
        asyncio.run(c.async_write_settings(fan_on=True))
    except co.HomeAssistantError as err:
        assert "No settings" in str(err)
    else:
        raise AssertionError("expected an error without a base frame")


# Real ISC-028BW frames over Wi-Fi (DP 101 / DP 102)
LIVE_028 = "4QLfAugC9wLsAgA="
SETTINGS_028 = (
    "AAAAAAAAAMoIDBcMFwwXDBcMFwAAAAAAAAAAAAAAAAAAAAUFBQUFAAAAAAAA/wAAAAAAAP8AAAAAAAD/"
    "AAAAAAAA/wAAAAAAAP8AAAAAAAEBAAAASSYHKAH5QKU="
)


def test_028_reads_its_short_frames():
    c = make("isc028bw")
    c._apply_dps({"103": 0, "109": False})
    c._apply_dps({"101": LIVE_028})
    assert c.data.probes_f == [73.7, 73.5, 74.4, 75.9, 74.8] and c.data.fan_pct == 0
    assert c.data.grill_target_f is None and c.data.fan_on is None  # not in the live frame
    c._apply_dps({"102": SETTINGS_028})
    assert c.data.grill_target_f == 225.0 and c.data.fan_on is False
    c._apply_dps({"101": LIVE_028})
    assert c.data.grill_target_f == 225.0  # a live frame must not wipe the settings


def test_028_no_probe_and_bad_frames():
    c = make("isc028bw")
    live = struct.pack("<5HB", 2250, 6000, 6000, 1400, 6000, 255)
    c._apply_dps({"101": co.base64.b64encode(live).decode()})
    assert c.data.probes_f == [225.0, None, None, 140.0, None] and c.data.fan_pct is None
    c._apply_dps({"101": co.base64.b64encode(live[:-1]).decode()})  # wrong length
    assert c.data.probes_f[0] == 225.0
    broken = bytearray(co.base64.b64decode(SETTINGS_028))
    broken[7] ^= 1
    c._apply_dps({"102": co.base64.b64encode(broken).decode()})  # bad CRC
    assert c.data.settings_raw is None and c.data.grill_target_f is None


# Real frame with regulation on, pit 110 °C, probe 1 target 70 °C
SETTINGS_028_ON = (
    "AQAAAAAAAPwIWBYsBgwXDBcMF0ABWBYAAAAAAAAAAAAAAAUFBQUFAAAAAAAA/wAAAAAAAP8AAAAAAAD/"
    "AAAAAAAA/wAAAAAAAP8AAAAAAAEBQAAASSYHKAH5bhM="
)


class FakeWifi028:
    """Controller stand-in: reports settings back unless told not to."""

    available = True

    def __init__(self, c, echo=True):
        self.c, self.echo, self.sent = c, echo, []

    def send_dps(self, dps):
        self.sent.append(co.base64.b64decode(dps["102"]))
        if self.echo:
            asyncio.get_running_loop().call_soon(self.c._apply_dps, dict(dps))


def _fails(coro):
    try:
        asyncio.run(coro)
    except co.HomeAssistantError:
        return True
    return False


def test_028_writes_change_only_the_wanted_bytes():
    c = make("isc028bw")
    c._wifi = FakeWifi028(c)
    c._apply_dps({"102": SETTINGS_028_ON})
    assert c.data.fan_on is True and round(c.data.grill_target_c) == 110
    base = co.base64.b64decode(SETTINGS_028_ON)

    async def run():
        sent = c._wifi.sent
        await c.async_set_pit_target(121)
        assert {i for i in range(90) if sent[0][i] != base[i]} <= {7, 8}
        assert round(c.data.grill_target_c) == 121
        await c.async_write_settings(fan_on=False)
        assert {i for i in range(90) if sent[1][i] != sent[0][i]} == {0}
        assert c.data.fan_on is False and round(c.data.grill_target_c) == 121
        await c.async_write_settings(fan_on=False)  # already off: nothing sent
        assert len(sent) == 2

    asyncio.run(run())
    assert _fails(c.async_write_device_alarm(0, 70)) and len(c._wifi.sent) == 2


def test_028_two_writes_at_once_keep_both_changes():
    c = make("isc028bw")
    c._wifi = FakeWifi028(c)
    c._apply_dps({"102": SETTINGS_028_ON})

    async def both():
        await asyncio.gather(c.async_set_pit_target(121), c.async_write_settings(fan_on=False))

    asyncio.run(both())
    assert c.data.fan_on is False and round(c.data.grill_target_c) == 121


def test_028_unconfirmed_write_is_an_error(monkeypatch):
    monkeypatch.setattr(co, "CONFIRM_TIMEOUT", 0.05)
    c = make("isc028bw")
    c._wifi = FakeWifi028(c, echo=False)
    c._apply_dps({"102": SETTINGS_028_ON})
    assert _fails(c.async_write_settings(fan_on=False))
    assert c.data.fan_on is None and c.can_write_settings is False  # not shown as off


def test_028_needs_fresh_settings():
    c = make("isc028bw")
    c._wifi = FakeWifi028(c)
    assert c.can_write_settings is False and _fails(c.async_set_pit_target(110))
    c._apply_dps({"102": SETTINGS_028_ON})
    assert c.can_write_settings is True
    c._apply_wifi(False)  # link lost: the frame may be outdated when it is back
    assert c.can_write_settings is False and c.data.grill_target_f is None
    assert _fails(c.async_write_settings(fan_on=True)) and not c._wifi.sent


def test_029_still_uses_its_frames():
    c = make("isc029bw")
    live = bytes.fromhex(
        "af0270177017701770170000 00fc08010164640101001800 00bd82".replace(" ", "")
    )
    c._ble_frame("fff2", live)
    assert c.data.probe_battery == [100, 100] and c.data.probe_docked == [True, True]
    # probe target in the controller: stored in the settings frame (needs one first)
    try:
        asyncio.run(c.async_write_device_alarm(0, 70))
        raise AssertionError("should need a settings frame")
    except co.HomeAssistantError as err:
        assert "no_settings" in str(err)


def test_027_anti_overshoot_steers_pit_target(monkeypatch):
    c = make("isc027bw")
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), True))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=110))
    c._ble_frame(
        "fff2", struct.pack("<HHHHB", 1220, 6000, 6000, 6000, 100) + bytes(11)
    )  # pit 50 °C
    c.hass.run_tasks()
    clock = [1000.0]
    monkeypatch.setattr(co.time, "time", lambda: clock[0])
    asyncio.run(c.async_set_anti_overshoot(True))
    c.hass.run_tasks()
    # approach: the controller gets 110 - 12 = 98 °C, the number still shows 110
    assert c.guard.phase == "approach" and round(c.data.grill_target_c) == 98
    assert c.pit_target_c == 110
    # pit far above target -> brake: regulation off
    clock[0] += 60
    pit_f10 = round((120 * 1.8 + 32) * 10)
    c._ble_frame("fff2", struct.pack("<HHHHB", pit_f10, 6000, 6000, 6000, 0) + bytes(11))
    c.hass.run_tasks()
    assert c.guard.phase == "brake" and c.data.fan_on is False
    # switching it off restores the real target and switches regulation back on ...
    clock[0] += 60
    asyncio.run(c.async_set_anti_overshoot(False))
    c.hass.run_tasks()
    assert round(c.data.grill_target_c) == 110
    fan_writes = [f for short, f in c._ble.writes if short == "fff1"]
    assert frames.decode_027_fan(fan_writes[-1])
    assert c.guard.braked  # ... but the brake is only forgotten once the controller says so
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), True))
    c._run_guard()
    assert not c.guard.braked


def _alerts_module():
    sys.modules["homeassistant.core"].Event = object
    sys.modules.setdefault(
        "homeassistant.helpers.entity_registry",
        types.ModuleType("homeassistant.helpers.entity_registry"),
    )
    sys.modules["homeassistant.helpers"].entity_registry = sys.modules[
        "homeassistant.helpers.entity_registry"
    ]
    dr = sys.modules.setdefault(
        "homeassistant.helpers.device_registry",
        types.ModuleType("homeassistant.helpers.device_registry"),
    )
    dr.async_get = lambda hass: types.SimpleNamespace(
        async_get_device_by_identifier=lambda identifier, entry_id: types.SimpleNamespace(id="dev1")
    )
    sys.modules["homeassistant.helpers"].device_registry = dr
    util = sys.modules.setdefault("homeassistant.util", types.ModuleType("homeassistant.util"))
    util.dt = sys.modules.setdefault(
        "homeassistant.util.dt", types.ModuleType("homeassistant.util.dt")
    )
    from inkbird_smoker import alerts

    return alerts


def test_alert_types_are_separate_from_targets():
    alerts = _alerts_module()
    m = alerts.AlertManager.__new__(alerts.AlertManager)
    phone, tv = "notify.mobile_app_iphone", "notify.living_room_tv"
    m.entry = types.SimpleNamespace(options={"notify_targets": [phone, tv]})
    # not configured: every kind, stall/cook to phones only
    assert m.targets_for("done") == ([phone, tv], False)
    assert m.targets_for("stall") == ([phone, tv], True)
    # only "done" and "pit" ticked
    m.entry.options = {"notify_targets": [phone, tv], "alert_kinds": ["done", "pit"]}
    assert m.targets_for("done")[0] == [phone, tv]
    assert m.targets_for("pit")[0] == [phone, tv]
    assert m.targets_for("near_done")[0] == [] and not m.kind_enabled("stall")
    # nothing ticked: no alerts at all
    m.entry.options = {"notify_targets": [phone], "alert_kinds": []}
    assert all(m.targets_for(k)[0] == [] for k in alerts.ALERT_KINDS)


def _manager(language="nl", options=None):
    alerts = _alerts_module()
    m = alerts.AlertManager.__new__(alerts.AlertManager)
    events, calls = [], []

    class Services:
        async def async_call(self, domain, service, data):
            calls.append((domain, service, data))

    m.hass = types.SimpleNamespace(
        config=types.SimpleNamespace(language=language),
        bus=types.SimpleNamespace(async_fire=lambda ev, data: events.append((ev, data))),
        services=Services(),
        states=types.SimpleNamespace(get=lambda e: None),
    )
    sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda hass: (
        types.SimpleNamespace(async_get=lambda e: None)
    )
    m.entry = types.SimpleNamespace(
        entry_id="e1", options=options or {"notify_targets": ["notify.mobile_app_iphone"]}
    )
    return alerts, m, events, calls


def test_done_alarm_send_and_alert_event():
    _alerts, m, events, calls = _manager()
    # the repeating done alarm passes phones_only/announce (crashed in 3.2.0)
    asyncio.run(
        m._send(
            m._t("done_title", n=2),
            "x",
            critical=True,
            tag="inkbird_done_2",
            phones_only=True,
            announce=True,
        )
    )
    assert calls and calls[0][2]["title"] == "🔥 Probe 2 is klaar!"
    assert events[0][0] == "inkbird_smoker_alert"
    assert (
        events[0][1]["kind"] == "done" and events[0][1]["probe"] == 2 and events[0][1]["critical"]
    )
    # repeats don't fire the event again
    asyncio.run(m._send("t", "x", critical=True, tag="inkbird_done_2", announce=False))
    assert len(events) == 1


def test_alert_language_and_disabled_kinds():
    _, m, events, calls = _manager(language="en")
    assert m._t("pit_title") == "⚠️ Pit temperature off target"
    _, m, events, calls = _manager(
        language="nl-NL",
        options={"notify_targets": ["notify.mobile_app_x"], "alert_kinds": ["done"]},
    )
    assert m._t("pit_title") == "⚠️ Grilltemperatuur wijkt af"
    asyncio.run(m._send("t", "x", critical=False, tag="inkbird_pit", kind="pit"))
    assert events == [] and calls == []  # disabled kind: no notification, no event


class FakeWifi:
    available = True

    def __init__(self):
        self.sent = []

    def send_dps(self, dps):
        self.sent.append(dps)


def test_007_over_wifi_reads_and_writes():
    c = make("isc007bw")
    c._wifi = FakeWifi()
    # values from the tuya-local profile: °C x 100, target in °C
    c._apply_dps(
        {
            "101": 10750,
            "102": 6420,
            "103": -10000,
            "105": 35,
            "106": 1,
            "112": 110,
            "111": 40,
            "114": 70,
            "115": 0,
        }
    )
    d = c.data
    assert (
        round(d.probe_c(0), 1) == 107.5 and round(d.probe_c(1), 1) == 64.2 and d.probe_c(2) is None
    )
    assert d.fan_pct == 35 and d.fan_on is True and round(d.grill_target_c) == 110
    assert d.device_alarms_c[:2] == [70.0, None] and d.fan_speed_setting == 40
    asyncio.run(c.async_write_settings(fan_on=False))
    asyncio.run(c.async_set_pit_target(121))
    asyncio.run(c.async_write_device_alarm(1, 95))
    asyncio.run(c.async_write_fan_speed(60))
    assert c._wifi.sent == [{"106": 0}, {"112": 121}, {"115": 95}, {"106": 0, "111": 60}]
    assert d.fan_on is False and round(d.grill_target_c) == 121 and d.fan_speed_setting == 60
    assert c.fan_mode == "fixed"
    assert c._ble.writes == []  # Wi-Fi preferred, no Bluetooth writes


def test_007_falls_back_to_bluetooth_without_wifi():
    c = make("isc007bw")
    c._wifi = None
    c._ble_frame("fff1", bytes([0, 1, 0, 0, 0, 1, 10] + [0] * 13))
    asyncio.run(c.async_write_settings(fan_on=True))
    assert [s for s, _ in c._ble.writes] == ["fff1"]
    try:
        asyncio.run(c.async_write_fan_speed(50))
    except co.HomeAssistantError as err:
        assert "Wi-Fi" in str(err)
    else:
        raise AssertionError("fixed fan speed needs Wi-Fi")


def test_007_fan_mode_is_clear():
    c = make("isc007bw")
    c._wifi = FakeWifi()
    # the fan mode entities are left out until confirmed on hardware; the logic stays
    assert not c.has_fan_mode
    c._apply_dps({"106": 1, "111": 30})
    assert c.fan_mode == "automatic"  # regulating, even though a speed is stored
    asyncio.run(c.async_set_fan_mode("fixed"))
    assert c._wifi.sent[-1] == {"106": 0, "111": 30} and c.fan_mode == "fixed"
    c.data.fan_speed_setting = None
    try:  # never a guessed speed on a lit fire
        asyncio.run(c.async_set_fan_mode("fixed"))
    except co.HomeAssistantError:
        pass
    else:
        raise AssertionError("fixed speed without a known speed")
    c.data.fan_speed_setting = 30
    asyncio.run(c.async_set_fan_mode("off"))
    assert c._wifi.sent[-1] == {"106": 0, "111": 0} and c.fan_mode == "off"
    asyncio.run(c.async_set_fan_mode("automatic"))
    assert c._wifi.sent[-1] == {"106": 1} and c.fan_mode == "automatic"
    # other models keep the plain "Automatic regulation" switch
    assert not make("isc029bw").has_fan_mode and not make("isc027bw").has_fan_mode


def test_diagnostics_hide_secrets():
    diag_mod = types.ModuleType("homeassistant.components.diagnostics")

    def async_redact_data(data, keys):
        return {k: ("**REDACTED**" if k in keys else v) for k, v in data.items()}

    diag_mod.async_redact_data = async_redact_data
    sys.modules["homeassistant.components.diagnostics"] = diag_mod
    from inkbird_smoker import diagnostics

    c = make("isc007bw")
    c._wifi = FakeWifi()
    c._apply_dps({"101": 10750, "106": 1})
    secret = "0123456789abcdef"
    entry = types.SimpleNamespace(
        version=1,
        minor_version=2,
        data={
            "model": "isc007bw",
            "local_key": secret,
            "host": "192.168.2.26",
            "device_id": "bfxyz",
        },
        options={"notify_targets": ["notify.mobile_app_x"], "near_done_offset": 5},
        runtime_data=types.SimpleNamespace(coordinator=c, probe_targets=[None] * 4, preset=None),
    )
    out = asyncio.run(diagnostics.async_get_config_entry_diagnostics(None, entry))
    text = repr(out)
    assert secret not in text and "192.168.2.26" not in text and "bfxyz" not in text
    assert "mobile_app_x" not in text
    assert out["model"]["key"] == "isc007bw" and out["raw"]["wifi_dps"]["101"] == 10750
    assert round(out["state"]["probes_c"][0], 1) == 107.5 and out["state"]["fan_mode"] is None


def test_029_without_settings_explains_and_greys_out():
    c = make("isc029bw")
    assert c.can_write_settings is False  # switch / pit target shown unavailable

    class Wifi:
        available = True

    for wifi, key in ((None, "no_settings"), (Wifi(), "no_settings_wifi")):
        c._wifi = wifi
        try:
            asyncio.run(c.async_write_settings(fan_on=True))
            raise AssertionError("should fail")
        except co.HomeAssistantError as err:
            assert err.translation_key == key
    assert make("isc027bw").can_write_settings is True


def _live_manager():
    _alerts, m, _events, calls = _manager(
        options={"live_activity_target": "notify.mobile_app_iphone"}
    )
    temps = {1: 60.0}
    data = types.SimpleNamespace(
        probe_c=lambda i: temps.get(i, 110.0 if i == 0 else None), fan_on=True
    )
    m.runtime = types.SimpleNamespace(
        alerts_enabled=True,
        preset=None,
        probe_targets=[90.0, None, None, None],
        coordinator=types.SimpleNamespace(data=data, pit_target_c=110.0),
    )
    m._live_text, m._live_sent_at, m._live_active, m._live_title = None, -1e9, False, None
    m._live_done, m._live_fp, m._live_fan_on, m._seen = False, None, None, {}
    m.live_paused = False
    tasks = []
    m.hass.async_create_task = lambda coro: tasks.append(coro)

    def update():
        m._live_sent_at = -1e9
        m._live_update()
        while tasks:
            asyncio.run(tasks.pop(0))

    return m, temps, data, calls, update


def test_live_activity_updates_are_silent():
    m, temps, _data, calls, update = _live_manager()
    update()  # start: may alert
    temps[1] = 65.0
    update()  # update: silent
    first, second = calls[0][2]["data"], calls[1][2]["data"]
    assert "silent" not in first and second["silent"] is True and second["alert_once"]
    assert calls[0][2]["title"] == "BBQ"
    # choosing a preset: the title can't change on iOS, so end + start a new activity
    m.runtime.preset = "Brisket"
    update()
    assert calls[2][2]["message"] == "clear_notification"
    assert calls[3][2]["title"] == "Brisket" and "silent" not in calls[3][2]["data"]


def test_live_activity_ends_when_done_until_set_up_again():
    m, temps, data, calls, update = _live_manager()
    update()
    temps[1] = 91.0  # target reached: cook done
    update()
    assert calls[-1][2]["message"] == "clear_notification" and m._live_done
    n = len(calls)
    temps[1] = 92.0
    update()
    assert len(calls) == n  # stays off
    data.fan_on = False
    update()
    data.fan_on = True  # regulation switched on again: new cook
    temps[1] = 20.0
    update()
    assert not m._live_done and calls[-1][2]["data"]["live_update"]
    # tapping the done alert (opening the app) also ends it
    m._seen = {"x": asyncio.Event()}
    m._on_app_open(None)
    assert m._live_done
    update()  # sends the clear; nothing new after that
    assert calls[-1][2]["message"] == "clear_notification"
    n = len(calls)
    update()
    assert len(calls) == n
    m.runtime.probe_targets[0] = 70.0  # new probe target re-arms
    update()
    assert not m._live_done


def test_live_activity_switch_off_pauses_until_switched_on():
    m, temps, _data, calls, update = _live_manager()
    update()
    assert m.live_on
    m.set_live(False)  # switched off by hand
    update()
    assert not m.live_on and calls[-1][2]["message"] == "clear_notification"
    n = len(calls)
    m.runtime.preset = "Brisket"  # a new cook would normally start it again...
    temps[1] = 50.0
    update()
    assert len(calls) == n and not m.live_on  # ...but not while paused
    m.set_live(True)
    update()
    assert m.live_on and calls[-1][2]["title"] == "Brisket"


def test_stop_alarm_tells_other_devices():
    m, _temps, _data, _calls, _update = _live_manager()
    fired = []
    m.hass.bus = types.SimpleNamespace(async_fire=lambda ev, data: fired.append(ev))
    m._on_app_open(None)  # nothing running: opening the app says nothing
    assert fired == []
    m.stop_alarms(pressed=True)  # the Stop alarm button always does
    assert fired == ["inkbird_smoker_alarm_stopped"]
    m._seen = {"a": asyncio.Event()}
    m._on_app_open(None)  # a running alarm acknowledged by opening the app
    assert fired.count("inkbird_smoker_alarm_stopped") == 2


def test_done_alert_once_per_target_and_regulation_off():
    _alerts, m, _events, _calls = _manager()
    temps = {1: 60.0}
    writes = []

    async def write_settings(**kw):
        writes.append(kw)

    data = types.SimpleNamespace(probe_c=lambda i: temps.get(i), fan_on=True)
    m.runtime = types.SimpleNamespace(
        alerts_enabled=True,
        stop_when_done=True,
        preset=None,
        probe_targets=[70.0, None, None, None],
        coordinator=types.SimpleNamespace(
            data=data,
            analyzer=types.SimpleNamespace(
                probes=[types.SimpleNamespace(eta=None, stalled=False)] * 4
            ),
            async_write_settings=write_settings,
            async_set_regulation=lambda on: write_settings(fan_on=on),
            lid_paused=False,
            guard=types.SimpleNamespace(braked=False),
        ),
    )
    m._near_latched, m._done_latched = [False] * 4, [False] * 4
    m._latched_for, m._cook_done = [None] * 4, False
    m._near_armed = [False] * 4
    m._done_store = types.SimpleNamespace(async_delay_save=lambda fn, delay: fn())
    m._stalled = [False] * 4
    m._done_tasks = [None] * 4
    started = []
    m.entry.async_create_background_task = lambda hass, coro, name: (
        started.append(name),
        coro.close(),
    )[0]
    tasks = []
    m.hass.async_create_task = lambda coro: tasks.append(coro)

    def run():
        # later checks (pit, offline) need more stubs; the done / cook logic runs first
        with contextlib.suppress(AttributeError):
            m._evaluate()
        while tasks:
            asyncio.run(tasks.pop(0))

    # 25-12-2026: an old "done" (restored after a restart) for a probe that is now cold
    # must not end the cook and switch regulation off
    m._done_latched[0], m._latched_for[0] = True, 70.0
    temps[1] = -1.0
    run()
    assert writes == []
    m._done_latched[0], m._latched_for[0] = False, None
    temps[1] = 60.0
    run()
    temps[1] = 71.0
    run()
    assert started == ["inkbird_done_1"] and writes == [{"fan_on": False}]
    temps[1] = 65.0  # cools below the target ...
    run()
    temps[1] = 71.0  # ... and above again: no second alarm for the same target
    run()
    assert started == ["inkbird_done_1"]
    temps[1] = None  # back in the charger / unplugged ...
    run()
    temps[1] = 71.0  # ... and out again: still done
    run()
    assert started == ["inkbird_done_1"]
    m.runtime.probe_targets[0] = 72.0  # a new target: may alert again
    temps[1] = 73.0
    run()
    assert started == ["inkbird_done_1", "inkbird_done_1"]
    fired = []
    m._fire = lambda *a, **k: fired.append(k.get("kind"))
    m.runtime.probe_targets[0] = 75.0  # new target close above the current 73 °C ...
    run()
    assert "near_done" not in fired  # ... no "almost done" while it is not coming up
    temps[1] = 60.0  # cools down below the window ...
    run()
    temps[1] = 73.0  # ... and comes up into it: now "almost done"
    run()
    assert fired.count("near_done") == 1


def test_029_button_on_controller_stops_alarms():
    c = make("isc029bw")
    stops = []
    c.config_entry = types.SimpleNamespace(
        runtime_data=types.SimpleNamespace(
            alerts=types.SimpleNamespace(stop_alarms=lambda: stops.append(1))
        )
    )
    c.data.device_alarms_c = [None, None, 30.0, None]
    c.data.probes_f = [None, None, None, 87.0, None]  # probe 3 at 30.6 °C
    c._apply_beeping(True)
    c._apply_beeping(False)  # button: probe still at the target
    assert stops == [1]
    c._apply_beeping(True)
    c.data.probes_f[3] = 80.0  # cooled below the target: not the button
    c._apply_beeping(False)
    assert stops == [1]
    c._apply_beeping(True)
    c.data.probes_f[3] = 85.9  # 29.9 °C, just under the target: not the button either
    c._apply_beeping(False)
    assert stops == [1]


def test_029_older_settings_report_does_not_undo_a_write():
    c = make("isc029bw")
    from inkbird_smoker import protocol as pr

    on = pr.encode_settings(bytes(pr.SETTINGS_LEN), fan_on=True)
    sent = []
    c._wifi = types.SimpleNamespace(available=True, send_dps=sent.append)
    c._apply_settings(pr.decode_settings_bytes(on))
    asyncio.run(c._write_tuya_frames(fan_on=False))
    assert sent and c.data.fan_on is False
    c._apply_settings(pr.decode_settings_bytes(on))  # an older report arrives late
    assert c.data.fan_on is False
    off = pr.encode_settings(on, fan_on=False)
    c._apply_settings(pr.decode_settings_bytes(off))  # the controller confirms
    assert c._written is None
    c._apply_settings(pr.decode_settings_bytes(on))  # switched on on the controller itself
    assert c.data.fan_on is True


def test_lid_pause_pauses_and_resumes_regulation():
    c = make("isc029bw")
    writes = []

    async def write(**kw):
        writes.append(kw)
        c.data.fan_on = kw["fan_on"]  # our own copy, not a report from the controller

    c.async_write_settings = write
    c.data.settings_raw = bytes(121)
    c.data.fan_on = True
    c._report_fan(True)
    clock = [100.0]
    co.time.monotonic = lambda: clock[0]
    tasks = []
    c.hass.async_create_task = tasks.append
    c.async_update_listeners = lambda: None

    def step(lid, report=None):
        clock[0] += 20
        if report is not None:
            c._report_fan(report)
        c.analyzer.lid_open = lid
        c._run_lid_pause()
        while tasks:
            asyncio.run(tasks.pop(0))

    step(True)  # lid opened: regulation paused, but still "on" for the user
    assert writes == [{"fan_on": False}] and c.lid_paused
    step(True, report=False)
    assert len(writes) == 1
    step(False)  # pit recovered: switch back on ...
    assert writes[-1] == {"fan_on": True} and c.lid_paused  # ... not confirmed yet
    step(False)  # no report yet: tried again
    assert writes[-1] == {"fan_on": True} and len(writes) == 3 and c.lid_paused
    step(False, report=True)  # the controller confirms
    assert not c.lid_paused
    step(True)  # again, and now the user switches it off during the pause
    asyncio.run(c.async_set_regulation(False))
    step(False)
    assert writes[-1] == {"fan_on": False} and not c.lid_paused
    c.lid_pause_enabled = False  # switched off: nothing happens
    c._report_fan(True)
    n = len(writes)
    step(True)
    assert len(writes) == n


# --- ISC-027BW over Wi-Fi (frames from a real unit, contributed by Tberens82) ---
FRAME_027 = bytes.fromhex(
    "010000000000220b0c1758160c170c17feff581600000000010100000000000000004924040902b61900"
)


def _d027():
    from inkbird_smoker import dps027

    return dps027


def test_027wifi_real_frame_decodes():
    s = _d027().decode_settings(base64.b64encode(FRAME_027).decode())
    assert s is not None and s.fan_on is True
    assert round(s.pit_target_c, 1) == 140.6


def test_027wifi_write_round_trip_keeps_the_rest():
    value = _d027().encode_settings(FRAME_027, fan_on=False, pit_target_c=110)
    s = _d027().decode_settings(value)
    assert s is not None and s.fan_on is False and round(s.pit_target_c) == 110
    assert s.raw[8:40] == FRAME_027[8:40]


def test_027wifi_bad_crc_is_ignored():
    raw = bytearray(FRAME_027)
    raw[6] ^= 1
    assert _d027().decode_settings(base64.b64encode(bytes(raw)).decode()) is None


def test_027wifi_missing_probes():
    assert _d027().missing_probes(0x0E00) == [False, True, True, True]
    assert _d027().missing_probes("x") is None


def test_027wifi_never_writes_without_the_controllers_own_frame():
    c = make("isc027bw")
    c._wifi = FakeWifi()
    c._ble.connected = False
    assert not c.can_write_settings
    try:
        asyncio.run(c.async_write_settings(fan_on=True))
    except co.HomeAssistantError:
        pass
    else:
        raise AssertionError("wrote without a frame from the controller")
    assert c._wifi.sent == []
    c._apply_dps({"107": base64.b64encode(FRAME_027).decode()})  # the controller sends it
    assert c.can_write_settings
    asyncio.run(c.async_write_settings(fan_on=False))
    sent = _d027().decode_settings(c._wifi.sent[-1]["107"])
    assert sent.fan_on is False and round(sent.pit_target_c, 1) == 140.6


def test_diagnostics_hide_the_027_bluetooth_address():
    from inkbird_smoker import diagnostics

    clean = diagnostics._no_address("dp107", FRAME_027)
    assert clean[:34] == FRAME_027[:34] and clean[34:] == bytes(8)
    dps = diagnostics._dps_without_address({"107": base64.b64encode(FRAME_027).decode()})
    assert base64.b64decode(dps["107"])[34:] == bytes(8)


def test_lid_pause_is_off_by_default_and_survives_a_restart():
    from inkbird_smoker import coordinator as real

    src = pathlib.Path(real.__file__).read_text()
    assert "self.lid_pause_enabled = False" in src
    c = make("isc029bw")
    alerted = []
    c.config_entry = types.SimpleNamespace(
        runtime_data=types.SimpleNamespace(
            alerts=types.SimpleNamespace(regulation_not_back_on=lambda: alerted.append(1))
        )
    )
    writes = []
    fail = {"on": True}

    async def write(**kw):
        writes.append(kw)
        if kw["fan_on"] and fail["on"]:
            raise co.HomeAssistantError("not connected")

    c.async_write_settings = write
    c.data.settings_raw = bytes(121)
    c._report_fan(True)
    clock = [100.0]
    co.time.monotonic = lambda: clock[0]
    tasks = []
    c.hass.async_create_task = tasks.append
    c.async_update_listeners = lambda: None

    def step(lid, report=None, dt=20):
        clock[0] += dt
        if report is not None:
            c._report_fan(report)
        c.analyzer.lid_open = lid
        c._run_lid_pause()
        while tasks:
            asyncio.run(tasks.pop(0))

    step(True)
    assert c.lid_paused and c._stored["lid_paused"] is True  # stored for a restart
    c.lid_pause_enabled = False  # switched off during the pause: still switched back on
    step(False, report=False)  # switching back on fails ...
    assert c.lid_paused and not alerted
    step(False, dt=130)  # ... keeps failing: the user gets an alert, once
    step(False, dt=20)
    assert c.lid_paused and alerted == [1]
    fail["on"] = False
    step(False)
    step(False, report=True)  # confirmed by the controller
    assert not c.lid_paused and c._stored["lid_paused"] is False


def test_lid_pause_only_where_regulation_comes_back_for_sure():
    c = make("isc028bw")
    assert not c.lid_pause_possible
    c = make("isc027bw")
    c._ble.connected = False
    assert not c.lid_pause_possible
    c._ble.connected = True
    assert c.lid_pause_possible


def test_lost_wifi_forgets_settings_from_before():
    c = make("isc027bw")
    c._wifi = FakeWifi()
    c._apply_dps({"107": base64.b64encode(FRAME_027).decode()})
    assert c._dp107_fresh
    c._apply_wifi(False)
    assert not c._dp107_fresh and "dp107" not in c.data.ble_raw
    c = make("isc029bw")
    c._settings_restored = False
    c._apply_wifi(False)
    assert c._settings_restored  # live values first before the next write


def test_overshoot_brake_survives_a_restart():
    from inkbird_smoker import overshoot

    g = overshoot.OvershootGuard()
    g.braked = True
    g2 = overshoot.OvershootGuard()
    g2.load(g.as_dict())
    assert g2.braked is True


class ReadBackBle(FakeBle):
    """Bluetooth like the real one: after a write the controller's FFF1 answer is read back."""

    def __init__(self, coordinator, answer_on):
        super().__init__()
        self.c, self.answer_on, self.read_ok = coordinator, answer_on, True

    async def async_write(self, short, frame):
        self.writes.append((short, frame))
        if short != "fff1" or not self.read_ok:
            return False
        self.c._ble_frame("fff1", frames.encode_027_fan(bytes(20), self.answer_on))
        return True


def _alerting(c):
    alerted = []
    c.config_entry = types.SimpleNamespace(
        runtime_data=types.SimpleNamespace(
            alerts=types.SimpleNamespace(regulation_not_back_on=lambda **k: alerted.append(k))
        )
    )
    return alerted


def test_027_own_bluetooth_write_never_confirms_regulation_on(monkeypatch):
    """Through _ble_write: only the controller's read-back can end a brake."""
    c = make("isc027bw")
    c._ble = ble = ReadBackBle(c, answer_on=False)
    alerted = _alerting(c)
    clock = [1000.0]
    monkeypatch.setattr(co.time, "monotonic", lambda: clock[0])
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), False))  # braked: regulation off
    c.guard.braked = True  # e.g. braked before a restart, brake phase over

    def step(dt=20):
        clock[0] += dt
        c._run_guard()
        c.hass.run_tasks()

    step()  # switched back on; the controller answers: still off
    assert frames.decode_027_fan(ble.writes[-1][1]) is True
    assert c.data.fan_on is False and c._fan_reported is False  # answer not overwritten
    step()
    assert c.guard.braked and len(ble.writes) == 2  # retried
    ble.read_ok = False  # read-back fails: our own frame is shown but confirms nothing
    step()
    assert c.data.fan_on is True and c._fan_reported is False and c.guard.braked
    step(dt=130)
    assert alerted == [{}] and c.guard.braked  # still not confirmed: the user is alerted
    ble.read_ok, ble.answer_on = True, True
    step()  # the controller reports regulation on
    step()
    assert not c.guard.braked and alerted == [{}]


def test_switched_off_on_purpose_is_never_paused_or_braked_back_on():
    c = make("isc027bw")
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), True))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=110))
    c.guard.set_target(110)
    c.guard.set_enabled(True)
    c.guard.update(0, 109)
    seen = []

    async def write(**kw):  # over Wi-Fi: no report from the controller for a while
        seen.append((kw, c._fan_reported))

    c.async_write_settings = write
    asyncio.run(c.async_set_regulation(False))
    assert seen == [({"fan_on": False}, None)]  # reset before the write
    # pit 8+ °C above target, lid open: still no brake and no lid pause
    pit_f10 = round((125 * 1.8 + 32) * 10)
    c.analyzer.lid_open = True
    c._ble_frame("fff2", struct.pack("<HHHHB", pit_f10, 6000, 6000, 6000, 0) + bytes(11))
    c.hass.run_tasks()
    c._run_lid_pause()
    c.hass.run_tasks()
    assert not c.guard.braked and not c.lid_paused and len(seen) == 1


def test_safety_alert_when_both_links_drop_during_a_pause(monkeypatch):
    c = make("isc029bw")
    alerted = _alerting(c)
    clock = [1000.0]
    monkeypatch.setattr(co.time, "monotonic", lambda: clock[0])
    c._lid_paused = True
    c.data.wifi_connected = c.data.ble_connected = False
    c._check_offline_pause()
    clock[0] += 60
    c._check_offline_pause()
    assert alerted == []
    clock[0] += 61
    c._check_offline_pause()
    clock[0] += 60
    c._check_offline_pause()
    assert alerted == [{"offline": True}]  # once
    c.data.ble_connected = True  # back: the normal resume (with its own alert) takes over
    c._check_offline_pause()
    assert c._offline_since is None


def test_cook_done_during_a_brake_switches_regulation_off_for_good():
    """Regulation off when done, with the last probe done during an anti-overshoot brake."""
    _alerts, m, _events, _calls = _manager()
    c = make("isc027bw")
    c._ble = ble = ReadBackBle(c, answer_on=True)
    m.runtime = types.SimpleNamespace(
        alerts_enabled=True,
        stop_when_done=True,
        preset=None,
        probe_targets=[70.0, None, None, None],
        coordinator=c,
    )
    m._near_latched, m._done_latched = [False] * 4, [False] * 4
    m._latched_for, m._cook_done = [None] * 4, False
    m._near_armed = [False] * 4
    m._done_store = types.SimpleNamespace(async_delay_save=lambda fn, delay: fn())
    m._stalled = [False] * 4
    m._done_tasks = [None] * 4
    m.entry.async_create_background_task = lambda hass, coro, name: coro.close()
    tasks = []
    m.hass.async_create_task = c.hass.async_create_task = tasks.append

    def run():
        while tasks:
            asyncio.run(tasks.pop(0))

    def frame(pit_c, probe_c):
        f10 = [round((t * 1.8 + 32) * 10) for t in (pit_c, probe_c)]
        c._ble_frame("fff2", struct.pack("<HHHHB", *f10, 6000, 6000, 0) + bytes(11))
        run()
        with contextlib.suppress(AttributeError):  # later checks need more stubs
            m._evaluate()
        run()

    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), True))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=110))
    c.guard.set_target(110)
    c.guard.set_enabled(True)
    c.guard.update(0, 109)
    frame(109, 60)
    ble.answer_on = False  # the brake: the controller reports regulation off
    frame(125, 69)
    assert c.guard.braked and c.data.fan_on is False
    frame(124, 71)  # the last probe is done during the brake
    assert frames.decode_027_fan(ble.writes[-1][1]) is False and not c.guard.braked
    n = len(ble.writes)
    frame(111, 72)  # pit back within 2 °C of its target: nothing switches regulation on
    frame(110, 72)
    assert all(frames.decode_027_fan(f) is False for s, f in ble.writes[n:] if s == "fff1")
    assert c.data.fan_on is False
