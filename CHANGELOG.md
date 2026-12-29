# Changelog

All notable changes. Versions follow [semantic versioning](https://semver.org); entity IDs
and settings are kept across updates (see README → Updates).

## 3.25.2
- 🛡️ **Regulation off when done also during an anti-overshoot brake.** If the last probe was
  done while the guard braked (fan off, no lid pause), the switch-off was skipped and the brake
  later switched regulation back on, on a finished cook. It now also acts during a brake, which
  clears the brake for good

## 3.25.1
Follow-up of the second HACS safety review.
- 🛡️ **Our own Bluetooth write never counts as the controller's confirmation** (ISC-027BW /
  ISC-007BW). Only the FFF1 frame read back from the controller can end a lid pause or brake;
  the frame we sent is only shown when nothing could be read back, and never overwrites a real
  answer
- 🛡️ **Regulation switched off on purpose stays off**: the last reported state is forgotten
  before the write, so nothing can pause or brake (and switch it back on afterwards) until the
  controller has reported again
- 🔔 **Connection lost during a lid pause or brake**: after 2 minutes the safety alert
  *Regulation is still off* is sent too, not only the general offline alert

## 3.25.0
Second safety review for HACS.
- 🛡️ **Settings from before a lost Wi-Fi link are not written back.** ISC-027BW: the DP 107
  frame stops counting as the controller's own when Wi-Fi drops. ISC-029BW: after a lost link,
  regulation and the pit target are taken from the live data before the next write
- 🚪 **Lid pause only where regulation surely comes back**: ISC-029BW, and ISC-027BW while
  Bluetooth is connected (left out for the ISC-028BW and ISC-007BW). A pause only ends when the
  controller itself reports regulation on; a queued or unconfirmed write doesn't count. It is
  retried, also without new data, and after 2 minutes you get an alert (always sent, whatever
  alert types are switched off)
- 📉 **Anti-overshoot only brakes when regulation is on** (as reported by the controller) and
  Bluetooth is connected. Switching regulation off yourself, or *Regulation off when done*,
  clears the brake, so it never switches regulation back on. Releasing the brake also waits for
  the controller to report regulation on, and is retried

## 3.24.1
- 🚪 Lid pause: the paused state is saved right away and again when the integration stops,
  so a reload after an options change straight after a lid opening still switches regulation
  back on

## 3.24.0
Safety review for HACS: everything written to a controller on a lit fire.
- 🛡️ **ISC-027BW over Wi-Fi never writes settings it didn't get from the controller.** The
  built-in frame from another unit is gone, and so is the DP 107 frame from storage. A write
  over Wi-Fi only happens on top of a DP 107 the controller sent in this session; otherwise the
  Bluetooth write is used (it starts from frames read from the controller), or you get an error
- 🛡️ **ISC-029BW:** a settings frame restored after a restart takes regulation and the pit target
  from what the controller reports live, so a write can't put old values back
- 🚪 **Lid pause is off by default**, and the switch is there for every model. When it is on,
  the paused state is stored (a restart during a pause still switches regulation back on), and
  switching back on is retried until it works (a failed attempt is logged as a warning)
- 📉 **Anti-overshoot:** the brake is kept over a restart, and releasing it is retried until it
  works, so the fan can't stay off
- 🔒 **ISC-007BW:** the *Fan mode* select and *Fixed fan speed* number are left out until an owner
  has confirmed them on a lit fire; the normal regulation switch takes their place. A fixed speed
  is never guessed
- 🔒 **Diagnostics:** the Bluetooth address in the ISC-027BW DP 107 frame is blanked

## 3.23.0
- 📶 **ISC-027BW over Wi-Fi.** Temperatures (DP 101), probe presence (DP 108), pit target and
  regulation (DP 107, written back with its CRC) now also work over Wi-Fi, so the controller
  doesn't have to be in Bluetooth range. Detected by its Tuya product id. Captured and tested on
  a real unit by Tberens82, in his fork; probe alarms on the controller stay Bluetooth only

