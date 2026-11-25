# Plan: Porting the Moon Clock from CircuitPython to Arduino (C++)

_Status: proposal, not started. Written November 2026._

## Why consider it

CircuitPython has been a recurring source of trouble for this project:

* **Memory ceiling** — `code.py` must stay under about 19K of source or the board throws random `MemoryError`s, and
  only about 29K of RAM is free once the code is loaded.
* **The `CIRCUITPY` drive** — on recent macOS, writes to the board's FAT drive are slow, and every file gets a 4K `._`
  sidecar file. A full `bin/update` now takes several minutes.
* **Version churn** — each CircuitPython upgrade means re-matching the library bundle and fixing API changes (e.g. the
  CP 10 `root_group` change).
* **Watchdog and WiFi workarounds** — an ESP32/LED-matrix interaction makes network requests hang, which is why the code
  carries a 12-second watchdog.

A compiled Arduino program has no interpreter, no drive and no bundle, so the first three problems go away entirely.

## Why now is a good time

The project recently became much simpler to port:

* Sun and moon ephemera are computed on the board (`src/ephemeris.py`), so the **only network need is the time of
  day**. There is no HTTP or JSON parsing left.
* Daylight saving time is computed locally (`src/dst.py`).
* What remains is roughly 750 lines of Python: `code.py` (~550), `ephemeris.py` (~215) and `dst.py` (~60).

## What exists today

| Area | CircuitPython implementation |
| --- | --- |
| Display | 64x32 HUB75 panel via `adafruit_matrixportal.Matrix`, 6-bit color depth, `displayio` groups and labels |
| Fonts | BDF files: `helvB12` (time), `helvR10` (date, percent, event times), `6x10` (arrow glyphs); `IBMPlexMono-Medium-24_jep` is unused |
| Images | 100 moon-phase BMPs (32x32, 24-bit), two splash screens (64x32 and 32x64) and a sleeping image (32x32) |
| Orientation | LIS3DH accelerometer sets the display rotation (landscape or portrait layout) every loop |
| Time | `esp.get_time()` from the ESP32 (NTP), adjusted by the `dst` module, stored in the RTC |
| Location | `secrets.py` latitude/longitude, falling back to IP geolocation (geoplugin.net) |
| Ephemera | `ephemeris.py`: sun/moon rise and set, illumination, phase name, for today and tomorrow |
| UI behavior | Cycles through 8 event displays; flashing colon; animated waxing/waning glyph; fake brightness via color scaling |
| Sleep/wake | Scheduled `sleep_time`/`wake_time` from secrets; UP/DOWN buttons force wake/sleep, persisted in NVM |
| Robustness | Watchdog (`WatchDogMode.RESET`, 12 s); exception log to `exceptions.log` then reload |
| Config | `secrets.py` / `settings.toml` on the board: WiFi credentials, location, UTC offset, DST rule, sleep times |

## Arduino replacements

