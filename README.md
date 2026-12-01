# Moon Phase Clock

A clock for the Adafruit Matrix Portal M4 and a 64x32 LED matrix. It shows the time, the date, the current phase of the
moon, and when the sun and moon rise and set today and tomorrow.

The board calculates the sun and moon data itself. It uses WiFi only to get the time, and needs no web APIs or accounts.

## Features

* Moon image and percent illuminated, with an animated waxing or waning indicator
* A moon flip-book at the top of each hour, and a howling werewolf once each full moon
* Sunrise, sunset, moonrise and moonset times for today and tomorrow
* Landscape and portrait layouts, chosen automatically from the board's orientation
* Automatic daylight saving time for the US, Canada, EU and UK
* Scheduled sleep hours, with buttons to sleep or wake the clock at any time
* Automatic restart if the clock stops responding, e.g. when a network request hangs
* Scripts to build, deploy and flash one or more boards

## How it works

### Display

| Element | Behavior |
| --- | --- |
| Moon | One of 100 images, chosen from the day's illumination and phase |
| Flip-book | At the top of each hour, the moon runs through a whole lunar month in about 2 seconds and stops back on today's phase. Skipped while the clock is asleep |
| Werewolf | On the day of each full moon, at the first top of the hour after both moonrise and sunset, a wolf howls `AWOO!` in front of the moon instead of the flip-book. Then it thanks Phil "PaintYourDragon" Burgess, who wrote the original clock. Takes about 8 seconds. If the clock is asleep at that hour, the wolf waits for the next hour it's awake that day |
| Percent | Illumination at local noon, as a whole percent (e.g. `65.0%`). 99% and above shows as `100%` |
| Phase indicator | In the top-left corner: a brightening `+` while waxing or a dimming `-` while waning. Hidden at new and full moon |
| Time | 12-hour, with a flashing colon |
| Date | Month and day, e.g. `11-29` |
| Events | Cycles through all eight rise and set times, about 3 seconds each, in 24-hour time |

Event colors and arrows show what each time means:

* Sun events are yellow and moon events are grey-blue
* `↑` is a rise today and `↓` is a set today
* `↟` is a rise tomorrow and `↡` is a set tomorrow
* `--:--` means the event doesn't happen that day. For example, the moon doesn't rise on some days

The clock checks its orientation about every 3 seconds and switches layouts when it's turned.

### Time and sun/moon data

* The ESP32 provides the time in UTC, and the clock syncs with it about every 3 seconds
* The clock adds your UTC offset and applies your daylight saving rule, so it changes by itself on transition days
* Sun and moon data for today and tomorrow is calculated at startup and again after midnight. At mid latitudes, rise and
  set times are typically accurate to within a minute

### Buttons and sleep

| Button | Behavior |
| --- | --- |
| `DOWN` | Sleeps until you press `UP`, even past the scheduled wake time |
| `UP` | Wakes the clock and cancels `DOWN`. During sleep hours, the clock stays awake until they end, then follows its schedule again the next night |
| `RESET` | Restarts the board. Double-click to enter the bootloader and load new UF2 firmware |

* While asleep, the clock shows a very dark image
* `UP` and `DOWN` take effect when released. If the clock is busy syncing, hold the button for a second or two, but not
  as long as 12 seconds, or the watchdog will restart the board
* Button choices are kept through restarts, including watchdog restarts and the `RESET` button. Unplugging the clock
  clears them, and it goes back to its schedule
* Sleep hours can cross midnight, e.g. `23:30` to `06:00`
* The buttons work even if scheduled sleep is turned off

### Startup and recovery

* If latitude or longitude is missing, the clock stops at startup and reports the error on the serial console
* It can take several tries to connect to WiFi and get the time. If there's still no time after 100 tries, the clock
  starts with the board's own clock, which may be wrong
* Once the clock is running, a 12-second watchdog restarts the board if it stops responding

## Setup

### 1. Firmware and libraries

