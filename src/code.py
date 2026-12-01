import gc

VERSION = '2.2.0.0'
print("\nMoon Clock: Version {0} ({1:,} RAM free)".format(VERSION, gc.mem_free()))

import math
import time

import board
import busio
import displayio
import terminalio
from microcontroller import watchdog
from watchdog import WatchDogMode

from alarm import sleep_memory
from rtc import RTC
from supervisor import reload

import color
import dst
from ephemeris import Ephemeris

from adafruit_bitmap_font import bitmap_font
from adafruit_display_text.label import Label
from adafruit_esp32spi import adafruit_esp32spi
from adafruit_lis3dh import LIS3DH_I2C
from adafruit_matrixportal.matrix import Matrix
from adafruit_matrixportal.network import Network
from digitalio import DigitalInOut, Pull

from secrets import secrets

print('Imports loaded - ({0:,} RAM free)'.format(gc.mem_free()))

########################################################################################################################

# NOTE: Do _not_ call watchdog.feed() too quickly or the board will crash 🤦‍♂️
WATCHDOG_TIMEOUT = 12   # This is close to the maximum allowed value
REFRESH_DELAY = 3
BIT_DEPTH = 6
TODAY = 0
TOMORROW = 1
NUM_EVENTS = 8
NUM_MOON_IMAGES = 100   # moon00.bmp (new) to moon50.bmp (full) to moon99.bmp (nearly new again)
FLIPBOOK_STEP = 4       # Images to skip per flip-book frame, so a whole lunar month takes 100 / 4 = 25 frames
FLIPBOOK_DELAY = 0.04   # Seconds between flip-book frames, on top of the time it takes to load each image
WEREWOLF_COLOR = color.adjust_brightness(0xE0D8A0, COLOR_BRIGHTNESS) # (pale moon)
WEREWOLF_CREDIT = 'Thanks, PaintYourDragon!' # Phil Burgess, who wrote the original Moon Phase Clock

# Werewolf silhouettes, 16 pixels wide, one number per row from the top. Ears, muzzle pointing right, chest, front
# leg and haunch. Stored as numbers rather than strings to save RAM
WOLF_SITTING = (
    0b0000000000000000,
    0b0000000000000000,
    0b0000000101000000,
    0b0000000111100000,
    0b0000000111111100,
    0b0000000111111000,
    0b0000001111100000,
    0b0000011111100000,
    0b0000011111110000,
    0b0000111111110000,
    0b0000111111111000,
    0b0001111111111000,
    0b0001111110111000,
    0b0011111110111000,
    0b0111111110111000,
    0b1111111111011100,
)
WOLF_HOWLING = (
    0b0000000000000010,
    0b0000000000000110,
    0b0000000100001110,
    0b0000000110011100,
    0b0000000111111100,
    0b0000001111111000,
    0b0000001111110000,
    0b0000011111100000,
    0b0000011111110000,
    0b0000111111110000,
    0b0000111111111000,
    0b0001111111111000,
    0b0001111110111000,
    0b0011111110111000,
    0b0111111110111000,
    0b1111111111011100,
)

TODAY_RISE = '\u2191'   # ↑
TODAY_SET = '\u2193'    # ↓
TOMORROW_RISE = '\u219F'# ↟
TOMORROW_SET = '\u21A1' # ↡

COLOR_BRIGHTNESS = 0.5
MOON_PHEN_COLOR = color.adjust_brightness(0xB8BFC9, COLOR_BRIGHTNESS) # (grey blue)
PERCENT_COLOR = color.adjust_brightness(0x9B24F9, COLOR_BRIGHTNESS) # (purple)
SUN_PHEN_COLOR = color.adjust_brightness(0xFBDE2C, COLOR_BRIGHTNESS) # (sun yellow)
TIME_COLOR = color.adjust_brightness(0xA00000, COLOR_BRIGHTNESS) # (red)
DATE_COLOR = color.adjust_brightness(0x46BBDF, COLOR_BRIGHTNESS) # (aqua)
MOON_PHASE_COLOR = color.adjust_brightness(0xBB9946, COLOR_BRIGHTNESS)

