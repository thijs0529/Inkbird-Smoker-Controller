<p align="center">
  <img src="custom_components/inkbird_smoker/brand/icon.png" width="96" alt="Inkbird Smoker Controller">
</p>

<h1 align="center">Inkbird Smoker Controller for Home Assistant</h1>

<p align="center">
  <b>ISC-029BW · ISC-028BW · ISC-027BW · ISC-007BW</b><br>
  Local Bluetooth + Wi-Fi · pit control · probe alerts · HACS
</p>

<p align="center">
  <a href="https://github.com/hacs/default"><img src="https://img.shields.io/badge/HACS-Default-41BDF5.svg" alt="HACS Default"></a>
  <a href="https://github.com/thijs0529/Inkbird-Smoker-Controller/releases"><img src="https://img.shields.io/github/v/release/thijs0529/Inkbird-Smoker-Controller" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT"></a>
  <a href="https://community.home-assistant.io/t/inkbird-smoker-controller-local-integration-for-isc-029bw-isc-028-bw-isc-027bw-and-isc-007bw-hacs/1040013"><img src="https://img.shields.io/badge/Forum-Home%20Assistant-41BDF5.svg" alt="Forum"></a>
  <a href="https://thijs0529.github.io/Inkbird-Smoker-Controller/"><img src="https://img.shields.io/badge/Website-GitHub%20Pages-c4471f.svg" alt="Website"></a>
</p>

> **Unofficial** — not affiliated with or endorsed by Inkbird.

One integration for INKBIRD BBQ, smoker and kamado controllers.
It recognises your model and only shows what that model has.

<sub>🔎 Also known as: ISC-029-BW · ISC029BW · ISC-028-BW · ISC028 · ISC-027BW 2.0 · S27 · ISC007BW —
Inkbird smoker fan controller / BBQ temperature controller for Kamado Joe, Big Green Egg,
Primo, Vision Grill, Weber and other kamado and charcoal grills.</sub>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=thijs0529&repository=Inkbird-Smoker-Controller&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=inkbird_smoker"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add integration"></a>
</p>

---

## ✨ What it does

- 🌡️ Pit and meat temperatures, live
- 🎯 Set the pit target
- 🔄 Switch the fan regulation on and off
- 🔔 Alerts on your phone when the meat is done
- ⏱️ Time to done, per probe
- 🧱 Stall alert, so you know when to wrap
- 🚪 Lid open: no false alerts, and optionally no overshoot afterwards
- 📟 The controller beeps too, and its button stops all alerts
- 🍖 Presets: pit and meat target in one tap
- 📱 Live Activity / Live Update on phones
- 📒 Cook log
- 📡 Local, no cloud while cooking
- 🛡️ Safe on a lit fire: only writes settings the controller sent itself, and a pause only
  ends when the controller confirms regulation is back on

## 📸 Screenshots

<p align="center">
  <img src="docs/screenshots/dashboard.jpg" width="300" alt="BBQ dashboard: pit gauge, regulation, fan, pit target, preset">
  <img src="docs/screenshots/graph.jpg" width="300" alt="Pit and probe temperatures; the dip at 9:12 is the lid being opened">
</p>
<p align="center">
  <img src="docs/screenshots/live-activity-stall.jpg" width="300" alt="iPhone Live Activity and the stall alert">
  <img src="docs/screenshots/stall-done.jpg" width="300" alt="Alert: probe out of the stall after 95 minutes">
</p>

<sub>A pulled pork cook on a kamado. The dip in the graph is the lid being opened.</sub>

## 🔥 Models

| Model | Connection | Status |
|---|---|---|
| **ISC-029BW** | Bluetooth + Wi-Fi | ✅ tested |
| **ISC-028BW** | Wi-Fi | 🧪 tested on one unit |
| **ISC-027BW** | Bluetooth + Wi-Fi | 🧪 tested on one unit |
| **ISC-007BW** | Bluetooth + Wi-Fi | 🧪 not tested yet |