| Area | Arduino approach | Effort |
| --- | --- | --- |
| Display | **Adafruit Protomatter** (the HUB75 driver CircuitPython itself uses) and **Adafruit_GFX** for text, bitmaps and rotation | Low |
| Fonts | Convert BDF to GFX font headers once (e.g. a small BDF-to-GFX script; Adafruit's `fontconvert` only takes TTF). Only the glyphs actually used need to be included | Medium |
| Images | Convert the BMPs to RGB565 arrays in flash with a build-time script: 100 × 2 KB = ~200 KB for the moon, which fits in the 512 KB of flash. _Alternative:_ draw the phase from the illumination percentage and skip the images | Medium |
| Orientation | **Adafruit_LIS3DH**; same `atan2` logic; `matrix.setRotation()` | Low |
| Time | Adafruit's **WiFiNINA** fork, using `WiFi.getTime()` (NTP via the ESP32); keep time with `millis()` between syncs | Low |
| Location | Hard-code in a `config.h`, or keep the geoplugin fallback with `WiFiClient` and a simple string search | Low |
| Ephemera, DST | Line-for-line port to C++. The integer "whole days" trick can stay, or use `int64_t` with `float` math; validate with the same PyEphem comparison | Low |
| UI behavior | Straight port of `update_display` and `display_event`. Positions come from GFX `getTextBounds()` | Medium (tuning by eye) |
| Sleep/wake | Same logic; persist the forced-sleep flag in RAM or with **FlashStorage_SAMD** | Low |
| Robustness | **Adafruit_SleepyDog** for the watchdog; log to Serial instead of a file | Low |
| Config | `secrets.h` (git-ignored) with a `secrets-example.h`, compiled in. Changing WiFi or location then needs a re-upload; acceptable for a personal clock | Low |

## Phases

### Phase 1 — Spike the risky parts (about a day)

On a separate branch, in a new `arduino/` folder alongside `src/`:

1. Set up `arduino-cli` with the Adafruit SAMD core and the libraries above.
2. Show a static moon image, the time in `helvB12` and one event line on the panel.
3. Connect to WiFi and sync the time with NTP; print it to Serial.
4. Leave it running overnight and watch for WiFi hangs or display glitches.

**Go/no-go:** if the display looks right and WiFi is at least as stable as on CircuitPython, continue. If WiFi is still
flaky, consider the hardware change below before porting the rest.

### Phase 2 — Port the logic

1. Port `ephemeris.py` and `dst.py` to C++. Compile them on the Mac too, and compare against PyEphem and the Python
   versions with the existing validation approach (2025-2030, several cities).
2. Port the display: layouts for both orientations, event cycling, flashing colon, phase glyph animation, percent text
   with its outline effect.
3. Port sleep/wake, buttons, accelerometer rotation and the watchdog.

### Phase 3 — Tooling and cutover

1. Point `bin/build` at `arduino-cli compile` and `bin/deploy` at `arduino-cli upload`. Uploads use the serial
   bootloader (bossac) rather than the drive, so slow macOS FAT writes stop mattering.
2. Keep the multi-board selection from `bin/boards`, matching boards by serial port instead of by drive.
3. Run both versions side by side for a few days, then retire `src/` (or keep it on a branch).

## Benefits and costs

**Gains**

* No memory ceiling; the program uses a fraction of the 192 KB of RAM.
* Fast startup and predictable timing.
* No `CIRCUITPY` drive and no library bundle to keep in step with the firmware.
* Uploads take seconds instead of minutes.

**Costs**

* Compile-and-upload (about 20–30 s) for every change; no REPL.
* C++ is more verbose, and fonts and images need a conversion step.
* Settings in `secrets.h` mean re-uploading to change WiFi or location.
* **ESP32 flakiness may not go away**: WiFiNINA talks to the same NINA firmware on the same co-processor.

## Advisory: display dimming

_Not part of the plan. Recorded for reference; the preferred approach is tinted acrylic (below)._

Neither CircuitPython nor Arduino offers true brightness control out of the box. Both use Adafruit's Protomatter
library, which makes 6-bit color by turning the panel's output-enable (OE) pin fully on for binary-weighted time slots,
one per color bit, so the OE time is already used up producing color. `setDuty()` only adjusts the HUB clock signal,
and CircuitPython's `brightness` property is just on/off ("0.0 turns the display off entirely and any other value up to
1.0 turns the display on fully"). That's why the current code dims by scaling colors, which discards color bits and makes
dim colors blotchy or shifted.

Options, if dimming is ever wanted after the port:

| Option | How | Tradeoffs |
| --- | --- | --- |
| **Tinted acrylic** (preferred) | Smoked/tinted panel in front of the LEDs | Uniform dimming at every level with no loss of color depth, and better contrast because unlit pixels look blacker. No code. Fixed amount, not adjustable |
| Shorter OE time per bit | Patch `_PM_row_handler` in Protomatter to switch OE off after a fraction of each slot (e.g. with the SAMD51 timer's second compare channel) | True, flicker-free dimming that keeps all 6 bits. Deep dimming is coarse because the shortest slot is near the library's minimum timing. Means keeping a patched copy of the library (roughly 20–40 lines). Practical in Arduino; in CircuitPython it would mean building custom firmware |
| Frame blanking | Leave OE off for 1 of every N refreshes | Trivial patch, but refresh is at most about 250 Hz, so anything beyond about 50% dimming flickers |
| Gamma-correct color scaling | Scale colors in perceptual space before they reach the display | Improves on the current approach (colors stay balanced), but still limited by the 6 bits per color |
| Ambient light sensor | Photoresistor on a spare analog pin | Lets the clock adjust automatically; only useful together with one of the adjustable options |

If an adjustable option is ever wanted, test the OE patch during the Phase 1 spike, since it's the one capability
CircuitPython can't provide.

## Alternative: change the hardware instead

Adafruit's **Matrix Portal S3** (ESP32-S3) has WiFi built into the main chip and far more RAM, which removes the
ESP32 co-processor problem a rewrite can't fix. It runs both CircuitPython and Arduino, so it could be combined with
this port, or used to stay on CircuitPython with fewer memory and WiFi problems. Worth pricing before committing to
Phase 2.

## Open questions

1. Keep runtime-editable settings (WiFi, location) on the board, or is compiling them in acceptable?
2. Keep the 100 moon images, or draw the phase procedurally (smaller, smoother, any illumination value)?
3. Stay on the Matrix Portal M4, or move to the Matrix Portal S3?
4. Is the IP-geolocation fallback still wanted, given that latitude and longitude are always set in practice?