LARGE_FONT = bitmap_font.load_font('/fonts/helvB12.bdf')
SMALL_FONT = bitmap_font.load_font('/fonts/helvR10.bdf')
SYMBOL_FONT = bitmap_font.load_font('/fonts/6x10.bdf')
LARGE_FONT.load_glyphs('0123456789:')
SMALL_FONT.load_glyphs('0123456789:/.%-+')
SYMBOL_FONT.load_glyphs('\u2191\u2193\u219F\u21A1') # ↑ ↓ ↟ ↡

# NOTE! These values correspond to the _order_ of the clock_face.append() calls below. See comments there
CLOCK_PERCENT = 5
CLOCK_TIME = 6
CLOCK_DATE = 7
# Element 8 is a symbol indicating next rise or set - Color is overridden by event colors
CLOCK_GLYPH = 8
# Element 9 is the time of (or time to) next rise/set event - Color is overridden by event colors
CLOCK_EVENT = 9
CLOCK_DATE = 10
CLOCK_PHASE = 11

# Button overrides of the sleep schedule
FOLLOW_SCHEDULE = 0
FORCED_ASLEEP = 1
FORCED_AWAKE = 2

current_event = NUM_EVENTS
asleep = False
latitude = None
longitude = None
utc_offset = None       # Offset currently in effect, e.g. '-07:00' during PDT
std_offset_hours = -8.0 # Standard (winter) offset, from secrets
dst_rule = 'US'         # Daylight saving rule, from secrets: 'US', 'EU' or None
esp32_wifi_sync = None
last_update_sec = None
brightness = 0.0
dwell = 10
flipbook_played = False
howled_day = None

########################################################################################################################

def get_timestamp_from_esp32_wifi():
    global esp32_wifi_sync, utc_offset

    retries = 100
    esp_time = None
    if esp32_wifi_sync is None:
        print('Syncing WiFi with ESP32...', end='')
    while retries > 0 and not esp_time:
        try:
            esp_time = esp.get_time() # In UTC
            if not esp_time:
                raise Exception('No time returned')
            else:
                if esp32_wifi_sync is None: print()
        except Exception:
            print('.', end='')
            time.sleep(1)
            retries -= 1

    if esp_time:
        esp32_wifi_sync = True
        hours = dst.offset_hours(esp_time[0], std_offset_hours, dst_rule)
        offset = format_offset_hours(hours)
        if offset != utc_offset:
            print('UTC offset is now {}'.format(offset))
            utc_offset = offset
        adjusted = esp_time[0] + int(hours * 3600)
        return time.localtime(adjusted)
    else:
        print('Failed to Sync WiFi with ESP32!')
        return None

# The override is kept in backup RAM, which survives restarts (e.g. by the watchdog) but not a loss of power. Its
# contents are random after power-up, so they only count if they start with this signature
SIGNATURE = b'MOON'

def get_override():
    return sleep_memory[4] if bytes(sleep_memory[0:4]) == SIGNATURE else FOLLOW_SCHEDULE

def set_override(value):
    sleep_memory[0:5] = SIGNATURE + bytes([value])

# When forced asleep, the clock will remain sleeping until forced awake
def sleep(forced = False):
    global asleep
    if forced: set_override(FORCED_ASLEEP)
    if not asleep:
        # CP10: use root_group assignment
        display.root_group = snoozing
        display.refresh()
        asleep = True

# When forced awake, will resume sleeping at the next scheduled time, if configured to do so
def wake(forced = False):
    global asleep, datetime
    if forced: set_override(FORCED_AWAKE)
    if asleep:
        # CP10: use root_group assignment
        display.root_group = clock_face
        display.refresh()
        asleep = False
        datetime = update_time()

