# CLAUDE.md

Notes for Claude on working in this repo. [README.md](README.md) covers features, behavior, settings, setup and history,
so this file only covers what's easy to get wrong. Keep both up to date when behavior changes.

## Project

A moon clock for the Adafruit Matrix Portal M4 (SAMD51J19, with an ESP32 for WiFi) and a 64x32 LED matrix. It runs
CircuitPython 10.0.3. WiFi is used only to get the time: sun and moon data and daylight saving time are calculated on
the board. Don't add a web service without asking. met.no, worldtimeapi.org, USNO and geoplugin.net were all used and
later dropped, several because they were unreliable or shut down.

| Path | Purpose |
| --- | --- |
| `src/code.py` | Main program: display, buttons, sleep schedule, time sync, watchdog |
| `src/ephemeris.py` | Sun and moon calculations |
| `src/dst.py` | Daylight saving rules |
| `bin/config.sh` | Versions, paths, and the lists of files and libraries to install. Add new source files to `FILES` |
| `docs/arduino-port-plan.md` | Proposed Arduino port (not started), including display dimming options |

`src/lib` isn't used by the build. Libraries come from the zip in `Libraries`. `src/lcd_display_code.py` is reference
code and isn't installed.

## Safety

* **This repo is public.** `src/secrets.py` and `src/settings.toml` hold WiFi details and are ignored by git. Never
  commit them, print their values, or copy them into docs. Serial logs show the WiFi network name and location, so
  don't publish those either
* `bin/update` and `bin/reflash` change firmware, and **`bin/update` erases the board's drive**. For code changes, use
  `bin/build && bin/deploy`
* Ask before deploying, flashing, pushing or publishing a release. Deploying restarts the clock
* Run `bin/boards` before deploying. If several boards are attached, use `-b <board>` to choose one, and don't use `-a`
  unless asked

## Build and test

There's no automated test suite, and `code.py` can't run on a computer because it needs the board's hardware.

* **Logic:** test on the computer first. `ephemeris.py` and `dst.py` run in regular Python. For `code.py`, use `ast` to
  pull out the functions you need and run them with stand-ins for the hardware (time, display, `sleep_memory`). Also
  test restarts, power loss and times around midnight
* **Ephemeris:** compare with PyEphem (`pressure = 0`, sun and moon horizon `-0:34`) across several years and cities in
  both hemispheres. Rise and set times should be within a minute at mid latitudes. Moon times can differ by several
  minutes near the Arctic Circle
* **DST:** compare with Python's `zoneinfo`, especially around each change
* **Deploy preview:** run `rsync -rtvn --modify-window=2 build/ <drive>/`. Only changed files should be listed. Writing
  to the board is slow on recent macOS, so a deploy can seem stuck when it isn't
* **On the board:** after deploying, compare the copied files with `cmp`, then read the serial port at 115200 baud for
  about a minute. Check for the right `VERSION`, steady updates and no errors. First make sure nothing else is using
  the port
* **Buttons:** only a person can test these on the board. Say what was simulated and what was tested on the board

When the clock's behavior changes, update `VERSION` in `src/code.py`. Release tags match it, e.g. `v2.0.0.0`.

## CircuitPython limits

* **Floats have about 6 significant digits.** Never put epoch seconds or large day counts in a float. `ephemeris.py`
  reduces large angles with integer math first, and adds small terms before large ones. Keep it that way. Results that
  look right in desktop Python, which uses 64-bit floats, can still be wrong on the board
* **Memory is tight.** Version 2.0.0.0 has about 15K of RAM free while running. Keep imports and allocations small, and
  check the free RAM in the serial log after each change
* **Standard library features may be missing.** For example, `time` has no `strftime` or `strptime`
* **Restart reasons aren't available.** On this chip, CircuitPython 10.0.3 always reports
  `microcontroller.cpu.reset_reason` as `UNKNOWN`, so it can't identify watchdog restarts
* **The watchdog limit is about 12 seconds.** It starts after the first time sync and ephemeris calculations. Feeding it
  too often can crash the board. Slow work in the main loop, or holding a button too long, can trigger a restart

## Design decisions to keep

* **Button choices** are stored in backup RAM (`alarm.sleep_memory`) after a signature. They survive restarts but not
  power loss. Don't move them to `nvm` or clear them at startup. Check them **before** following the sleep schedule: a
  2023 rewrite skipped that check, so the schedule undid button presses
* **`utc_offset` is the standard (winter) offset.** `dst.py` adds the daylight saving hour, so don't use an offset that
  already includes it. Each day's ephemera use the offset at noon that day
* **Event times** use the date of the day they belong to, so tomorrow's events don't get today's date
* **Latitude and longitude are required**, and checked before WiFi connects. Don't restore the IP lookup
* **License:** keep the original notice under "Credits and license" in the README

## Build script notes

* The scripts must work with macOS's Bash 3.2, so don't use associative arrays, `mapfile` or other Bash 4 features.
  Paths can contain spaces, so always quote them
* Boards are identified by USB location, which stays the same when a board changes mode. Drive names and serial ports
  can change. `bin/boards --tsv` uses `-` for empty fields because Bash's `read` merges consecutive tabs
* `cp -p` and `unzip` keep file dates, so deploy copies only what changed. `--modify-window=2` allows for FAT's
  2-second timestamps
* `deploy` deletes macOS's `._` files after copying. `cp -X`, `xattr -c` and the `noappledouble` mount option didn't
  prevent them
* The board often disconnects while a UF2 file is being copied, which can make `cp` report an error. `flash_uf2` checks
  whether the board left its bootloader instead

## Future: updates over WiFi (OTA)

This was researched in November 2026 from CircuitPython 10.0.3's source, the ArduinoOTA docs and code, and one board's
free space. **Nothing has been built or tested.**

* **M4 + CircuitPython:** clock code could be updated with a custom updater, but CircuitPython itself can't. It uses
  465 of the chip's 512 KB, and `dualbank` isn't available. There's no built-in web workflow
  * The drive had 889 KB free, and the clock's Python files take up about 52 KB, so there's room for a backup version
  * Check for updates before loading the clock, when about 116K of RAM is free, and limit how often it checks. Download
    to a separate place, verify each file, then switch. Go back if the new version keeps failing to start
  * Use a small startup program that's never updated over WiFi, and never replace the settings files
  * The computer and the clock can't both safely write to the drive. `boot.py` would need to give the clock write
    access, with a button held at startup for USB deploys. Keep the bootloader as the recovery option
  * First, test a secure download. Check memory use, and that the ESP32 firmware rejects invalid certificates.
    Checksums catch damaged files, but not malicious ones unless the list of checksums is signed
  * Compiled libraries must match CircuitPython's major version, so major upgrades would still need USB
* **M4 + Arduino:** the ArduinoOTA library has SAMD51 code and supports WiFiNINA, but this board is untested. Programs
  are limited to about 248 KB, which is tight with about 200 KB of moon images. The library copies the new version over
  the old one without keeping a backup, so a power loss during the copy could mean reinstalling over USB
* **Matrix Portal S3:** the best choice if OTA matters. With CircuitPython, it has the web workflow, and the 8 MB layout
  has two 2 MB firmware slots for `dualbank`. By default, the second slot is used for extra storage. Turning that off
  **erases the drive**. `dualbank` checks that firmware is valid, but doesn't catch bugs. With Arduino, choose a
  partition layout with two app slots
* **ESP32 firmware on the M4:** it's separate from all of this, and the current scripts update it over USB

**Recommendation:** keep using USB for clocks within reach, and choose the S3 for clocks that are hard to reach. Don't
port the M4 to Arduino just for OTA.
