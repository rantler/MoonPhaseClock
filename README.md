# Moon Phase Clock

Made for Adafruit Matrix Portal: displays current time, lunar phase and time of next moonrise/sunrise or moonset/sunset.
Requires WiFi internet access for the time of day. Uses IP geolocation if lat/lon are not provided in `secrets.py`.
Adjusts for daylight saving time automatically.
Sun and moon ephemera are computed on the board itself, so no astronomy web service is needed.

Written by Phil 'PaintYourDragon' Burgess for Adafruit Industries. MIT license, all text above must be included in any
redistribution.

## Supported buttons

* `UP` button forces the clock to wake
* `DOWN` button forces the clock to sleep
* `RESET` button resets the board - double-click to prepare for loading new UF2 firmware

-----
Additional features, documentation, and other changes by Randy Anter (<tantalusrur@gmail.com>).

* Support for portrait/landscape for event time format
* Add support for moon/sun rise/set for today/tomorrow
* Add support or sleep mode during certain hours of the night
* Add global-ish brightness control (fake, but somewhat helpful)
* Code simplification, formatting and readability improvements
* Updated to use version 3.0 of the Sunrise JSON [API](https://docs.api.met.no/doc/formats/SunriseJSON)
* Provide `bin/` scripts to build, deploy, and flash firmware to the board
* Updated to use version 4.0 of the https://aa.usno.navy.mil data services
* Replaced the USNO service (offline as of November 2026) with on-device sun and moon calculations (`ephemeris.py`)
* Automatic daylight saving time adjustment (`dst.py`)

## Initial setup

### Installing the CircuitPython firmware

Download the CircuitPython firmware here <https://circuitpython.org/board/matrixportal_m4/>. This build of the clock
uses version `10.0.3` which can be found in the file named `adafruit-circuitpython-matrixportal_m4-en_US-10.0.3.uf2`.
Put it in the `Firmware` folder next to this project (i.e. `../Firmware`), along with the filesystem eraser, ESP32
passthrough and NINA firmware files named in `bin/config.sh`.

### Installing the libraries

In addition to the firmware, you'll also need to download the appropriate version of the shared libraries. This build of
the clock uses the `10.x` bundle of the libraries which can be found at
[circuitpython.org](https://circuitpython.org/board/matrixportal_m4/) or on
[GitHub](https://github.com/adafruit/Adafruit_CircuitPython_Bundle/releases). There may be a newer version but check to
make sure that it is compatible with version `10.x` of the firmware to ensure compatibility.

Unzip the bundle into the `Libraries` folder next to this project (i.e. `../Libraries`). The `bin/build` script copies
the libraries the clock needs from there. _If you use a different bundle, update `BUNDLE` in `bin/config.sh`._

### Setup secrets for WiFi connectivity

First, copy or rename the `secrets-example.py` file to `secrets.py`, then update the following required properties in
the in order for the clock to function correctly:

* `ssid` - A floating point value representing your location, i.e., 'MyWiFiNetwork'
* `password` - A floating point value representing your location, i.e. 'WiFiPassword'

The following _optional_ properties can sometimes be helpful to set manually are shown below. If any of these properties
are not present in the `secrets.py` file, they will be looked up dynamically as needed.

* `sleep_time` - An string value representing the hour and minute at which the clock should sleep, e.g. '23:59'
* `wake_time` - An string value representing the hour and minute at which the clock should awake, e.g. '06:00'
  * _Both `sleep_time` and `wake_time` must be present in order to take effect_
* `latitude` - A floating point value representing your location, i.e. 47.57
* `longitude` - A floating point value representing your location, i.e. -122.38
* `utc_offset` - A string value representing the _standard_ (winter) difference from GMT / UTC in your timezone, i.e.
  '-08:00' for Pacific time. Defaults to '-08:00'
* `dst` - The daylight saving time rule to apply: 'US' (US and Canada, the default), 'EU' (EU and UK), or `None` to
  disable. The clock switches between standard and daylight time automatically

### Using the build tools

The scripts in `bin` can be run from any folder. Versions, file lists and paths live in one place, `bin/config.sh`.

| Script | What it does |
| --- | --- |
| `bin/boards` | Lists the attached boards with a number, mode (`circuitpython`, `bootloader`, `serial` for ESP32 passthrough), drive and serial port |
| `bin/build` | Assembles a clean `build` folder from `src` and the library bundle. If an `mpy-cross` matching the CircuitPython major version is installed, also compiles `color`, `dst` and `ephemeris` to `.mpy` to save RAM |
| `bin/deploy` | Copies `build` to the board with `rsync`, writing only files that changed |
| `bin/update` | Full reinstall: erases the board, flashes CircuitPython, then runs `build` and `deploy` |
| `bin/reflash` | Updates the ESP32 WiFi firmware (needs `pip3 install esptool`), then flashes CircuitPython |
| `bin/shell` | Opens the board's serial console in `screen` to watch logs and use the Python REPL (`-n` skips the prompt) |

#### Multiple boards

`deploy`, `update`, `reflash` and `shell` work on one board when only one is attached. When several are attached, they
show the `bin/boards` list and ask which one (`deploy` and `update` also accept `a` for all). To skip the question:

* `-b <board>` picks a board by its number in `bin/boards`, its drive name (e.g. `"CIRCUITPY 1"`), its serial port
  (e.g. `14301`) or the start of its serial number. Setting `BOARD=<board>` in the environment does the same
* `-a` picks every attached board (`deploy` and `update` only). `deploy -a` skips boards not running CircuitPython

Boards are tracked by the USB port they're plugged into, so while flashing, the scripts wait for the board you chose to
enter its bootloader, even if other boards are attached. Numbers in `bin/boards` follow USB port order, so they stay the
same as long as the boards stay in the same ports.

For code-only changes, use `bin/build && bin/deploy`. `update` rewrites every file, which is slow on recent macOS
versions. Both `deploy` and `update` delete the 4K `._` files macOS creates next to every file it writes to
`CIRCUITPY`; they can't be prevented, but removing them frees about 600K on the 2MB drive.

`src/settings.toml` (like `src/secrets.py`) holds WiFi credentials, so it is ignored by git but copied to the board.

## Developer notes

### `SolarEphemera` class

This class holds the sun and moon ephemera for a given day (`00:00:00` to `23:59:59`). The clock uses two instances --
one for the current day, and one for the following day. The values are computed on-device by `ephemeris.py`.

| Property | Description |
| ---- | ---- |
| `moonrise` | Epoch time of moon rise within this 24-hour period, or `None`
| `moonset` | Epoch time of moon set within this 24-hour period, or `None`
| `sunrise` | Epoch time of sun rise within this 24-hour period, or `None`
| `sunset` | Epoch time of sun set within this 24-hour period, or `None`
| `percent` | Percent of the moon illuminated at local noon
| `phase` | `New Moon`, `Waxing Crescent`, `Waxing Gibbous`, `Full Moon`, `Waning Gibbous` or `Waning Crescent`

### `ephemeris.py` module

Computes sun/moon rise and set times, illumination and phase name using the low-precision solar theory and truncated
lunar theory from Jean Meeus' _Astronomical Algorithms_, with the same horizon conventions as the USNO. Results agree
with PyEphem to within a minute at mid latitudes (checked every few days for 2025-2030 in Seattle, Sydney, Quito and
Delhi), and reproduce USNO's published times for Seattle. Near the Arctic circle, moon times can be off by a few minutes
when the moon skims the horizon.

CircuitPython floats on the SAMD51 only carry about 6 significant digits, so the large "days since J2000" part of each
angle is computed with integer arithmetic and reduced modulo 360 degrees before it is ever converted to a float.

If memory gets tight, `ephemeris.py` can be precompiled with `mpy-cross` (matching the CircuitPython major version) and
copied to the board as `ephemeris.mpy` instead.

### `dst.py` module

Works out the UTC offset in effect at any moment from the standard offset and the `dst` rule in `secrets.py`. The clock
applies it every time it syncs with the ESP32, so the displayed time changes at 2:00 AM on transition days, and each
day's ephemera use that day's offset. Checked against the macOS time zone database every 15 minutes for 2020-2035.

-----

### `parse_time` method

Given a string of the format `2023-09-16T20:02-07:00` it will convert to and return a `time.struct_time` since
`strptime()` isn't available here. Callers can invoke `time.mktime()` on the result if epoch seconds is needed instead.
Time string is assumed local time. The _seconds_ value is always `0` since it is not provided in the MET API Sunrise
JSON response.

### `update_time` method

Returns current local time as a `time.struct_time`. It determines the current timestamp by using the ESP32 WiFi
interface.

### `hh_mm` method

Simple time formatter that take a `time_struct` and formats a 12 or 24 hour formatted string which is used to display
the current time on the clock.

### `strftime` method

Poor man's string formatting function since `stftime` isn't available in the Python `time` library used in
CircuitPython.

### `display_event` method

Used to format and display the different diurnal events such as moonrise, or sunset. The single-arrow glyphs represent
today's events, while the double-arrow glyphs represent tomorrow's events.

### Fonts

Not all glyphs are necessarily defined in the symbol font, so check with Font Forge or some other font utility if you
can't find the glyph you're looking for.

The bounding box calculated by the `adafruit_display_text` module when a label is added to a `displayio.Group`, i.e. via
the `append` method, is only calculated at that moment. If you want to know the bounding box of dynamically changing
text, you'll need to reassign the label such that it contains the new text for which you'd like to know the bounding
box. For example, what is done with the date positioning as shown below (i.e. `bounding_box[2]`):

```py
clock_face[CLOCK_EVENT] = Label(SMALL_FONT, color = EVENT_COLOR, text = event_time, y = EVENT_Y)
clock_face[CLOCK_EVENT].x = max(CLOCK_GLYPH_X + 6, CENTER_X - clock_face[CLOCK_EVENT].bounding_box[2] // 2)
```

### Image conversion

Note, the BMP images must be 8-bit indexed color or they will not render. You can use
[ImageMagick](https://imagemagick.org/index.php), or [ImageScience](https://github.com/seattlerb/image_science) to
convert an existing BMP file to 8-bit indexed while also resizing it using a command like this one:

```sh
convert splash-portrait.bmp -depth 8 -resize 64x32 temp.bmp; mv temp.bmp splash-portrait.bmp
```

### Sleeping

In order to reduce the brightness of the display at night, the sleeping image is extremely dark and may appear totally
black on your computer display depending on your settings. The gamma level of the LED panel is extremely high, so even
very dark colors can appear bright. You can change the hours during which the display sleeps with in the `settings.py`,
or disable sleep mode entirely by omitting either the `sleep_time` or `wake_time` values.

> Note: Fine adjustment of the global brightness of the LED panel is not possible without the use of some kind of PWM
> library, which at the time of this writing does not exist for the Matrix Portal M4 board.

### Memory limitations

Memory size of this project is approaching the limits of
[CircuitPython](https://learn.adafruit.com/welcome-to-circuitpython?view=all#what-is-a-memoryerror-3020684-8) so be
aware that additional code changes can sometimes behave inconsistently and/or result in a `MemoryError`. In my
experience, the overall size of the `code.py` file can be no larger than around 19K or you'll start encountering
spurious memory allocation errors. It seems that using the `format` function rather than string concatenation helps
reduce runtime memory use somewhat. Your mileage may vary...

| Event | RAM free |
| --- | ---: |
| boot | 142,496 |
| after imports | 74,064 |
| after all code loaded | 29,504 |

### Watchdog

Due to intermittent [errors](https://github.com/adafruit/circuitpython/issues/6205) that are purportedly caused by
interaction between the ESP32 and the LED matrix, this code now employs a watchdog timer that automatically resets the
board if any network requests timeout. It can sometimes take several restarts before the WiFi network is stable.

_Note: The **maximum** timeout value for the watchdog appears to be around 12 seconds._

## Helpful hints

To use the `screen` utility on Mac OS you can do this:

```sh
screen /dev/tty.usbmodem1461 115200 ; reset
```

> Note: The `reset` command that will be automatically run upon exiting is to fix any terminal output weirdness that can
> be caused when `screen` exits.

To erase the file system on the M4, you can manually run this code in the REPL:

```py
import storage
storage.erase_filesystem()
```

This will completely erase whatever was in the file system prior, and set it up with a default `boot.py` file.