def minutes_after_midnight(hh_mm_string):
    hour, minute = hh_mm_string.split(':')
    return int(hour) * 60 + int(minute)

# Follow the sleep schedule, unless a button press has overridden it
def sleep_or_wake(sleep_time, wake_time):
    local_time = time.localtime()
    now = local_time.tm_hour * 60 + local_time.tm_min
    start = minutes_after_midnight(sleep_time)
    end = minutes_after_midnight(wake_time)
    if start <= end:
        sleepy_time = start <= now < end
    else: # Sleeping hours cross midnight
        sleepy_time = now >= start or now < end

    if not sleepy_time and get_override() == FORCED_AWAKE: set_override(FOLLOW_SCHEDULE)
    if not asleep and sleepy_time and get_override() != FORCED_AWAKE:
        print('Current time is {0} and sleep_time is {1}. Going to sleep...'.format(hh_mm(local_time), sleep_time))
        sleep()
    elif asleep and not sleepy_time and get_override() != FORCED_ASLEEP:
        print('Current time is {0} and wake_time is {1}. Waking up...'.format(hh_mm(local_time), wake_time))
        wake()

def check_buttons():
    if not pin_down.value: # negating to indicate button pressed because Pull.UP 😵
        while not pin_down.value: pass
        sleep(forced = True)
    if not pin_up.value:
        while not pin_up.value: pass
        wake(forced = True)

def update_time():
    """Sync with ESP32 WiFi and return UTC struct_time"""
    time_struct = get_timestamp_from_esp32_wifi()
    if time_struct is not None:
        esp32_wifi_sync = True
        RTC().datetime = time_struct
        return time_struct  # Return struct_time, not mktime
    else:
        return RTC().datetime  # Already struct_time

def hh_mm(time_struct):
    """
    Return a 12-hour formatted string with alternating colon separator
    Example: 2:35 ... 2 35 ... 2:35 ... 2 35 ...
    """

    hour = (time_struct.tm_hour) % 24
    minute = (time_struct.tm_min) % 60

    # Adjust hour if minutes overflow
    if time_struct.tm_min >= 60:
        hour = (hour + 1) % 24

    # Format as 12-hour clock
    hour12 = 12 if hour % 12 == 0 else hour % 12
    # Flash colon time separator
    separator = ':' if time_struct.tm_sec % 2 == 0 else ' '
    return "{0}{1}{2:02d}".format(hour12, separator, minute)

def strftime(time_struct):
    """
    Return a date/time string
    Format: MM/DD/YYYY HH:MM:SS ±HHMM
    """
    hour = (time_struct.tm_hour) % 24
    minute = (time_struct.tm_min) % 60

    return "{0:0>2}/{1:0>2}/{2:0>4} {3:0>2}:{4:0>2}:{5:0>2} {6}".format(
        time_struct.tm_mon,
        time_struct.tm_mday,
        time_struct.tm_year,
        hour,
        minute,
        time_struct.tm_sec,
        utc_offset
    )