🧪 Own one? A [test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose)
with the diagnostics file helps a lot.

## 📦 Install

The integration is in the default HACS store (since December 2026).

1. Open **HACS**, search for **Inkbird Smoker Controller** and click **Download**
   (or use the **Open in HACS** button above).
2. Restart Home Assistant.
3. Go to **Settings → Devices & services**. Your controller shows up as *Discovered*,
   or use **Add integration → Inkbird Smoker Controller**.

For Bluetooth you need a Bluetooth adapter on the Home Assistant host, or an
[ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html).
Shelly devices don't work for this.

<details>
<summary>Added it as a custom repository before?</summary>

<br>

Nothing to do: updates keep coming. You can remove the custom repository entry
(HACS → **⋮ → Custom repositories**) without losing anything.

</details>

## 🔌 Connect your model

<details>
<summary><b>ISC-029BW</b></summary>

<br>

1. Add the controller in the **Smart Life** app (not the INKBIRD app).
2. Add the integration and choose **ISC-029BW**.
3. Choose **Smart Life app login**.
4. In Smart Life go to **Me → ⚙️ → Account and Security → User Code**,
   and type that code in Home Assistant.
5. Scan the QR code with the Smart Life app. Done.

> 📱 Setting up on the same phone? Open the setup on a computer, or show a screenshot of the
> QR code on a second screen.

⚠️ When you remove the controller from Smart Life, **never choose "erase data"**.

<details>
<summary>Other ways to connect</summary>

<br>