## 3.22.0
Both tested during a real pulled pork cook on a kamado.
- 🚪 **Regulation pauses while the lid is open.** Opening the lid makes the pit drop, so the
  controller blew at full speed and kept blowing after the lid was closed. On a kamado the heat
  stays in the ceramic and only the pit probe has to warm up again, so that gave overshoot. Now
  regulation pauses as soon as the lid opening is seen and switches back on by itself once the
  pit has recovered (the same moment pit monitoring carries on, at most 20 minutes). The
  regulation switch keeps showing *on* (paused). New switch *Pause regulation when the lid
  opens*, on by default
- 🐛 **"Regulation off when done" only for a probe that is done now.** A probe that had reached
  an old target before a restart, and came out of the charger in cold meat, counted as done and
  switched regulation off at the start of a cook

## 3.21.0
All tested on a real ISC-029BW with all four probes, including *Regulation off when done*.
- ✨ **The probe flashes on the controller's display**, like with the Inkbird app: a probe target
  from Home Assistant is now written exactly the way the app writes it (a second copy of the
  target and a mode byte), so the controller beeps *and* flashes
- 🔕 **The button on the controller stops every alert over Bluetooth too**, not only over Wi-Fi:
  the Bluetooth live frame carries the same flags (bytes 21–22). One flag per probe
  (`1 << N`), so it works for every probe, not only probe 3
- 🐛 A beep that ends by itself because the probe dips just under its target is no longer taken
  as the button (that silenced Home Assistant by mistake)
- ⏳ **"Almost done" only on the way up**: no more "almost done" while the meat cools after a cook,
  or right after you set a new target just above the current temperature
- 🐛 **Regulation stayed on after "done"**: Wi-Fi and Bluetooth both report the settings, not always
  in order. An older report right after a change was used as the base of the next write and
  switched regulation back on. Older reports are now ignored for a moment, and writes go one at a time
- 🔋 **Wireless probes in the charger**: a probe in the charger goes to sleep and stops sending.
  No reading from a wireless probe now means *in charger*, and its battery shows unknown instead
  of 0 %
- 📖 README: why Wi-Fi drops after using the Inkbird app, and how to get it back

## 3.20.1
- 🏁 **A finished probe stays finished** until you change its target: putting a wireless probe
  back in its charger (or unplugging a probe) and taking it out again no longer gives a new
  "done" alert, and this is now kept over a Home Assistant restart too

## 3.20.0
- 🔕 **ISC-029BW: the button on the controller stops every alert.** Pressing it while the
  controller beeps now also stops the alarm in Home Assistant, on phones and on other devices
  that listen to `inkbird_smoker_alarm_stopped` (a Toon, a speaker). Found on a real unit:
  DP 103 bit `0x0008` is set while the controller beeps. A beep that ends because the probe
  cooled below its target is not taken as the button. Needs Wi-Fi.
- 🔔 New binary sensor **Controller beeping** (ISC-029BW over Wi-Fi)
- ✅ Controller alarm confirmed for wireless probe 3 on the ISC-029BW