def display_event(name, event, icon, event_y, glyph_x, center_x, phase_glyph):
    """
    Display a sun/moon event on the clock.
    event_y: vertical position of the event
    glyph_x: horizontal position of the icon
    center_x: horizontal center of the text
    """
    if event is not None:
        time_struct = time.localtime(event)

    if name.startswith('Sun'):
        event_color = SUN_PHEN_COLOR
        if event is not None:
            hour = 12 if time_struct.tm_hour == 0 else time_struct.tm_hour
            event_time_str = '{0}:{1:0>2}'.format(hour, time_struct.tm_min)
    else:
        event_color = MOON_PHEN_COLOR
        if event is not None:
            event_time_str = '{0}:{1:0>2}'.format(time_struct.tm_hour, time_struct.tm_min)

    # Update glyph
    clock_face[CLOCK_GLYPH].color = event_color
    clock_face[CLOCK_GLYPH].text = icon
    clock_face[CLOCK_GLYPH].x = glyph_x
    clock_face[CLOCK_GLYPH].y = event_y

    # If no event, display placeholder
    if event is None:
        event_time_str = '--:--'

    # Update event label
    clock_face[CLOCK_EVENT] = Label(SMALL_FONT, color=event_color, text=event_time_str)
    clock_face[CLOCK_EVENT].x = max(glyph_x + 6, center_x - clock_face[CLOCK_EVENT].bounding_box[2] // 2)
    clock_face[CLOCK_EVENT].y = event_y

def show_moon(frame, y=0):
    """Load one moon image from the drive and put it in the moon's place on the clock face"""
    try:
        bitmap = displayio.OnDiskBitmap('moon/moon{:02d}.bmp'.format(frame))
        clock_face[0] = displayio.TileGrid(bitmap, pixel_shader=displayio.ColorConverter(), y=y)
    except Exception as e:
        print("Error loading bitmap: {}".format(e))

def play_flipbook():
    """
    Run the moon once through a whole lunar month, ending back on today's image. Takes a couple of seconds, well under
    the watchdog limit, but feeds the watchdog now and then in case loading images from the drive is slow.
    """
    frames = NUM_MOON_IMAGES // FLIPBOOK_STEP
    for i in range(1, frames + 1):
        if i % 5 == 0: watchdog.feed()
        show_moon((moon_frame + i * FLIPBOOK_STEP) % NUM_MOON_IMAGES)
        display.refresh()
        time.sleep(FLIPBOOK_DELAY)

def draw_werewolf(bitmap, wolf):
    """
    Draw a pale full moon with a black hill and a wolf silhouette into a 32x32, 2-color bitmap. Integer math only:
    the moon's center (15.5, 13.5) and radius 12.5 are doubled to keep them whole
    """
    for y in range(32):
        for x in range(32):
            in_moon = (2 * x - 31) ** 2 + (2 * y - 27) ** 2 <= 625
            below_hill = y >= 27 + (x - 20) ** 2 * 3 // 196
            bitmap[x, y] = 1 if in_moon and not below_hill else 0
    for row, bits in enumerate(wolf):
        for col in range(16):
            if bits & (0x8000 >> col): bitmap[8 + col, 12 + row] = 0

def play_werewolf():
    """
    Full moon easter egg: a wolf sits in front of the moon, howls 'AWOO!', and then thanks the original author.
    Takes about 8 seconds, so it feeds the watchdog as it goes. Scrolls 2 pixels at a time to keep it short
    """
    bitmap = displayio.Bitmap(32, 32, 2)
    palette = displayio.Palette(2)
    palette[1] = WEREWOLF_COLOR
    label = Label(terminalio.FONT, color=WEREWOLF_COLOR, text='')
    # The label goes first, so the scene's black background hides text scrolling behind it in landscape
    scene = displayio.Group()
    scene.append(label)
    scene.append(displayio.TileGrid(bitmap, pixel_shader=palette))
    if landscape_orientation:
        text_x, text_y, left_edge = 33, 15, 32
    else:
        text_x, text_y, left_edge = 1, 47, 0
    label.x, label.y = text_x, text_y

    draw_werewolf(bitmap, WOLF_SITTING)
    display.root_group = scene
    display.refresh()
    time.sleep(1)
    watchdog.feed()

    draw_werewolf(bitmap, WOLF_HOWLING)
    for n in range(1, 6):
        label.text = 'AWOO!'[:n]
        display.refresh()
        time.sleep(0.25)
    watchdog.feed()
    time.sleep(1.5)
    watchdog.feed()

    draw_werewolf(bitmap, WOLF_SITTING)
    label.text = WEREWOLF_CREDIT
    x = display.width
    step = 0
    while x > left_edge - label.bounding_box[2]:
        label.x = x
        display.refresh()
        time.sleep(0.03)
        x -= 2
        step += 1
        if step % 10 == 0: watchdog.feed()

    display.root_group = clock_face
    display.refresh()

def werewolf_time():
    """
    True once per full moon day, at the first top of the hour after both the moon has risen and the sun has set.
    Never true if neither happens that day, e.g. in the polar summer
    """
    today = days[TODAY]
    if today.phase != 'Full Moon' or howled_day == local_time.tm_mday:
        return False
    after = [t for t in (today.moonrise, today.sunset) if t is not None]
    return len(after) > 0 and time.time() >= max(after)

def check_flipbook():
    """
    Play the flip-book once at the top of each hour, unless the clock is asleep or it's turned off in secrets. On
    full moon nights, the werewolf takes the flip-book's place once
    """
    global flipbook_played, howled_day
    if local_time.tm_min != 0:
        flipbook_played = False
    elif not flipbook_played:
        flipbook_played = True
        if asleep or not secrets.get('flipbook', True):
            return
        if werewolf_time():
            howled_day = local_time.tm_mday
            print('Top of the hour on a full moon night: AWOO!')
            play_werewolf()
            gc.collect()
        else:
            print('Top of the hour: playing the moon flip-book')
            play_flipbook()

def log_exception_and_restart(e):
    """
    Logs an exception to a file, then restarts the board.
    """
    msg = "{0}: [VERSION {1}] (RAM {2:,}) - {3}\n".format(
        strftime(time.localtime()), VERSION, gc.mem_free(), e
    )
    try:
        log = open('exceptions.log', 'a')   # Can fail if filesystem is read-only or full
        log.write(msg)
        log.flush()
        log.close()
    except Exception as e:
        print(msg)
        print(str(e))
        reload() # Reboot / restart

def get_lat_long():
    """
    Read the required latitude and longitude from secrets, stopping with a clear error if either is missing
    """
    global latitude, longitude
    latitude = secrets.get('latitude')
    longitude = secrets.get('longitude')
    if latitude is None or longitude is None:
        raise RuntimeError("Set both 'latitude' and 'longitude' in secrets.py")
    print('Lat/lon: {0}, {1}'.format(latitude, longitude))

def get_utc_offset():
    """
    Read the standard (winter) UTC offset and daylight saving rule from secrets. The offset in effect at any moment
    is then worked out automatically by the dst module.
    """
    global std_offset_hours, dst_rule
    std_offset_hours = tz_hours_from_offset(secrets.get('utc_offset', '-08:00'))
    dst_rule = secrets.get('dst', 'US')
    print('Standard UTC offset: {}, daylight saving rule: {}'.format(format_offset_hours(std_offset_hours), dst_rule))

def format_offset_hours(hours):
    """
    Convert float hours such as -7.0 or 5.5 into standard ±HH:MM
    """
    sign = '-' if hours < 0 else '+'
    minutes = int(abs(hours) * 60 + 0.5)
    return '{}{:02d}:{:02d}'.format(sign, minutes // 60, minutes % 60)

def tz_hours_from_offset(offset_str):
    """
    Convert a UTC offset string such as "-800", "-08:00", "+530" or "+05:30" to float hours (e.g. -8.0, 5.5)
    """
    offset_str = offset_str.strip().replace(':', '')
    sign = -1 if offset_str.startswith('-') else 1
    digits = offset_str.lstrip('+-')
    if len(digits) <= 2:
        return sign * int(digits)
    return sign * (int(digits[:-2]) + int(digits[-2:]) / 60)

########################################################################################################################

class SolarEphemera:
    """
    Sun and moon ephemera for one local day, computed on-device (see ephemeris.py).
    Event times are epoch seconds (local time) or None when the event does not occur that day.
    """

    def __init__(self, datetime):
        self.datetime = datetime
        self.sunrise = self.sunset = self.moonrise = self.moonset = None
        self.percent = 100 # Default to full moon
        self.phase = None

        print('Computing sun & moon ephemera for {:04d}-{:02d}-{:02d}'.format(datetime.tm_year, datetime.tm_mon, datetime.tm_mday))
        try:
            tz = dst.offset_hours_for_date(datetime.tm_year, datetime.tm_mon, datetime.tm_mday, std_offset_hours, dst_rule)
            e = Ephemeris(datetime.tm_year, datetime.tm_mon, datetime.tm_mday, float(latitude), float(longitude), tz)
        except Exception as ex:
            print('Failed to compute ephemera: {}'.format(ex))
            return

        self.percent = e.percent
        self.phase = e.phase
        self.sunrise = self.epoch(e.sunrise)
        self.sunset = self.epoch(e.sunset)
        self.moonrise = self.epoch(e.moonrise)
        self.moonset = self.epoch(e.moonset)

    def epoch(self, minutes):
        """Convert minutes after local midnight on this ephemera's date to epoch seconds"""
        if minutes is None:
            return None
        d = self.datetime
        return time.mktime(time.struct_time((d.tm_year, d.tm_mon, d.tm_mday, minutes // 60, minutes % 60, 0, -1, -1, -1)))

########################################################################################################################

def update_display(time_only=False):
    global moon_frame, percent_illum, days, current_event, last_update_sec, moon_phase

    # moon_frame = 90 if waning crescent and percent = 10
    # moon_frame = 10 if waxing crescent and percent = 10
    # moon_frame == 50 if full moon and percent >= 100.0
    # moon_frame == 99 if new moon and percent <= 0.0
    percent_illum = int(days[TODAY].percent)
    moon_phase = days[TODAY].phase
    moon_frame = 100 - percent_illum // 2
    phase_glyph = ''
    if moon_phase != None:
        if "Waning" in moon_phase:
            phase_glyph = '-'
            moon_frame = 100 - percent_illum // 2
        if "Waxing" in moon_phase:
            phase_glyph = '+'
            moon_frame = percent_illum // 2
        if "New Moon" in moon_phase:
            phase_glyph = ''
            moon_frame = 99
        if "Full Moon" in moon_phase:
            phase_glyph = ''
            moon_frame = 50
    moon_frame = moon_frame % NUM_MOON_IMAGES # Ensure we never go over 100
    if landscape_orientation:
        MOON_Y = 0
        CENTER_X = 48
        TIME_Y = 6
        DATE_Y = 16
        EVENT_Y = 27
        CLOCK_GLYPH_X = 30
    else:
        MOON_Y = 0
        CENTER_X = 16
        TIME_Y = 37
        DATE_Y = 47
        EVENT_Y = 57
        CLOCK_GLYPH_X = 0

    show_moon(moon_frame, MOON_Y)

    # Update minimal set of display elements and return quickly
    if time_only:
        global brightness, dwell

        # Draw time with alternating (flashing) colon separator
        clock_face[CLOCK_TIME].text = hh_mm(local_time)
        clock_face[CLOCK_TIME].x = CENTER_X - clock_face[CLOCK_TIME].bounding_box[2] // 2
        clock_face[CLOCK_TIME].y = TIME_Y

        # Draw brightening glyph for waxing, or dimming glyph for waning
        clock_face[CLOCK_PHASE].x = 0
        clock_face[CLOCK_PHASE].y = 2
        clock_face[CLOCK_PHASE].text = phase_glyph
        if phase_glyph == '+':
            brightness = brightness + 0.1
            if brightness >= 1.0:
                brightness = 1.0
                if dwell > 0: dwell = dwell - 1
                else:
                    brightness = 0.0
                    dwell = 10
        else:
            brightness = brightness - 0.1
            if brightness <= 0.0:
                brightness = 0.0
                if dwell > 0: dwell = dwell - 1
                else:
                    brightness = 1.0
                    dwell = 10
        clock_face[CLOCK_PHASE].color = color.adjust_brightness(0xBB9946, brightness)

        display.refresh()
        return

    if last_update_sec == local_time.tm_sec:
        return

    clock_face[CLOCK_PERCENT].text = '100%' if percent_illum >= 99 else '{:.1f}%'.format(percent_illum)
    clock_face[CLOCK_PERCENT].x = 16 - clock_face[CLOCK_PERCENT].bounding_box[2] // 2
    clock_face[CLOCK_PERCENT].y = MOON_Y + 16
    for i in range(1, 5): clock_face[i].text = clock_face[CLOCK_PERCENT].text

    clock_face[1].x, clock_face[1].y = clock_face[CLOCK_PERCENT].x, clock_face[CLOCK_PERCENT].y - 1
    clock_face[2].x, clock_face[2].y = clock_face[CLOCK_PERCENT].x - 1, clock_face[CLOCK_PERCENT].y
    clock_face[3].x, clock_face[3].y = clock_face[CLOCK_PERCENT].x + 1, clock_face[CLOCK_PERCENT].y
    clock_face[4].x, clock_face[4].y = clock_face[CLOCK_PERCENT].x, clock_face[CLOCK_PERCENT].y + 1

    event_map = [
        ('Moonset tomorrow', days[TOMORROW].moonset, TOMORROW_SET),
        ('Moonrise tomorrow', days[TOMORROW].moonrise, TOMORROW_RISE),
        ('Sunset tomorrow', days[TOMORROW].sunset, TOMORROW_SET),
        ('Sunrise tomorrow', days[TOMORROW].sunrise, TOMORROW_RISE),
        ('Moonset today', days[TODAY].moonset, TODAY_SET),
        ('Moonrise today', days[TODAY].moonrise, TODAY_RISE),
        ('Sunset today', days[TODAY].sunset, TODAY_SET),
        ('Sunrise today', days[TODAY].sunrise, TODAY_RISE)
    ]

    event_name, event_time, icon = event_map[(NUM_EVENTS - current_event) % NUM_EVENTS]
    display_event(event_name, event_time, icon, EVENT_Y, CLOCK_GLYPH_X, CENTER_X, phase_glyph)

    clock_face[CLOCK_TIME].text = hh_mm(local_time)
    clock_face[CLOCK_TIME].x = CENTER_X - clock_face[CLOCK_TIME].bounding_box[2] // 2
    clock_face[CLOCK_TIME].y = TIME_Y

    clock_face[CLOCK_DATE].text = '{0}-{1:02d}'.format(local_time.tm_mon, local_time.tm_mday)
    clock_face[CLOCK_DATE].x = CENTER_X - clock_face[CLOCK_DATE].bounding_box[2] // 2
    clock_face[CLOCK_DATE].y = DATE_Y

    display.refresh()
    last_update_sec = local_time.tm_sec

    current_event = current_event - 1 if current_event > 1 else NUM_EVENTS

########################################################################################################################

# Setup force sleep and wake buttons
pin_down = DigitalInOut(board.BUTTON_DOWN)
pin_down.switch_to_input(pull=Pull.UP)
pin_up = DigitalInOut(board.BUTTON_UP)
pin_up.switch_to_input(pull=Pull.UP)

display = Matrix(bit_depth=BIT_DEPTH).display
accelerometer = LIS3DH_I2C(busio.I2C(board.SCL, board.SDA), address=0x19)
accelerometer.acceleration
time.sleep(0.1)
display.rotation = (int(((math.atan2(-accelerometer.acceleration.y, -accelerometer.acceleration.x) + math.pi) / (math.pi * 2) + 0.875) * 4) % 4) * 90
landscape_orientation = display.rotation in (0, 180)
clock_face = displayio.Group()
snoozing = displayio.Group()

# Append elements to clock_face
try:
    splash_screen_image = 'splash-landscape.bmp' if landscape_orientation else 'splash-portrait.bmp'
    clock_face.append(displayio.TileGrid(displayio.OnDiskBitmap(splash_screen_image), pixel_shader=displayio.ColorConverter()))
    snoozing.append(displayio.TileGrid(displayio.OnDiskBitmap('sleeping.bmp'), pixel_shader=displayio.ColorConverter()))
except Exception as e:
    print("Error loading image(s): {}".format(e))
    clock_face.append(Label(SMALL_FONT, color=0xFF0000, text='ERROR!'))
    clock_face[0].x = (display.width - clock_face[0].bounding_box[2] + 1) // 2
    clock_face[0].y = display.height // 2 - 1

if get_override() == FORCED_ASLEEP:
    sleep() # Stay asleep after a restart
else:
    display.root_group = clock_face
    display.refresh()

for i in range(4): clock_face.append(Label(SMALL_FONT, color=0, text='99.9%', y=-99))
clock_face.append(Label(SMALL_FONT, color=PERCENT_COLOR, text='99.9%', y=-99))
clock_face.append(Label(LARGE_FONT, color=TIME_COLOR, text='24:59', y=-99))
clock_face.append(Label(SMALL_FONT, color=DATE_COLOR, text='12/31', y=-99))
clock_face.append(Label(SYMBOL_FONT, color=0x00FF00, text='x', y=-99))
clock_face.append(Label(SMALL_FONT, color=0x00FF00, text='24:59', y=-99))
clock_face.append(Label(SMALL_FONT, color=DATE_COLOR, text='12', y=-99))
clock_face.append(Label(SMALL_FONT, color=MOON_PHASE_COLOR, text='+', y=-99))

# Check the settings before connecting, so mistakes show up even when WiFi is down
get_utc_offset()
get_lat_long()

esp32_cs = DigitalInOut(board.ESP_CS)
esp32_ready = DigitalInOut(board.ESP_BUSY)
esp32_reset = DigitalInOut(board.ESP_RESET)
spi = busio.SPI(board.SCK, board.MOSI, board.MISO)
esp = adafruit_esp32spi.ESP_SPIcontrol(spi, esp32_cs, esp32_ready, esp32_reset)
wifi = Network(status_neopixel=board.NEOPIXEL, esp=esp, external_spi=spi, debug=False)
wifi.connect()

datetime = update_time()

days = [
    SolarEphemera(datetime),
    SolarEphemera(time.localtime(time.mktime(datetime) + 86400))
]

watchdog.timeout = WATCHDOG_TIMEOUT
watchdog.mode = WatchDogMode.RESET

########################################################################################################################

while True:
    display.rotation = (int(((math.atan2(-accelerometer.acceleration.y, -accelerometer.acceleration.x) + math.pi) / (math.pi * 2) + 0.875) * 4) % 4) * 90
    landscape_orientation = display.rotation in (0, 180)
    watchdog.feed()
    local_time = time.localtime()

    if secrets.get('sleep_time') and secrets.get('wake_time'): sleep_or_wake(secrets['sleep_time'], secrets['wake_time'])

    if local_time.tm_mday == days[TOMORROW].datetime.tm_mday:
        datetime = update_time()
        days = [
            SolarEphemera(datetime),
            SolarEphemera(time.localtime(time.mktime(datetime) + 86400))
        ]
        datetime = update_time()

    next_refresh_time = time.time() + REFRESH_DELAY
    while(time.time() < next_refresh_time):
        watchdog.feed()
        check_buttons()
        local_time = time.localtime()
        update_display(True)
        check_flipbook() # After update_display, which works out today's moon_frame
        time.sleep(0.1)

    # if asleep:
    #     print('.', end = '')
    #     check_buttons()
    #     continue

    datetime = update_time()
    current_time = time.time()

    check_buttons()
    update_display()
    check_buttons()
    gc.collect()

    print('Moon Clock: Version {} ({:,} RAM free) @ {} moon_frame: {}, percent_illum: {:.2f}, moon_phase: {}'.format(
        VERSION, gc.mem_free(), strftime(local_time), moon_frame, percent_illum, moon_phase
    ))