| Option | You need |
|---|---|
| 📶 Tuya IoT project | Access ID + Secret of a free project on [platform.tuya.com](https://platform.tuya.com) |
| ✍️ Manual | IP address, device ID and local key |
| 🔵 Bluetooth only | Nothing, but the pit target and regulation need Wi-Fi once |

</details>

</details>

<details>
<summary><b>ISC-028BW</b></summary>

<br>

Same steps as the ISC-029BW, choose **ISC-028BW**.

Good to know:

- The pit target and regulation show up after you change a setting once,
  on the controller or in the app.
- Probe alarms on the controller and *Regulation off when done* are not available yet.

</details>

<details>
<summary><b>ISC-027BW</b></summary>

<br>

1. Close the INKBIRD app (the controller allows one Bluetooth connection).
2. Add the integration and choose **ISC-027BW**.
3. Choose **Bluetooth only**, or **Smart Life app login** for Bluetooth + Wi-Fi.

Probe alarms on the controller work over Bluetooth only. Over Wi-Fi alone, the pit target and
regulation can be changed once the controller has sent its own settings (it does that when a
setting changes, so change the pit target once on the controller or in the app). Home Assistant
never writes settings it didn't get from the controller itself.

<details>
<summary>📉 Anti-overshoot (experimental)</summary>

<br>

The ISC-027BW tends to blow at full speed until the pit target and then overshoot,
especially on a kamado. Switch on **Anti-overshoot** and set your pit target as usual:

| Phase | What happens |
|---|---|
| ⬇️ Approaching | Controller gets a lower target (your target − learned offset, start 12 °C) |
| 🪜 Stepping up | +3 °C every 2 min, only while the pit rises < 1 °C/min |
| 🎯 Holding | Controller has your real target |
| 🛑 Brake | Pit ≥ 8 °C above target → fan off until within 2 °C |

After each cook the overshoot is measured and the offset adjusts (4–30 °C). The
**Anti-overshoot** sensor shows the phase, the learned offset and the last overshoot.
Your pit target number keeps showing *your* target; *Pit target* shows what the
controller currently has. Pit-deviation alerts use your target.

> Still light only a small amount of charcoal: no controller can take back heat that is
> already in the fire.

</details>

</details>

<details>
<summary><b>ISC-007BW</b></summary>

<br>

- **Wi-Fi:** add the controller in Smart Life, add the integration, choose **ISC-007BW**
  and **Smart Life app login**.
- **Bluetooth only:** close the INKBIRD app, add the integration, choose **ISC-007BW**
  and **Bluetooth only**.

🧪 Wi-Fi is untested on a real ISC-007BW.

A fixed fan speed (regulation off, DP 106, plus a blower speed, DP 111) is **left out** until an
owner has confirmed on a lit fire what the controller does with it. Please report the model,
firmware and what you saw in a [test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose).

</details>

## 🔔 Alerts

During setup you choose **where** alerts go (phones, TVs, displays) and **which** alerts
you want. You can change both later under **Configure**.

| Alert | |
|---|---|
| 🚨 Probe done | Repeats until you tap *Seen* or press the button on the controller |
| ⏳ Almost done | With the expected time |
| 🧱 Stall | At the start and at the end |
| 🌡️ Pit off target | Not while the lid is open |
| 📒 Cook finished | A short summary |

> 📱 iPhone: allow **Critical alerts** and **Live Activities** for the Home Assistant app.

<details>
<summary>Presets</summary>

<br>

**Configure → Cook presets**, one per line, `Name: pit / meat` in °C:

```
Brisket wrap: 110 / 70
Pulled pork: 110 / 95
```

You can also add and change them in the *Presets* list on your dashboard.

</details>

<details>
<summary>Your own automations</summary>

<br>

- 🧩 **Device triggers**: *Automation → Add trigger → Device → your Inkbird* →
  *Probe done*, *Probe almost done*, *Pit off target*, *Stall*, *Controller offline*, *Cook finished*,
  *"Probe done" alarm stopped*
- 📘 **Blueprint** — forward every alert to a speaker, TV, display or lights, with an optional
  louder action for "probe done" and a *stop* action when you acknowledge it:

  [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fthijs0529%2FInkbird-Smoker-Controller%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Finkbird_smoker%2Fforward_alerts.yaml)

- 📣 **Event** `inkbird_smoker_alert` with `device_id`, `kind` (`done` · `near_done` · `stall` ·
  `pit` · `offline` · `cook`), `probe`, `title`, `message`, `critical` — and
  `inkbird_smoker_alarm_stopped` when the "probe done" alarm is acknowledged or stopped:

```yaml
automation:
  - alias: BBQ alert on the living room display
    triggers:
      - trigger: event
        event_type: inkbird_smoker_alert
    actions:
      - action: notify.send_message
        target:
          entity_id: notify.living_room_display
        data:
          title: "{{ trigger.event.data.title }}"
          message: "{{ trigger.event.data.message }}"
```

</details>

## 📚 More

<details>
<summary>📋 All entities</summary>

<br>

| Entity | Type | Models |
|---|---|---|
| Pit, Probe 1–N | Sensor | all |
| Pit target | Sensor + Number | all |
| Automatic regulation | Switch | all — starts / stops the automatic mode |
| Fan output | Sensor | all — what the fan does now (read only) |
| Probe N target | Number | all |
| Probe N done at | Sensor | all |
| Probe N stall | Binary sensor | all |
| Lid open | Binary sensor | all |
| Cook log | Sensor | all |
| Preset | Select | all |
| Presets | To-do list | all — add, edit, switch off and reorder presets from the dashboard |
| Live Activity | Switch | all (with a Live Activity phone set) — off by hand = paused until you switch it on |
| Pit monitoring · Pit margin | Switch · Number | all — alert when the pit drifts more than the margin from its target |
| Alerts · Stop alarm | Switch · Button | all |
| Probe N target on controller | Number | 029 · 027 · 007 — follows the probe target, 0 = off (029: all four confirmed) |
| Controller beeping | Binary sensor | 029 — on while the controller itself beeps |
| Pause regulation when the lid opens | Switch | 029 · 027 (only while Bluetooth is connected) — **off by default**. When on: no blowing while the lid is open, back on by itself once the pit has recovered. The pause only ends when the controller itself reports regulation on; it is retried until then, and you get an alert if that takes more than 2 minutes |
| Regulation off when done | Switch | all except 028 — fan stops once every probe reached its target |
| Anti-overshoot (experimental) | Switch + Sensor | 027 |
| Probe 3/4 battery · in charger | Sensor · Binary sensor | 029 |
| Connection · Online · Raw data | Diagnostic | all |

</details>

<details>
<summary>📊 Example dashboard</summary>

<br>

[`examples/dashboard.yaml`](examples/dashboard.yaml) · 🇳🇱 [`examples/dashboard_nl.yaml`](examples/dashboard_nl.yaml)
— standard cards only, nothing extra to install:

- 🔥 **Grill** — gauge, automatic regulation, fan, pit target, pit monitoring + margin, preset, one graph of pit + probes
- 🥩 **Meat** — per probe its temperature and target slider, *done at* with °C/h, stall
- 🔋 Wireless probe battery (ISC-029BW) · ℹ️ status · 📒 cook log with the last 10 cooks · 📝 manage presets

Probes that are not plugged in are hidden automatically.

1. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, open it
2. ✏️ → ⋮ → **Raw configuration editor**, paste the file
3. Replace `inkbird_isc_029bw` with the prefix of your entity IDs
   (e.g. `sensor.backyard_inkbird_isc_029bw_pit` → `backyard_inkbird_isc_029bw`)

</details>

<details>
<summary>🔄 Updates and removing</summary>

<br>

New versions show up under **Settings → Updates**. Your settings, entities and cook log
are kept.

To install updates automatically:

```yaml
automation:
  - alias: Update Inkbird Smoker Controller automatically
    triggers:
      - trigger: state
        entity_id: update.inkbird_smoker_controller
        to: "on"
    actions:
      - action: update.install
        target:
          entity_id: update.inkbird_smoker_controller
      - action: homeassistant.restart
```

Check the entity ID under **Settings → Entities** (search for *Inkbird Smoker Controller*).
Tip: restart at a quiet moment, not during a cook — add a condition on the *Cook log*
sensor not being `cooking`.

**Removing:** **Settings → Devices & services → Inkbird Smoker Controller → ⋮ → Delete**,
then **HACS → Inkbird Smoker Controller → ⋮ → Remove** and restart. Nothing on the
controller is changed.

</details>

<details>
<summary>❓ FAQ and problems</summary>

<br>

<details>
<summary><b>The controller is not found over Bluetooth</b></summary>

<br>

- Close the INKBIRD / Smart Life app: the controller allows **one** Bluetooth connection.
- Home Assistant needs a **connectable** Bluetooth adapter or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) with
  `active: true` within ~10 m. **Shelly** devices scan passively and cannot connect.