## 3.19.0
- 🆕 **ISC-028BW works over Wi-Fi**: its own shorter frames are now read, so pit and probe 1–4
  temperatures and fan output show up. Pit target and automatic regulation can be set from
  Home Assistant and only count once the controller reports them back. Detected by its Tuya
  product id. Thanks to @tsoome for capturing the frames and testing on a real unit (#2)
  - pit target and regulation stay unknown after a restart until a setting changes once on
    the controller or in the app (the controller only reports them on a change)
  - not yet: probe targets in the controller, Regulation off when done, Bluetooth
- 🛡️ All Wi-Fi models: commands still waiting when the connection drops are discarded instead
  of being sent later, so an old command can't undo a newer change

## 3.18.2
- 🐛 The new **Regulation off when done** switch from 3.18.0 was not added to the device

## 3.18.1
- 🔎 Setting up / reconfiguring via the Smart Life / Tuya account: Inkbird controllers are listed
  first (🔥) and picked automatically when there is only one. When the account holds no Inkbird
  at all, the step says so and tells you to add the controller in Smart Life first, instead of
  showing only lamps and gateways.

## 3.18.0
- 📟 **ISC-029BW beeps by itself**: probe targets set in Home Assistant (directly or via a preset)
  now also go to the controller, which beeps while the probe is at or above its target. Found
  together with a user on a real unit; probe 1 and 2 confirmed, 3 and 4 follow the same pattern.
  Stopping the alarm in Home Assistant (Seen, app opened, Stop alarm, …) silences the controller too.
- 🏁 **Done is done**: one "done" / "almost done" alert per target — no new alerts when the meat
  cools a little and warms up again; a new target starts over
- 🌀 New switch **Regulation off when done**: the fan stops once every probe reached its target
- ✏️ "Probe N alarm on controller" is now called "Probe N target on controller"

## 3.17.0
- 🔕 **Stop the alarm everywhere**: acknowledging "probe done" (Seen, opening the HA app, the
  *Stop alarm* button) now fires `inkbird_smoker_alarm_stopped`, a new device trigger
  *"Probe done" alarm stopped* and a *stop* action in the blueprint, so a display, speaker or
  lights you alerted can stop too

## 3.16.2
- 🔁 After switching to a replacement controller, Home Assistant no longer offers it again under
  *Discovered*: the integration remembers the new Bluetooth address it found

## 3.16.1
- 🔁 **Replacement controller**: *Configure → Reconfigure* with a new controller now also finds
  its Bluetooth by name and forgets the old unit's saved settings. Entities, history and
  settings in Home Assistant stay the same.

## 3.16.0
- 🌍 **German and French**: setup screens, alerts, Live Activity, device triggers and repair
  notices now also in Deutsch and Français (entity names stay English)
- 🛠️ **Repair notice** under *Settings → Repairs* when an ISC-029BW / ISC-028BW keeps sending
  temperatures but no settings for 10 minutes, with what to do; it disappears by itself
- 🔒 Security policy, Dependabot, removal instructions and a quality-scale self-assessment

## 3.15.1
- 🔧 Uses Home Assistant's new device lookup (no deprecation warning in the log on HA 2026.12)

## 3.15.0
- 🧩 **Device triggers**: in the automation editor pick *Device → your Inkbird → Probe done*
  (or almost done, pit off target, stall, offline, cook finished). They follow your alert
  settings: only the alert types you switched on, nothing while Alerts is off.
- 📘 **Blueprint** to forward alerts to a speaker, TV, display or lights, with an optional
  louder action for "probe done" — one-click import from the README
- 🏷️ The empty preset now shows as *None* / *Geen* in your own language
- 🧪 Tests now also run against a real Home Assistant, and releases are published automatically

## 3.14.0
- 📍 **Area during setup**: pick where the controller is (e.g. Garden). The device is placed there
  before its entities exist, so the entity IDs get the area right away
  (`sensor.garden_inkbird_isc_029bw_pit`) and don't change when you assign the area afterwards.

## 3.13.1
- ↩️ Pit target shows *unknown* again when the controller reports none (undoes 3.12.1): the
  dashboard shows what the controller says, not an old value

## 3.13.0
- 📱 **Live Activity switch**: shows whether it runs and follows the cook by itself. Switch it off
  and it stays off — no automatic start — until you switch it on again. On the example dashboard.

## 3.12.1
- 🎯 Pit target no longer shows *unknown* when a live frame carries no target: the last known
  target (e.g. from the saved settings) is kept

## 3.12.0
- 🏁 **Live Activity ends when the cook is done** (every probe reached its target) and when you tap
  the "probe is done" alert / open the app. It stays off until you set up a new cook: regulation
  on, another preset, or a new probe or pit target.
- 🔕 Opening the Home Assistant app (e.g. by tapping the alert) still stops the repeating
  critical "done" alerts

## 3.11.0
- 🏷️ **Live Activity shows the preset** as its title (e.g. *Brisket*) instead of *BBQ* when one is
  chosen. iOS can't rename a running activity, so choosing a preset starts a fresh one.

## 3.10.3
- 🤫 **Live Activity updates are silent**: only the start may alert — no more buzzing and lighting
  up the screen on every degree. Updates at most once a minute. Alerts still come through as usual.
  (3.10.2 had this too, but still showed version 3.10.1)

## 3.10.1
- ✏️ Shorter name in Home Assistant: **Inkbird Smoker Controller** (the models are listed in the README)

## 3.10.0
- 📝 **Presets as a to-do list**: add, edit, switch off (tick) and reorder presets right on your
  dashboard — the preset list updates at once, no restart
- 🛡️ **Pit monitoring** switch and **Pit margin** number on the dashboard (same settings as
  Configure → Alert types / Thresholds)
- 📊 Example dashboard (English + 🇳🇱 Dutch) in the familiar layout: Grill · Meat · Status ·
  Cook log · Manage presets, one graph for pit + probes

## 3.9.1
- 🔒 ISC-029BW / ISC-028BW: *Automatic regulation* and *Set pit target* show as unavailable until the
  controller has sent its settings, instead of a switch that only gives an error
- 💬 Clear error in your own language when the controller hasn't sent its settings yet, with what to do

## 3.9.0
- 🧭 **Clearer setup**: short model labels (connection · probes · tested/experimental),
  connection choices with icons, Bluetooth field only when a controller is in range
- 📱 Tip for scanning the QR code when you set up on the same phone
- 🔎 **Finds the controller on your network by itself** when Tuya's LAN broadcast fails
  (scans Home Assistant's own network for the controller)
- 🔔 Alert targets with readable names: 📱 phones by name, 🔔 other notify entities
- 🎨 Icons for every entity, changing with the state (fan off, regulation off, alerts off…)
- 📊 **New example dashboard**: standard cards only, unplugged probes hidden automatically
- 🧪 ISC-027BW marked experimental in the setup

## 3.8.1
- ✏️ Model names written the same everywhere: ISC-029BW · ISC-028BW · ISC-027BW · ISC-007BW
- 🇳🇱 "Find it by its Bluetooth name" is translated too

## 3.8.0
- 🩺 **Download diagnostics** (Settings → Devices & services → ⋮): all raw data, with the
  local key, IP, device ID and Bluetooth address removed
- 🔑 **Re-authentication**: when the controller rejects its local key (e.g. after re-pairing
  in the app), Home Assistant asks you to log in again — entities and settings are kept
- 🔁 **Reconfigure**: new controller, IP address or local key without losing anything
- 🔒 Local key field is masked in the setup screens
- 🧹 Code check (ruff) and formatting in CI; issue templates; contributing guide

## 3.7.0
- 💨 Clear split between **Automatic regulation** and **Fixed speed (no regulation)**
- *Regulation* → **Automatic regulation**, *Fan speed* → **Fan output**
- ISC-007BW over Wi-Fi: **Fan mode** select (Automatic · Fixed speed · Off) — 🧪 untested

## 3.6.0
- 📶 **ISC-007BW over Wi-Fi** incl. fixed fan speed, from tuya-local's data points — 🧪 untested
- Smart Life login also finds controllers that were renamed in the app

## 3.5.0
- 🔄 Safe updates: automatic settings migration, unique_id guard test, auto-update example

## 3.4.0
- 📱 **Smart Life app login (QR code)** — no Tuya developer account needed

## 3.3.0
- 🌍 Alert texts in Home Assistant's language (English, Dutch)
- 📣 Event `inkbird_smoker_alert` for every alert
- 🇳🇱 Dutch setup and configuration screens
- 🐛 Fix: repeating "probe done" alarm (3.2.0)

## 3.2.0
- ☑️ **Alert types**: choose which alerts are sent, separate from where they go

## 3.1.0
- 📉 Experimental **anti-overshoot** for the ISC-027BW

## 3.0.0 / 3.0.1
- New integration domain `inkbird_smoker`; repository renamed to Inkbird-Smoker-Controller

## 2.0.0
- 🔥 **Multi-model**: ISC-029BW, ISC-028BW, ISC-027BW, ISC-007BW, detected automatically

## 1.2.0
- ⏱️ Time to done, 🧱 stall detection, 🚪 lid-open detection, 📒 cook log

## 1.1.x
- First releases for the ISC-029BW: Bluetooth + Wi-Fi, alerts, presets, Live Activity,
  battery and charger status of the wireless probes
