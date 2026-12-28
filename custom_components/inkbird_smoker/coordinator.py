"""Push-based coordinator: merges Bluetooth and Wi-Fi (Tuya LAN) data for every model."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import dps007, dps027, frames
from .analysis import CookAnalyzer
from .ble import InkbirdBle
from .const import (
    BEEPING_BIT,
    CONF_BLE_ADDRESS,
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_MODEL,
    CONF_PROTOCOL_VERSION,
    DEFAULT_PROTOCOL_VERSION,
    DOMAIN,
    DP_LIVE,
    DP_SETTINGS,
    DP_STATE,
    EVENT_COOK_FINISHED,
    FAN_AUTO,
    FAN_FIXED,
    FAN_OFF,
    GRILL_UNPLUGGED_BIT,
    LID_RESUME_ALERT,
    LID_RESUME_RETRY,
    MEAT_PROBES,
    PROBE_COUNT,
    SOURCE_BLUETOOTH,
    SOURCE_OFFLINE,
    SOURCE_WIFI,
)
from .models import FAMILY_FFF3, FAMILY_ISC007, FAMILY_TUYA_FRAMES, Model, get_model
from .overshoot import OvershootGuard
from .protocol import (
    LiveData,
    SettingsData,
    _b64,
    c_to_f10,
    decode_live_028,
    decode_live_bytes,
    decode_settings_028,
    decode_settings_bytes,
    encode_settings,
    encode_settings_028,
)
from .tuya import TuyaLink

_LOGGER = logging.getLogger(__name__)
CONFIRM_TIMEOUT = 10  # s for the ISC-028BW to report a changed setting back


@dataclass
class InkbirdState:
    wifi_connected: bool = False
    ble_connected: bool = False
    probes_f: list[float | None] = field(default_factory=lambda: [None] * PROBE_COUNT)
    grill_target_f: float | None = None
    fan_on: bool | None = None
    fan_pct: int | None = None
    probe_battery: list[int | None] = field(default_factory=lambda: [None, None])
    probe_docked: list[bool | None] = field(default_factory=lambda: [None, None])
    # probe alarms stored in the controller itself (ISC-027BW / ISC-007BW), °C per meat probe
    device_alarms_c: list[float | None] = field(default_factory=lambda: [None] * MEAT_PROBES)
    controller_beeping: bool = False  # the controller itself beeps now (ISC-029BW, DP 103)
    # last raw frames per characteristic (base for writes on ISC-027BW / ISC-007BW)
    ble_raw: dict[str, bytes] = field(default_factory=dict)
    settings_raw: bytes | None = None
    raw_dps: dict[str, Any] = field(default_factory=dict)
    # fixed fan speed setting (ISC-007BW over Wi-Fi), %
    fan_speed_setting: int | None = None
    raw_ble_live: bytes | None = None

    @property
    def available(self) -> bool:
        return self.wifi_connected or self.ble_connected

    @property
    def source(self) -> str:
        if self.ble_connected:
            return SOURCE_BLUETOOTH
        if self.wifi_connected:
            return SOURCE_WIFI
        return SOURCE_OFFLINE

    def probe_c(self, slot: int) -> float | None:
        f = self.probes_f[slot]
        return None if f is None else (f - 32) / 1.8

    @property
    def grill_target_c(self) -> float | None:
        f = self.grill_target_f
        return None if f is None else (f - 32) / 1.8


class InkbirdCoordinator(DataUpdateCoordinator[InkbirdState]):
    """Both links stay up when possible; every frame is a fresh snapshot.

    Bluetooth pushes on every change (sub-second), Wi-Fi every ~69 s.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.model: Model = get_model(entry.data.get(CONF_MODEL))
        self.device_id: str = entry.unique_id or entry.data.get(CONF_DEVICE_ID) or entry.entry_id
        self.data = InkbirdState()
        self._store: Store[dict[str, str]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.settings")
        # ISC-028BW: one write at a time, each confirmed by the controller's own report
        self._settings_lock = asyncio.Lock()
        self._lid_paused = False
        self._lid_writing = False
        # regulation as the controller itself reported it (never our own optimistic copy)
        self._fan_reported: bool | None = None
        self._offline_since: float | None = None  # both links lost during a pause / brake
        self._offline_alerted = False
        self._fan_reported_at = 0.0
        # switching regulation back on after a lid pause or a brake: until the controller
        # reports it on. reason -> [first attempt, last attempt, alert sent]
        self._resume: dict[str, list[Any]] = {}
        # switch "Pause regulation when the lid opens": off unless the user switches it on
        self.lid_pause_enabled = False
        self._dp107_fresh = False  # ISC-027BW: DP 107 received from the controller this session
        self._stored: dict[str, Any] = {}
        # ISC-029BW: settings frame restored from storage, not (yet) sent by the controller
        self._settings_restored = False
        # ISC-029BW: what we last wrote, and until when an older frame may still come in
        # (Wi-Fi and Bluetooth both report settings, not always in order)
        self._written: tuple[bytes, float] | None = None
        self._settings_reported = asyncio.Event()
        self._wifi: TuyaLink | None = None
        if self.model.wifi and entry.data.get(CONF_HOST) and entry.data.get(CONF_LOCAL_KEY):
            self._wifi = TuyaLink(
                device_id=entry.data[CONF_DEVICE_ID],
                host=entry.data[CONF_HOST],
                local_key=entry.data[CONF_LOCAL_KEY],
                version=entry.data.get(CONF_PROTOCOL_VERSION, DEFAULT_PROTOCOL_VERSION),
                on_dps=self._dps_from_thread,
                on_available=self._wifi_from_thread,
                dp_list={FAMILY_ISC007: dps007.DP_LIST, FAMILY_FFF3: dps027.DP_LIST}.get(
                    self.model.family
                ),
                on_auth_failure=lambda: hass.loop.call_soon_threadsafe(self._auth_failed),
            )
        # Time to done, stall, lid open and the cook log
        self.analyzer = CookAnalyzer(MEAT_PROBES)
        self._cook_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.cooks")
        self._cook_saved = 0.0
        # experimental anti-overshoot (only models with anti_overshoot)
        self.guard = OvershootGuard()
        self._guard_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}.overshoot"
        )
        self._guard_written: float | None = None
        self._guard_write_at = 0.0
        self._unsub_tick: Callable[[], None] | None = None
        # set by __init__.py: current probe targets (°C) and preset name
        self.targets_fn: Callable[[], list[float | None]] = lambda: [None] * MEAT_PROBES
        self.preset_fn: Callable[[], str | None] = lambda: None
        self._ble = InkbirdBle(
            hass,
            entry,
            self.model,
            entry.data.get(CONF_BLE_ADDRESS),
            on_frame=self._ble_frame,
            on_connected=self._ble_connected,
        )

    @property
    def has_wifi(self) -> bool:
        return self._wifi is not None

    @property
    def ble_address(self) -> str | None:
        return self._ble.address

    async def async_start(self) -> None:
        self.analyzer.load(await self._cook_store.async_load())
        self.guard.load(await self._guard_store.async_load())
        self._unsub_tick = async_track_time_interval(self.hass, self._tick, timedelta(minutes=1))
        stored = await self._store.async_load()
        # The ISC-028BW only sends settings when they change, so a stored frame could show an
        # old pit target for a long time: leave it unknown there.
        if (
            stored
            and stored.get("settings")
            and self.data.settings_raw is None
            and not self.model.short_frames
        ):
            with contextlib.suppress(ValueError):
                self._apply_settings(self._decode_settings(bytes.fromhex(stored["settings"])))
                self._settings_restored = True
        # a lid pause that was running when Home Assistant stopped: switched back on below
        self._lid_paused = bool(stored and stored.get("lid_paused"))
        if stored:
            self._stored = {k: v for k, v in stored.items() if k in ("settings", "lid_paused")}
        if self._wifi:
            self._wifi.start()
        self._ble.start()

    async def async_stop(self) -> None:
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None
        await self._cook_store.async_save(self.analyzer.as_dict())
        await self._guard_store.async_save(self.guard.as_dict())
        # also on a reload (options change), not only when Home Assistant stops
        await self._store.async_save(dict(self._stored))
        await self._ble.async_stop()
        if self._wifi:
            await self.hass.async_add_executor_job(self._wifi.stop)

    # --- shared ---------------------------------------------------------
    def _decode_live(self, frame: bytes | None) -> LiveData | None:
        return decode_live_028(frame) if self.model.short_frames else decode_live_bytes(frame)

    def _decode_settings(self, frame: bytes | None) -> SettingsData | None:
        if self.model.short_frames:
            return decode_settings_028(frame)
        return decode_settings_bytes(frame)

    @callback
    def _apply_live(self, live: LiveData | None) -> None:
        if live is None:
            return
        self.data.probes_f = live.probes_f
        self.data.fan_pct = live.fan_pct
        if self.model.short_frames:
            return  # pit target and regulation only come with the settings frame
        self.data.grill_target_f = live.grill_target_f  # unknown when the controller says so
        self.data.fan_on = live.fan_on
        self._report_fan(live.fan_on)
        self.data.probe_battery = live.probe_battery
        self.data.probe_docked = live.probe_docked

    # --- analysis -------------------------------------------------------
    @callback
    def _analyze(self) -> None:
        d = self.data
        finished = self.analyzer.update(
            time.time(),
            d.probe_c(0),
            [d.probe_c(i) for i in range(1, PROBE_COUNT)],
            self.targets_fn(),
            self.pit_target_c,
            self.preset_fn(),
        )
        self._after_analysis(finished)
        self._run_guard()
        self._run_lid_pause()

    # --- pause regulation while the lid is open --------------------------
    @property
    def lid_paused(self) -> bool:
        """Regulation is on, but paused by us because the lid was opened."""
        return self._lid_paused

    @callback
    def _save_store(self) -> None:
        data = dict(self._stored)
        self._store.async_delay_save(lambda: data, 2)

    @callback
    def _set_lid_paused(self, paused: bool) -> None:
        if paused != self._lid_paused:
            self._lid_paused = paused
            self._stored["lid_paused"] = paused
            # right away, not delayed: a restart or reload just after must still see it
            self.hass.async_create_task(self._store.async_save(dict(self._stored)))

    @property
    def lid_pause_possible(self) -> bool:
        """Only where Home Assistant can be sure to switch regulation back on.

        ISC-029BW: always (it reports regulation over Bluetooth and Wi-Fi). ISC-027BW: only
        while Bluetooth is connected. Other models: never.
        """
        if self.model.family == FAMILY_TUYA_FRAMES and not self.model.short_frames:
            return self.can_write_settings
        if self.model.family == FAMILY_FFF3:
            return self._ble.connected
        return False

    @callback
    def _report_fan(self, on: bool | None) -> None:
        if on is None:
            return
        self._fan_reported, self._fan_reported_at = on, time.monotonic()

    @callback
    def _run_lid_pause(self) -> None:
        """Lid opened: stop blowing until the pit has recovered (same as the pit monitoring).

        A kamado keeps its heat in the ceramic; only the pit probe has to warm up again.
        Blowing during and after the opening makes it overshoot. The paused state is stored
        and only ends when the controller itself reports regulation on again.
        """
        lid = self.analyzer.lid_open
        if self._lid_paused:
            if not lid:  # also when the switch was turned off during the pause
                self._ensure_regulation_on("lid")
            return
        if (
            lid
            and self.lid_pause_enabled
            and not self._lid_writing
            and self._fan_reported is True
            and self.lid_pause_possible
        ):
            self.hass.async_create_task(self._lid_pause())

    async def _lid_pause(self) -> None:
        self._lid_writing = True
        # paused before the write: if it fails, the controller may still have switched off,
        # and the pause only ends once the controller reports regulation on
        self._set_lid_paused(True)
        try:
            await self.async_write_settings(fan_on=False)
            _LOGGER.debug("Lid opened: regulation paused")
        except HomeAssistantError as err:
            _LOGGER.warning("Lid opened, regulation pause not confirmed: %s", err)
        finally:
            self._lid_writing = False
        self.async_update_listeners()

    @callback
    def _ensure_regulation_on(self, reason: str) -> None:
        """Switch regulation back on (lid pause over, brake released) until it is confirmed.

        Done only when the controller itself reports regulation on after the first attempt;
        a write that was only queued, or not confirmed, is retried every LID_RESUME_RETRY s.
        After LID_RESUME_ALERT s without a confirmation the user gets an alert.
        """
        now = time.monotonic()
        state = self._resume.setdefault(reason, [now, 0.0, False])
        first, last, alerted = state
        if self._fan_reported is True and self._fan_reported_at > first:
            self._resume.pop(reason, None)
            self._resume_done(reason)
            return
        if not alerted and now - first >= LID_RESUME_ALERT:
            state[2] = True
            runtime = getattr(self.config_entry, "runtime_data", None)
            if (alerts := getattr(runtime, "alerts", None)) is not None:
                alerts.regulation_not_back_on()
            _LOGGER.warning("Regulation is still not back on (%s); the user was alerted", reason)
        if now - last < LID_RESUME_RETRY or self._lid_writing or not self.can_write_settings:
            return
        state[1] = now
        self.hass.async_create_task(self._write_regulation_on(reason))

    async def _write_regulation_on(self, reason: str) -> None:
        self._lid_writing = True
        try:
            await self.async_write_settings(fan_on=True)
        except HomeAssistantError as err:
            _LOGGER.warning("Regulation not switched back on yet (%s, retrying): %s", reason, err)
        finally:
            self._lid_writing = False
        self.async_update_listeners()

    @callback
    def _resume_done(self, reason: str) -> None:
        if reason == "lid":
            self._set_lid_paused(False)
            _LOGGER.debug("Lid closed and pit recovered: regulation confirmed on")
        elif reason == "brake":
            self.guard.braked = False
            self.hass.async_create_task(self._guard_store.async_save(self.guard.as_dict()))
        self.async_update_listeners()

    async def async_set_regulation(self, on: bool) -> None:
        """Regulation on / off from the user (or a finished cook): ends a lid pause or brake."""
        if not on:
            # switched off on purpose: nothing may pause or brake (and so switch it back on
            # afterwards) until the controller has reported again, and the pause / brake
            # ends now, so nothing switches it back on during the write either
            self._fan_reported = None
            await self._end_pause_and_brake()
        await self.async_write_settings(fan_on=on)
        if on:
            await self._end_pause_and_brake()

    async def _end_pause_and_brake(self) -> None:
        self._set_lid_paused(False)
        self._resume.clear()
        if self.guard.braked:
            # the brake must never switch regulation back on after this
            self.guard.clear_brake()
            await self._guard_store.async_save(self.guard.as_dict())

    # --- anti-overshoot (experimental) -----------------------------------
    @property
    def guard_active(self) -> bool:
        return self.model.anti_overshoot and self.guard.enabled

    @property
    def pit_target_c(self) -> float | None:
        """The pit target the user asked for (not the stepped one the guard sends)."""
        if self.guard_active and self.guard.target is not None:
            return self.guard.target
        return self.data.grill_target_c

    @callback
    def _run_guard(self) -> None:
        if not self.model.anti_overshoot:
            return
        if self.guard.enabled:
            # only brake when regulation is on (reported by the controller) and Home
            # Assistant can be sure to switch it back on: Bluetooth connected
            may_brake = self._fan_reported is True and self._ble.connected
            before = (self.guard.offset, self.guard.braked)
            action = self.guard.update(
                time.time(), self.data.probe_c(0), self.analyzer.lid_open, may_brake=may_brake
            )
            if (self.guard.offset, self.guard.braked) != before:
                self.hass.async_create_task(self._guard_store.async_save(self.guard.as_dict()))
            self.hass.async_create_task(self._apply_guard(action))
        if self.guard.braked and not self.guard.braking:
            # released, switched off, or braked before a restart: regulation back on,
            # until the controller confirms it
            self._ensure_regulation_on("brake")

    async def _apply_guard(self, action: Any) -> None:
        now = time.time()
        try:
            if action.fan_on is False:
                await self.async_write_settings(fan_on=False)
            target = action.controller_target
            if (
                target is not None
                and (self._guard_written is None or abs(target - self._guard_written) >= 0.5)
                and now - self._guard_write_at >= 30
            ):
                self._guard_write_at = now
                await self.async_write_settings(grill_target_f10=c_to_f10(target))
                self._guard_written = target
        except HomeAssistantError as err:
            _LOGGER.debug("Anti-overshoot write skipped: %s", err)

    async def async_set_pit_target(self, celsius: float) -> None:
        """Pit target from the user (number, preset): via the guard when it is on."""
        if self.guard_active:
            self.guard.set_target(celsius)
            self._guard_written = None
            self._guard_write_at = 0.0
            self._run_guard()
            self.async_update_listeners()
            return
        await self.async_write_settings(grill_target_f10=c_to_f10(celsius))

    async def async_set_anti_overshoot(self, enabled: bool) -> None:
        if enabled and self.guard.target is None and self.data.grill_target_c is not None:
            self.guard.target = round(self.data.grill_target_c)
        action = self.guard.set_enabled(enabled)
        self._guard_written = None
        self._guard_write_at = 0.0
        await self._guard_store.async_save(self.guard.as_dict())
        if not enabled:
            await self._apply_guard(action)
        self._run_guard()  # also: switched off while braked -> regulation back on
        self.async_update_listeners()

    @callback
    def _tick(self, _now: Any = None) -> None:
        if self.analyzer.tick(time.time()):
            self._after_analysis(True)
            self.async_set_updated_data(self.data)
        # also without new data (link lost): keep trying to switch regulation back on
        self._run_guard()
        self._run_lid_pause()
        self._check_offline_pause()

    @callback
    def _check_offline_pause(self) -> None:
        """Both links lost during a lid pause or brake: no temperatures, so the pause can't
        end and regulation may stay off. Send the safety alert after LID_RESUME_ALERT s."""
        if self.data.available or not (self._lid_paused or self.guard.braked):
            self._offline_since = None
            return
        now = time.monotonic()
        if self._offline_since is None:
            self._offline_since, self._offline_alerted = now, False
        elif not self._offline_alerted and now - self._offline_since >= LID_RESUME_ALERT:
            self._offline_alerted = True
            runtime = getattr(self.config_entry, "runtime_data", None)
            if (alerts := getattr(runtime, "alerts", None)) is not None:
                alerts.regulation_not_back_on(offline=True)
            _LOGGER.warning("Connection lost during a lid pause or brake; the user was alerted")

    @callback
    def _after_analysis(self, finished: bool) -> None:
        if finished:
            self.hass.bus.async_fire(EVENT_COOK_FINISHED, self.analyzer.log[0])
            self.hass.async_create_task(self._cook_store.async_save(self.analyzer.as_dict()))
        elif self.analyzer.cook and time.time() - self._cook_saved > 300:
            # Bluetooth sends a frame every second: save at most every 5 minutes
            self._cook_saved = time.time()
            self.hass.async_create_task(self._cook_store.async_save(self.analyzer.as_dict()))

    @callback
    def _apply_settings(self, settings: SettingsData | None, *, ours: bool = False) -> None:
        if settings is None:
            return
        if not ours and self._written is not None:
            frame, until = self._written
            if settings.raw == frame or time.monotonic() > until:
                self._written = None  # the controller has it (or enough time has passed)
            else:
                # an older report from before our write: using it as the base of the next
                # write would undo what we just changed (regulation back on, alarm back)
                return
        if not ours:
            self._settings_restored = False  # the controller sent its own
            self._report_fan(settings.fan_on)
        if settings.raw != self.data.settings_raw:
            self._stored["settings"] = settings.raw.hex()
            self._save_store()
        self.data.settings_raw = settings.raw
        self.data.fan_on = settings.fan_on
        if settings.grill_target_f is not None:
            self.data.grill_target_f = settings.grill_target_f
        if self.model.device_alarms:
            self.data.device_alarms_c = [
                None if f is None else (f - 32) / 1.8 for f in settings.alarms_f
            ]

    # --- writing ----------------------------------------------------------
    async def async_write_settings(
        self, *, fan_on: bool | None = None, grill_target_f10: int | None = None
    ) -> None:
        """Change regulation (fan) and/or the pit target on the controller."""
        family = self.model.family
        if family == FAMILY_TUYA_FRAMES:
            await self._write_tuya_frames(fan_on=fan_on, grill_target_f10=grill_target_f10)
            return
        pit_c = None if grill_target_f10 is None else (grill_target_f10 / 10 - 32) / 1.8
        if family == FAMILY_FFF3 and self._wifi_ready and self._dp107_fresh:
            self._send_027(fan_on=fan_on, pit_target_c=pit_c)
        elif family == FAMILY_FFF3:
            # Bluetooth starts from frames read from the controller itself. Over Wi-Fi only
            # a DP 107 the controller sent in this session is used (it sends it on a change):
            # anything else could put old or foreign settings on a lit fire.
            if not self._ble.connected:
                if self._wifi_ready:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN, translation_key="no_settings_wifi"
                    )
                raise HomeAssistantError("The controller is not connected")
            if fan_on is not None:
                await self._ble_write("fff1", frames.encode_027_fan(self._base("fff1"), fan_on))
            if pit_c is not None:
                await self._ble_write(
                    "fff3", frames.encode_027_targets(self._base("fff3"), pit_target_c=pit_c)
                )
        elif family == FAMILY_ISC007 and self._wifi_ready:
            self._send_007(dps007.encode(fan_on=fan_on, target_c=pit_c))
        elif family == FAMILY_ISC007:
            if fan_on is not None:
                await self._ble_write("fff1", frames.encode_007_fan(self._base("fff1"), fan_on))
            if pit_c is not None:
                await self._ble_write(
                    "fff3", frames.encode_007_targets(self._base("fff3"), pit_target_c=pit_c)
                )

    async def async_write_device_alarm(self, index: int, celsius: float | None) -> None:
        """Probe alarm stored in the controller itself (it beeps). index = meat probe 0-based."""
        if self.model.family == FAMILY_TUYA_FRAMES:
            await self._write_tuya_frames(
                alarms_f10={index: None if celsius is None else c_to_f10(celsius)}
            )
            return
        if self.model.family == FAMILY_FFF3:
            frame = frames.encode_027_targets(self._base("fff3"), alarms_c={index: celsius})
        elif self.model.family == FAMILY_ISC007 and self._wifi_ready:
            self._send_007(dps007.encode(alarm=(index, celsius)))
            return
        elif self.model.family == FAMILY_ISC007:
            frame = frames.encode_007_targets(self._base("fff3"), alarms_c={index: celsius})
        else:
            raise HomeAssistantError(f"The {self.model.name} has no probe alarms in the controller")
        await self._ble_write("fff3", frame)

    # --- fan mode: automatic regulation / fixed speed / off ----------------
    @property
    def has_fan_mode(self) -> bool:
        """Fan mode select + fixed fan speed instead of the regulation switch.

        Left out until an ISC-007BW owner has confirmed on a lit fire what regulation off
        (DP 106) plus a fixed blower speed (DP 111) really does.
        """
        return False

    @property
    def fan_mode(self) -> str | None:
        d = self.data
        if d.fan_on is None:
            return None
        if d.fan_on:
            return FAN_AUTO
        return FAN_FIXED if (d.fan_speed_setting or 0) > 0 else FAN_OFF

    async def async_set_fan_mode(self, mode: str, speed: int | None = None) -> None:
        """Automatic: the controller regulates. Fixed: regulation off, fan at a set speed. Untested."""
        if not self.model.fixed_fan:
            raise HomeAssistantError(f"The {self.model.name} has no fixed fan speed setting")
        if not self._wifi_ready:
            raise HomeAssistantError("The fan mode needs the Wi-Fi connection")
        if mode == FAN_AUTO:
            self._send_007(dps007.encode(fan_on=True))
        elif mode == FAN_FIXED:
            speed = speed or self.data.fan_speed_setting
            if not speed:
                raise HomeAssistantError("Set a fixed fan speed first")
            self._send_007(dps007.encode(fan_on=False, fan_speed=speed))
        elif mode == FAN_OFF:
            self._send_007(dps007.encode(fan_on=False, fan_speed=0))
        else:
            raise HomeAssistantError(f"Unknown fan mode {mode}")

    async def async_write_fan_speed(self, percent: int) -> None:
        """Fixed fan speed: switches to fixed mode (no regulation) at this speed."""
        if percent <= 0:
            await self.async_set_fan_mode(FAN_OFF)
        else:
            await self.async_set_fan_mode(FAN_FIXED, percent)

    @property
    def can_write_settings(self) -> bool:
        """False while pit target / regulation cannot be changed (yet)."""
        if self.model.short_frames:
            return self._wifi_ready and self.data.settings_raw is not None
        if self.model.family == FAMILY_TUYA_FRAMES:
            return self.data.settings_raw is not None
        if self.model.family == FAMILY_FFF3:
            return self._ble.connected or (self._wifi_ready and self._dp107_fresh)
        return True

    @property
    def _wifi_ready(self) -> bool:
        return self._wifi is not None and self._wifi.available

    def _send_007(self, dps: dict[str, Any]) -> None:
        """ISC-007BW: write data points over Wi-Fi and show the result right away."""
        assert self._wifi is not None
        self._wifi.send_dps(dps)
        self._apply_007(dps)
        self.async_set_updated_data(self.data)

    def _send_027(self, *, fan_on: bool | None, pit_target_c: float | None) -> None:
        """ISC-027BW: one settings frame over Wi-Fi, on top of what the controller sent."""
        assert self._wifi is not None
        value = dps027.encode_settings(
            self.data.ble_raw["dp107"], fan_on=fan_on, pit_target_c=pit_target_c
        )
        self._wifi.send_dps({dps027.DP_SETTINGS: value})
        self._apply_027({dps027.DP_SETTINGS: value}, ours=True)
        self.async_set_updated_data(self.data)

    def _apply_027(self, dps: dict[str, Any], *, ours: bool = False) -> bool:
        """ISC-027BW Wi-Fi data points. True when temperatures changed."""
        state = self.data
        temps = None
        if dps027.DP_LIVE in dps and (temps := dps027.decode_live(dps[dps027.DP_LIVE])):
            state.probes_f = (temps.probes_f + [None] * PROBE_COUNT)[:PROBE_COUNT]
            state.fan_pct = temps.fan_pct
        if (missing := dps027.missing_probes(dps.get(dps027.DP_PROBES))) is not None:
            for slot, gone in enumerate(missing):
                if gone:
                    state.probes_f[slot] = None
        if dps027.DP_SETTINGS in dps and (
            settings := dps027.decode_settings(dps[dps027.DP_SETTINGS])
        ):
            # only a frame the controller sent in this session is a safe base for a write
            self._dp107_fresh = True
            state.ble_raw["dp107"] = settings.raw
            state.fan_on = settings.fan_on
            if not ours:
                self._report_fan(settings.fan_on)
            if settings.pit_target_c is not None:
                state.grill_target_f = settings.pit_target_c * 1.8 + 32
        return temps is not None or dps027.DP_PROBES in dps

    def _apply_007(self, dps: dict[str, Any]) -> None:
        up = dps007.decode(dps)
        state = self.data
        for slot, c in up.temps_c.items():
            state.probes_f[slot] = None if c is None else c * 1.8 + 32
        if up.fan_pct is not None:
            state.fan_pct = up.fan_pct
        if up.fan_on is not None:
            state.fan_on = up.fan_on
        if up.target_c is not None:
            state.grill_target_f = up.target_c * 1.8 + 32
        if up.fan_speed_setting is not None:
            state.fan_speed_setting = up.fan_speed_setting
        for i, c in up.alarms_c.items():
            state.device_alarms_c[i] = c

    def _base(self, short: str) -> bytes:
        base = self.data.ble_raw.get(short)
        if base is None:
            raise HomeAssistantError(
                "No settings received from the controller yet, try again in a moment"
            )
        return base

    async def _ble_write(self, short: str, frame: bytes) -> None:
        if not self._ble.connected:
            raise HomeAssistantError(f"The {self.model.name} is not connected via Bluetooth")
        try:
            read_back = await self._ble.async_write(short, frame)
        except Exception as err:
            raise HomeAssistantError(f"Bluetooth write failed: {err}") from err
        if not read_back:
            # no answer read back: show what we sent, but it is not the controller's report,
            # so it never confirms regulation on (and never overwrites a real answer)
            self._ble_frame(short, frame, ours=True)

    async def _write_tuya_frames(
        self,
        *,
        fan_on: bool | None = None,
        grill_target_f10: int | None = None,
        alarms_f10: dict[int, int | None] | None = None,
    ) -> None:
        """ISC-029BW: send the last settings frame back with fields changed."""
        if self.model.short_frames:
            if alarms_f10:
                raise HomeAssistantError(
                    f"Probe targets on the {self.model.name} can only be changed on the controller"
                )
            await self._write_028(fan_on, grill_target_f10)
            return
        async with self._settings_lock:  # one write at a time, each on top of the last
            base = self.data.settings_raw
            if base is None:
                # The ISC-029BW only accepts a complete settings frame, which it sends
                # over Wi-Fi (DP 102) or Bluetooth (FFF5). Without it there is nothing to edit.
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="no_settings_wifi" if self._wifi_ready else "no_settings",
                )
            if self._settings_restored:
                # a frame from before a restart: take regulation and the pit target from what
                # the controller reports live now, so a write can't put old values back
                if fan_on is None:
                    fan_on = self.data.fan_on
                if grill_target_f10 is None and self.data.grill_target_f is not None:
                    grill_target_f10 = round(self.data.grill_target_f * 10)
            frame = encode_settings(
                base, fan_on=fan_on, grill_target_f10=grill_target_f10, alarms_f10=alarms_f10
            )
            if self._wifi and self._wifi.available:
                self._wifi.send_dps({DP_SETTINGS: base64.b64encode(frame).decode()})
            elif self._ble.connected:
                try:
                    await self._ble.async_write("fff5", frame)
                except Exception as err:
                    raise HomeAssistantError(f"Bluetooth write failed: {err}") from err
            else:
                raise HomeAssistantError("The controller is not connected")
            self._apply_settings(decode_settings_bytes(frame), ours=True)
            self._written = (frame, time.monotonic() + 5)
            self.async_set_updated_data(self.data)

    async def _write_028(self, fan_on: bool | None, grill_target_f10: int | None) -> None:
        """ISC-028BW: change regulation / pit target and wait until the controller reports it.

        State only changes with that report, never because we sent something. Without it we no
        longer know the controller's settings, so they become unknown and writing is blocked.
        """
        async with self._settings_lock:
            base = self.data.settings_raw
            if self._wifi is None or not self._wifi.available or base is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="no_settings_wifi" if self._wifi_ready else "no_settings",
                )
            frame = encode_settings_028(base, fan_on=fan_on, grill_target_f10=grill_target_f10)
            if frame == base:
                return
            self._settings_reported.clear()
            self._wifi.send_dps({DP_SETTINGS: base64.b64encode(frame).decode()})
            try:
                async with asyncio.timeout(CONFIRM_TIMEOUT):
                    while not self._has_settings(fan_on, grill_target_f10):
                        await self._settings_reported.wait()
                        self._settings_reported.clear()
            except TimeoutError as err:
                self._forget_settings()
                self.async_set_updated_data(self.data)
                raise HomeAssistantError(
                    f"The {self.model.name} did not confirm the change: check the controller"
                ) from err

    def _has_settings(self, fan_on: bool | None, grill_target_f10: int | None) -> bool:
        settings = self._decode_settings(self.data.settings_raw)
        return (
            settings is not None
            and (fan_on is None or settings.fan_on == fan_on)
            and (grill_target_f10 is None or settings.grill_target_f == grill_target_f10 / 10)
        )

    @callback
    def _forget_settings(self) -> None:
        self.data.settings_raw = None
        self.data.fan_on = None
        self.data.grill_target_f = None

    # --- Wi-Fi (worker thread) --------------------------------------------
    def _dps_from_thread(self, dps: dict[str, Any]) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_dps, dps)

    def _wifi_from_thread(self, available: bool) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_wifi, available)

    @callback
    def _apply_wifi(self, available: bool) -> None:
        self.data.wifi_connected = available
        if not available:
            # changes made while we are away are not reported: writing an old frame back
            # would undo them
            if self.model.short_frames:
                self._forget_settings()
            elif self.model.family == FAMILY_FFF3:
                self._dp107_fresh = False
                self.data.ble_raw.pop("dp107", None)
            elif self.model.family == FAMILY_TUYA_FRAMES:
                # take regulation and the pit target from the live data before a write
                self._settings_restored = True
        self.async_set_updated_data(self.data)

    @callback
    def _apply_dps(self, dps: dict[str, Any]) -> None:
        state = self.data
        state.wifi_connected = True
        state.raw_dps.update(dps)
        if self.model.family == FAMILY_ISC007:
            self._apply_007(dps)
            if dps007.DP_PIT in dps or dps007.DP_P1 in dps or dps007.DP_P2 in dps:
                self._analyze()
            self.async_set_updated_data(state)
            return
        if self.model.family == FAMILY_FFF3:
            if self._apply_027(dps):
                self._analyze()
            self.async_set_updated_data(state)
            return
        if DP_LIVE in dps:
            self._apply_live(self._decode_live(_b64(str(dps[DP_LIVE]))))
        if isinstance(dps.get(DP_STATE), int):
            if dps[DP_STATE] & GRILL_UNPLUGGED_BIT:
                state.probes_f[0] = None
            if not state.ble_connected:  # Bluetooth reports the same, faster
                self._apply_beeping(bool(dps[DP_STATE] & BEEPING_BIT))
        if DP_SETTINGS in dps:
            self._apply_settings(self._decode_settings(_b64(str(dps[DP_SETTINGS]))))
            if self.model.short_frames:
                self._settings_reported.set()
        if DP_LIVE in dps or DP_STATE in dps:
            self._analyze()
        self.async_set_updated_data(state)

    @callback
    def _apply_beeping(self, beeping: bool) -> None:
        """Follow the controller's own alarm; its button stops it while the probe is still done.

        The beep also ends when the probe drops below the target or when Home Assistant clears
        the target; only a stop while an armed probe is still at its target counts as the button.
        """
        was = self.data.controller_beeping
        self.data.controller_beeping = beeping
        if not was or beeping:
            return
        still_done = any(
            target is not None
            and (temp := self.data.probe_c(i + 1)) is not None
            and temp >= target  # the beep also ends by itself when the probe dips below
            for i, target in enumerate(self.data.device_alarms_c)
        )
        runtime = getattr(self.config_entry, "runtime_data", None)
        alerts = getattr(runtime, "alerts", None)
        if still_done and alerts is not None:
            _LOGGER.debug("Alarm stopped with the button on the controller")
            alerts.stop_alarms()

    @callback
    def _auth_failed(self) -> None:
        """The local key no longer works (re-paired in the app): ask the user to log in again."""
        _LOGGER.warning("The Inkbird rejects the local key; starting re-authentication")
        self.config_entry.async_start_reauth(self.hass)

    # --- Bluetooth (event loop) -------------------------------------------
    @callback
    def _ble_connected(self, connected: bool) -> None:
        self.data.ble_connected = connected
        if connected:
            self._remember_ble_address()
        self.async_set_updated_data(self.data)

    @callback
    def _remember_ble_address(self) -> None:
        """Found by name (e.g. after a replacement): keep its address, so Bluetooth discovery
        doesn't offer this controller as a new device."""
        entry = self.config_entry
        address = self._ble.address
        if not address or entry.data.get(CONF_BLE_ADDRESS):
            return
        runtime = getattr(entry, "runtime_data", None)
        if runtime is not None:
            runtime.skip_reload = True  # only data changes, no need to restart
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_BLE_ADDRESS: address}
        )

    @callback
    def _ble_frame(self, short: str, frame: bytes, *, ours: bool = False) -> None:
        """A frame read from the controller, or (ours=True) one we just sent ourselves."""
        family = self.model.family
        state = self.data
        if family == FAMILY_TUYA_FRAMES:
            if short == "fff2":
                live = self._decode_live(frame)
                if live is None:
                    return
                state.raw_ble_live = frame
                self._apply_live(live)
                if live.state is not None and not self.model.short_frames:
                    self._apply_beeping(bool(live.state & BEEPING_BIT))
                self._analyze()
            elif short == "fff5":
                self._apply_settings(self._decode_settings(frame))
            self.async_set_updated_data(state)
            return

        temps = targets = None
        if family == FAMILY_FFF3:
            if short == "fff2":
                temps = frames.decode_027_temps(frame)
            elif short == "fff1" and (fan := frames.decode_027_fan(frame)) is not None:
                state.ble_raw["fff1"] = frame[:20]
                state.fan_on = fan
                if not ours:
                    self._report_fan(fan)
            elif short == "fff3":
                targets = frames.decode_027_targets(frame)
                if targets:
                    state.ble_raw["fff3"] = frame[:20]
        elif family == FAMILY_ISC007:
            if short == "fff6":
                temps = frames.decode_007_temps(frame)
            elif short == "fff1" and (fan := frames.decode_007_fan(frame)) is not None:
                state.ble_raw["fff1"] = frame[:20]
                state.fan_on = fan
                if not ours:
                    self._report_fan(fan)
            elif short == "fff3":
                targets = frames.decode_007_targets(frame)
                if targets:
                    state.ble_raw["fff3"] = frame[:20]
        if temps is not None:
            state.raw_ble_live = frame
            probes = (temps.probes_f + [None] * PROBE_COUNT)[:PROBE_COUNT]
            state.probes_f = probes
            state.fan_pct = temps.fan_pct
            self._analyze()
        if targets is not None:
            if targets.pit_target_c is not None:
                state.grill_target_f = targets.pit_target_c * 1.8 + 32
            state.device_alarms_c = (targets.alarms_c + [None] * MEAT_PROBES)[:MEAT_PROBES]
        self.async_set_updated_data(state)