- Add it manually: **Add integration → Inkbird Smoker Controller** and pick the model.

</details>

<details>
<summary><b>"Controller not found on your network" during setup</b></summary>

<br>

Home Assistant first asks Tuya's LAN broadcast, then scans its own network(s) for port
6668. Still nothing? The controller is asleep or on another network/VLAN: wake it up in
the app, then choose **Manual** and type its IP address (your router shows it — give it a
fixed IP while you're there). Device ID and local key are kept from the login.

</details>

<details>
<summary><b>"Log in again" / it stopped working after re-pairing in the app</b></summary>

<br>

Re-pairing gives the controller a new local key. Home Assistant shows **Re-authenticate**
by itself: log in again with the Smart Life app (QR code). Entities and settings stay.
For a new controller or IP address use **⋮ → Reconfigure**.

</details>

<details>
<summary><b>Wi-Fi gone after using the Inkbird app (029)</b></summary>

<br>

Adding the controller to the Inkbird app links it to that app's account, and removing it
there unlinks it. Either way Home Assistant loses Wi-Fi (Bluetooth keeps working). Add it
in **Smart Life** again and use **⋮ → Reconfigure** (QR code). Everything the Inkbird app
can set on the controller is in Home Assistant too, so you don't need it.

</details>

<details>
<summary><b>Never choose "erase data" when removing it from Smart Life</b></summary>

<br>

On an ISC-029BW this wiped the controller's configuration (blank display, no fan control).
Just remove the device without erasing, or re-pair it directly.

</details>

<details>
<summary><b>Pit target or regulation can't be changed over Bluetooth only (029)</b></summary>

<br>

This model only sends its settings over Wi-Fi. Connect Wi-Fi once (Smart Life login);
after that it also works over Bluetooth.

</details>

<details>
<summary><b>The pit overshoots the target</b></summary>

<br>

Light only a little charcoal and keep the top vent small — no controller can take back heat
that is already in the fire. ISC-027BW: try **Anti-overshoot** (experimental).

</details>

<details>
<summary><b>Reporting a problem or testing a new model</b></summary>

<br>

Download the diagnostics (**Settings → Devices & services → Inkbird Smoker Controller →
⋮ → Download diagnostics** — secrets are removed) and attach it to a
[bug report or test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose).

</details>

</details>

<details>
<summary>🛠️ Protocol notes</summary>

<br>

<details>
<summary>ISC-029BW — Tuya DP + BLE <code>FFF0</code></summary>

<br>

Temperatures °F × 10, little endian, `6000` = no probe, CRC16/Modbus at the end.

| Frame | Where | Content |
|---|---|---|
| State | DP 103 · live bytes 21–22 | bit flags · `1 << N` controller beeps for probe N · `0x0400` pit probe out |
| Live (27 B) | DP 101 / `FFF2` notify | 5× probe · [10] fan % · [11] regulation · [13–14] pit target · [17/18] battery probe 3/4 · no reading from a wireless probe = in the charger (it sleeps there) · [21–22] state flags |
| Settings (121 B) | DP 102 / `FFF5` write | [0] regulation · [9–10] armed mask (probe N = bit 5+N) · [11–12] pit target · [15–22] probe 1–4 target (°F×10, 5900 = off) |

`FFF5` reads return zeros over Bluetooth, so the base frame comes from Wi-Fi.

</details>

<details>
<summary>ISC-028BW — Tuya DP (protocol 3.5, product id <code>8l5th5vqvszbuvlm</code>)</summary>

<br>

Captured over Wi-Fi and checked on one unit. Same encoding as the ISC-029BW, shorter frames.

| Frame | Where | Content |
|---|---|---|
| Live (11 B, no CRC) | DP 101 | pit + 4× probe · [10] fan % |
| Settings (92 B, CRC [90–91]) | DP 102, only on change | [0] regulation · [7–8] pit target · [9–10] pit high limit · [11–18] probe 1–4 target (5900 = off). Regulation, pit target and probe 1 target confirmed; the rest is derived from the ISC-029BW |

</details>

<details>
<summary>ISC-027BW — BLE <code>FFF1</code> / <code>FFF2</code> / <code>FFF3</code></summary>

<br>

| Char | Content |
|---|---|
| `FFF2` notify | [0–7] 4× probe · [8] fan % |
| `FFF1` | [0] fan on · [6] speed · CRC [18–19] |
| `FFF3` | [0–1] pit target · [4–9] alarm probe 1–3 (`FFFE` = off) · CRC [18–19] |

Wi-Fi (Tuya 3.3, product `kw0ar2i1ftgjkmnh`), by [Tberens82](https://github.com/Tberens82):

| DP | Content |
|---|---|
| 101 | the `FFF2` frame: 4× probe · fan % |
| 107 | settings (42 B, also written back): [0] regulation · [6–7] pit target · [34–39] BLE MAC · CRC [40–41] |
| 108 | bits 8–11: no probe in pit / probe 1–3 |

</details>

<details>
<summary>ISC-007BW — BLE <code>FFF1</code> / <code>FFF3</code> / <code>FFF6</code></summary>

<br>

| Char | Content |
|---|---|
| `FFF6` notify | [0–5] 3× probe · [6] fan % · [7–8] timer |
| `FFF1` | [0] fan · [1] auto · [5] unit · [6] speed · CRC [11–12] |
| `FFF3` | [3–4] pit target °C · [5–10] alarms °C · CRC [11–12] |

**Wi-Fi (Tuya DPs, untested)** — from tuya-local, product id `s6xz314im2e1glep`

| DP | Content |
|---|---|
| 101 / 102 / 103 | pit / probe 1 / probe 2 °C × 100 |
| 105 | fan output % |
| 106 | regulation 0 / 1 |
| 111 | fan speed setting 0–100 |
| 112 | pit target °C |
| 113 / 114 / 115 | alarm pit / probe 1 / probe 2 °C |

</details>

</details>

<details>
<summary>🏅 Quality</summary>

<br>

| | |
|---|---|
| ✅ Setup in the UI | Config flow, Bluetooth discovery, Smart Life QR login, area during setup |
| ✅ Keeps working | Re-authentication, reconfigure (new IP / key / controller), config migrations |
| ✅ Entities | Unique IDs, translated names and states, icons per state, unavailable when offline |
| ✅ Automations | Device triggers, blueprint, events |
| ✅ Support | Diagnostics with secrets removed, repair notices, issue templates, security policy |
| ✅ Languages | English, Dutch, German, French, Russian |
| ✅ Tested | Unit tests + tests against a real Home Assistant on every change, hassfest, HACS check, lint, Dependabot |
| ✅ Releases | Automatic from the changelog, semantic versions |
| 🔜 Not yet | Async Tuya library, strict typing, real-hardware confirmation for 027/007 — see [`quality_scale.yaml`](custom_components/inkbird_smoker/quality_scale.yaml) |

</details>

<details>
<summary>🗺️ Roadmap</summary>

<br>

**Done**

- [x] ISC-029BW: probe alarms on the controller — beeps and flashes, all four probes
- [x] ISC-029BW: the button on the controller stops all alerts (Bluetooth and Wi-Fi)
- [x] ISC-028BW: temperatures, fan output, pit target and regulation over Wi-Fi
- [x] ISC-027BW: Wi-Fi — by [Tberens82](https://github.com/Tberens82)
- [x] Pause regulation while the lid is open (no overshoot on a kamado)
- [x] In the default HACS store, after a safety review of everything that writes to the
  controller during a cook (3.24–3.25)

**Next**

- [ ] Set pit and probe targets with Siri / HomeKit (being tested)
- [ ] A reminder during the cook, e.g. spritz or glaze every so often
- [ ] ISC-029BW: everything over Bluetooth only, without Wi-Fi once
- [ ] ISC-028BW: probe alarms on the controller, *Regulation off when done*, Bluetooth
- [ ] ISC-027BW: probe alarms over Wi-Fi
- [ ] ISC-007BW: confirm Bluetooth and Wi-Fi on a real unit, then the fixed fan speed
- [ ] Fixed fan speed for the other models
- [ ] Anti-overshoot: tune on real cooks, then offer it for the other models

</details>

<details>
<summary>📝 Changelog</summary>

<br>

See [CHANGELOG.md](CHANGELOG.md).

</details>

💬 Questions? The [Home Assistant forum topic](https://community.home-assistant.io/t/inkbird-smoker-controller-local-integration-for-isc-029bw-isc-028-bw-isc-027bw-and-isc-007bw-hacs/1040013).

## 🙏 Credits

Help is welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Diagnostics from your model help
as much as code.

- ISC-028BW — [tsoome](https://github.com/tsoome)
- ISC-027BW Wi-Fi — [Tberens82](https://github.com/Tberens82)
- ISC-027BW Bluetooth — [777Timo/inkbird-ble-ha](https://github.com/777Timo/inkbird-ble-ha) (MIT)
- ISC-007BW Bluetooth — [Home Assistant community](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855)
- ISC-007BW Wi-Fi — [tuya-local](https://github.com/make-all/tuya-local) (MIT)
- Tuya LAN — [tinytuya](https://github.com/jasonacox/tinytuya)