The clock uses CircuitPython 10.0.3 and the matching 10.x library bundle. Both are included in this repo, so there's
nothing to download. The bundle stays zipped: `bin/build` extracts only the libraries the clock needs.

To use newer versions:

1. Download the [firmware](https://circuitpython.org/board/matrixportal_m4/) to `Firmware`
2. Download the `mpy` [library bundle](https://github.com/adafruit/Adafruit_CircuitPython_Bundle/releases) zip for the
   same major version to `Libraries`, and leave it zipped
3. Update `CP_VERSION` and `BUNDLE` (the zip's name without `.zip`) in `bin/config.sh`

### 2. Settings

Copy `src/secrets-example.py` to `src/secrets.py` and fill in the settings below.

| Setting | Required | Description |
| --- | --- | --- |
| `ssid` | Yes | WiFi network name |
| `password` | Yes | WiFi password |
| `latitude` | Yes | Decimal degrees, positive for north, e.g. `47.608` |
| `longitude` | Yes | Decimal degrees, positive for east, e.g. `-122.335` |
| `sleep_time` | No | When to sleep, in 24-hour time, e.g. `'23:30'`. Leave out either time to turn off scheduled sleep |
| `wake_time` | No | When to wake, in 24-hour time, e.g. `'06:00'` |
| `utc_offset` | No | _Standard_ (winter) UTC offset. Defaults to `'-08:00'` (Pacific time) |
| `dst` | No | Daylight saving rule: `'US'` (US and Canada, the default), `'EU'` (EU and UK) or `None` |
| `flipbook` | No | `False` turns off the moon flip-book and the werewolf at the top of each hour. Defaults to `True` |

The build also needs a `src/settings.toml` file. `code.py` doesn't read it, so if you don't have one, create an empty
file. Git ignores both `secrets.py` and `settings.toml`, but both are copied to the board.

### 3. Install

For a new board, or to reinstall everything, run `bin/update`. **This erases the board's drive.**

After that, deploy changes to code or settings with:

```sh
bin/build && bin/deploy
```

This is much faster than `bin/update`, because it copies only the files that changed.

## Tools

You can run these scripts from any folder. Their versions, file lists and paths are set in `bin/config.sh`.

| Script | What it does |
| --- | --- |
| `bin/boards` | Lists attached boards with their number, mode, drive and serial port |
| `bin/build` | Creates a clean `build` folder from `src` and the library bundle. If a matching `mpy-cross` is installed, it also compiles `color`, `dst` and `ephemeris` to save memory |
| `bin/deploy` | Copies changed files from `build` to the board |
| `bin/update` | Builds the clock, erases the board, flashes CircuitPython, then deploys |
| `bin/reflash` | Updates the ESP32 WiFi firmware, then flashes CircuitPython. Needs `esptool` (`pip3 install esptool`) |
| `bin/shell` | Opens the serial console for logs and the Python REPL. `-n` skips the prompt |

### Multiple boards

If only one board is attached, the scripts use it. If there are several, `deploy`, `update`, `reflash` and `shell` ask
which one to use. To skip the question:

* `-b <board>` chooses a board by its number in `bin/boards`, drive name (e.g. `"CIRCUITPY 1"`), serial port (e.g.
  `14301`) or at least the first 4 characters of its serial number. You can also set `BOARD=<board>` in the environment
* `-a` chooses every board (`deploy` and `update` only). `deploy -a` skips boards that aren't running CircuitPython

The scripts track boards by USB port, so a board is still recognized when it restarts in another mode. Board numbers
stay the same as long as the same boards stay in the same ports.

## Credits and license

Based on the Moon Phase Clock by Phil 'PaintYourDragon' Burgess for Adafruit Industries. Additional features,
documentation and other changes by Randy Anter (<tantalusrur@gmail.com>).

This is the original notice, kept as its license requires. Its description is of the original clock, not this version:

> Made for Adafruit Matrix Portal: displays current time, lunar phase and time of next moonrise/sunrise or
> moonset/sunset. Requires WiFi internet access. Uses IP geolocation if timezone and/or lat/lon not provided in
> `secrets.py`.
>
> Written by Phil 'PaintYourDragon' Burgess for Adafruit Industries. MIT license, all text above must be included in any
> redistribution.

## Legacy and history

This section covers how the project got here, along with implementation notes and troubleshooting tips. Notes about
older versions are marked as such.

For a possible next step, see the [plan for porting the clock to Arduino](docs/arduino-port-plan.md). For the board's
pins, see Adafruit's [pinout diagram](docs/matrixportal-m4-pinout.png).

### Timeline

| Date | Change |
| --- | --- |
| July 2022 | Moved from an older repo, with portrait and landscape layouts, events for today and tomorrow, sleep hours, simulated brightness control and simpler code. Used met.no for sun and moon data, and worldtimeapi.org for the time |
| August 2022 | Added the sleep and wake buttons and the `reflash` script. Began getting the time from the ESP32 |
| September 2023 | Added the watchdog. Sleep settings changed from hours to `HH:MM` times |
| November 2025 | Moved to CircuitPython 10. Replaced met.no (by then on version 3.0 of its [Sunrise API](https://docs.api.met.no/doc/formats/SunriseJSON)) with version 4.0 of the [USNO](https://aa.usno.navy.mil) data services. Added the waxing/waning indicator |
| November 2026 | Version 2.0.0.0. USNO went offline, so sun and moon data moved onto the board. Added automatic daylight saving time and support for multiple boards. Fixed the sleep schedule undoing button presses, kept them through restarts, and let sleep hours cross midnight. Removed the location lookup after geoplugin.net ended its free service, along with `src/clock.py`, an unused copy of version 1.6.3.5. The scripts now use the firmware and libraries in this repo |
| December 2026 | Version 2.1.0.0. Added the moon flip-book at the top of each hour. Version 2.2.0.0 added the full moon werewolf, a nod to the original author |

### Implementation notes

#### Sun and moon calculations (`ephemeris.py`)

Rise and set times, illumination and phase names come from the low-precision solar theory and truncated lunar theory in
Jean Meeus' _Astronomical Algorithms_, using the same horizon conventions as USNO. In checks every few days for
2025-2030, results were within a minute of PyEphem for Seattle, Sydney, Quito and Delhi. They also matched USNO's
published times for Seattle. Near the Arctic Circle, moon times can be off by a few minutes when the moon skims the
horizon.

CircuitPython floats on the SAMD51 have only about 6 significant digits. To stay accurate, the large "days since J2000"
part of each angle is calculated with integers and reduced to within 360 degrees before it's converted to a float.

#### Daylight saving time (`dst.py`)

This module uses the standard UTC offset and the `dst` rule to find the offset at any moment. The clock applies it at
every time sync, and each day's sun and moon times use that day's offset at local noon. The results matched the macOS
time zone database at every 15-minute step for 2020-2035 in the six zones tested.

#### `SolarEphemera` class

Holds the sun and moon data for one local day. The clock keeps two: one for today and one for tomorrow.

| Property | Description |
| --- | --- |
| `sunrise`, `sunset`, `moonrise`, `moonset` | Local time of the event in epoch seconds, or `None` if it doesn't happen that day |
| `percent` | Percent of the moon illuminated at local noon |
| `phase` | `New Moon`, `Waxing Crescent`, `Waxing Gibbous`, `Full Moon`, `Waning Gibbous` or `Waning Crescent` |

#### Other functions in `code.py`

| Function | Description |
| --- | --- |
| `update_time` | Syncs with the ESP32, sets the board's clock, and returns local time as a `time.struct_time`. If the sync fails, it returns the board's current time |
| `hh_mm` | Formats the 12-hour time with its flashing colon |
| `strftime` | Formats dates and times for the log, since CircuitPython's `time` module doesn't have `strftime` |
| `display_event` | Draws one rise or set time with its arrow |
| `parse_time` | _Removed in version 1.9.2.0._ Converted met.no times such as `2023-09-16T20:02-07:00` to a `time.struct_time`, ignoring the UTC offset and setting the seconds to `0` |

#### Button overrides

`UP` and `DOWN` presses are stored in the SAMD51's backup RAM (`alarm.sleep_memory`), which is kept through restarts but
not a loss of power. Its contents are random after power-up, so the saved value only counts if it follows a signature.

Earlier versions used flash memory (`microcontroller.nvm`) and cleared it at every startup, so a watchdog restart undid
`DOWN`. `microcontroller.cpu.reset_reason` can't identify watchdog restarts, because CircuitPython 10.0.3 always reports
`UNKNOWN` on this chip.

#### Fonts and labels

The symbol font doesn't include every glyph. If one is missing, check the font with FontForge or a similar tool.

In earlier testing, a label's bounding box was only calculated when the label was added to a `displayio.Group`. To
measure changing text, the clock creates a new label and then reads its `bounding_box`. For example:

```py
clock_face[CLOCK_EVENT] = Label(SMALL_FONT, color=event_color, text=event_time_str)
clock_face[CLOCK_EVENT].x = max(glyph_x + 6, center_x - clock_face[CLOCK_EVENT].bounding_box[2] // 2)
```

#### Brightness

The LED panel makes even dark colors look bright, so the sleeping image is dark enough to look black on a computer
screen. The panel's brightness can't be finely adjusted in CircuitPython, so the clock uses darker text colors instead.
The Arduino plan covers [other ways to dim the display](docs/arduino-port-plan.md#advisory-display-dimming).

#### Watchdog

[Intermittent network errors](https://github.com/adafruit/circuitpython/issues/6205), reportedly caused by interaction
between the ESP32 and the LED matrix, can make requests hang. The watchdog restarts the board when that happens, and it
can take several restarts for WiFi to become stable. The longest timeout that works appears to be about 12 seconds.

#### Memory

The clock runs close to
[CircuitPython's memory limit](https://learn.adafruit.com/welcome-to-circuitpython?view=all#what-is-a-memoryerror-3020684-8),
so adding code can cause a `MemoryError` or inconsistent behavior. In November 2026, version 1.9.2.0 had about 15K of
RAM free while running. Using `format` instead of joining strings seems to save some memory. Compiling modules with
`mpy-cross` also helps, and `bin/build` does this automatically if a matching version is installed.

_Older measurements:_ keeping `code.py` under about 19K used to be the rule for avoiding memory errors. It's now about
22K and runs on CircuitPython 10. An earlier version had this much RAM free:

| Stage | RAM free (bytes) |
| --- | ---: |
| Boot | 142,496 |
| After imports | 74,064 |
| After all code loaded | 29,504 |

#### Image conversion (older note)

Earlier notes said BMP images had to use 8-bit indexed color. That's out of date: the moon images are now 24-bit, and
the splash and sleeping images are 32-bit. This is the old command for resizing an image and converting it to 8-bit. It
uses [ImageMagick](https://imagemagick.org/index.php);
[ImageScience](https://github.com/seattlerb/image_science) was another option. Set the size to match your image:

```sh
convert splash-landscape.bmp -depth 8 -resize 64x32 temp.bmp; mv temp.bmp splash-landscape.bmp
```

### Troubleshooting

#### Slow copying on macOS

Recent macOS versions write to the `CIRCUITPY` drive slowly, so `bin/update` can take several minutes. macOS also adds a
4K `._` file for every file it writes. This can't be prevented, so `deploy` and `update` delete these files afterward,
which frees about 600K of the 2MB drive after a full install.

#### Opening the serial console manually

`bin/shell` normally does this for you. To do it yourself, use your board's port from `bin/boards`, replacing `cu` with
`tty`:

```sh
screen /dev/tty.usbmodem1461 115200 ; reset
```

`reset` fixes any display problems `screen` leaves in the terminal.

#### Erasing the drive manually

`bin/update` normally does this for you. To do it yourself, run this in the REPL. **It erases everything on the board's
drive** and creates a default set of files:

```py
import storage
storage.erase_filesystem()
```
