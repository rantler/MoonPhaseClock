# On-device sun and moon ephemeris for the Moon Clock.
#
# Computes sunrise, sunset, moonrise, moonset, lunar illumination and phase name for a
# given local date, latitude, longitude and UTC offset -- no network service required.
#
# Algorithms: low-precision solar coordinates and a truncated lunar theory from Jean Meeus,
# "Astronomical Algorithms" (2nd ed.), chapters 12, 13, 25, 47 and 48. Rise/set use the same
# conventions as the USNO: sun upper limb at -0.833 deg (refraction + semi-diameter), moon
# center at 0.7275 * parallax - 0.5667 deg. Typical error versus USNO is a minute or less.
#
# Precision note: CircuitPython floats on the SAMD51 carry only ~6 significant digits, so the
# day count from J2000 never goes into a float. The large "rate * whole days" part of every
# angle is computed with exact integers (rates in 1e-12 degrees/day) and reduced mod 360
# before converting; only small values ever become floats.

from math import sin, cos, asin, atan2, sqrt, radians, degrees

_PICO = 1000000000000          # 1e12, scale for the integer rates below
_FULL_CIRCLE = 360 * _PICO

# (degrees at J2000.0, integer rate in 1e-12 deg/day, float rate in deg/day)
_MOON_L = (218.3164477, 13176396474585, 13.176396474585)   # Moon mean longitude L'
_MOON_D = (297.8501921, 12190749114398, 12.190749114398)   # Mean elongation D
_SUN_M = (357.5291092, 985600281749, 0.985600281749)       # Sun mean anomaly M
_MOON_M = (134.9633964, 13064992950185, 13.064992950185)   # Moon mean anomaly M'
_MOON_F = (93.2720950, 13229350240200, 13.229350240200)    # Argument of latitude F
_SUN_L = (280.46646, 985647360164, 0.985647360164)         # Sun mean longitude L0
_GMST = (280.46061837, 985647366290, 360.98564736629)      # Sidereal time (360 deg/day dropped from int rate)

_SUN_H0 = -0.8333
_OBLIQUITY = radians(23.4393)  # Change over the clock's lifetime is negligible

# Moon longitude terms (Meeus table 47.A): coefficient in 1e-6 deg, multiples of D, M, M', F
_LON_TERMS = (
    (6288774, 0, 0, 1, 0), (1274027, 2, 0, -1, 0), (658314, 2, 0, 0, 0),
    (213618, 0, 0, 2, 0), (-185116, 0, 1, 0, 0), (-114332, 0, 0, 0, 2),
    (58793, 2, 0, -2, 0), (57066, 2, -1, -1, 0), (53322, 2, 0, 1, 0),
    (45758, 2, -1, 0, 0), (-40923, 0, 1, -1, 0), (-34720, 1, 0, 0, 0),
    (-30383, 0, 1, 1, 0), (15327, 2, 0, 0, -2), (-12528, 0, 0, 1, 2),
    (10980, 0, 0, 1, -2), (10675, 4, 0, -1, 0), (10034, 0, 0, 3, 0),
    (8548, 4, 0, -2, 0), (-7888, 2, 1, -1, 0), (-6766, 2, 1, 0, 0),
    (-5163, 1, 0, -1, 0), (4987, 1, 1, 0, 0), (4036, 2, -1, 1, 0),
)
# Moon latitude terms (Meeus table 47.B): coefficient in 1e-6 deg
_LAT_TERMS = (
    (5128122, 0, 0, 0, 1), (280602, 0, 0, 1, 1), (277693, 0, 0, 1, -1),
    (173237, 2, 0, 0, -1), (55413, 2, 0, -1, 1), (46271, 2, 0, -1, -1),
    (32573, 2, 0, 0, 1), (17198, 0, 0, 2, 1), (9266, 2, 0, 1, -1),
    (8822, 0, 0, 2, -1), (8216, 2, -1, 0, -1), (4324, 2, 0, -2, -1),
    (4200, 2, 0, 1, 1),
)
# Moon distance terms (Meeus table 47.A): coefficient in metres (cosine terms)
_DIST_TERMS = (
    (-20905355, 0, 0, 1, 0), (-3699111, 2, 0, -1, 0), (-2955968, 2, 0, 0, 0),
    (-569925, 0, 0, 2, 0), (48888, 0, 1, 0, 0), (-3149, 0, 0, 0, 2),
    (246158, 2, 0, -2, 0), (-152138, 2, -1, -1, 0), (-170733, 2, 0, 1, 0),
    (-204586, 2, -1, 0, 0), (-129620, 0, 1, -1, 0), (108743, 1, 0, 0, 0),
    (104755, 0, 1, 1, 0),
)


def _days_from_civil(y, m, d):
    """Days since 1970-01-01 for a proleptic Gregorian date (integer math only)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


_J2000_DAY = _days_from_civil(2000, 1, 1)


def _angle(arg, n, f):
    """Angle in degrees (0-360) at n whole days + f fractional days after J2000.0."""
    whole = (arg[1] * n) % _FULL_CIRCLE
    return (arg[0] + whole / _PICO + arg[2] * f) % 360.0


class _Args:
    """Fundamental lunar/solar arguments (radians) at one instant."""

    def __init__(self, n, f):
        self.D = radians(_angle(_MOON_D, n, f))
        self.M = radians(_angle(_SUN_M, n, f))
        self.Mp = radians(_angle(_MOON_M, n, f))
        self.F = radians(_angle(_MOON_F, n, f))

    def arg(self, d, m, mp, f):
        return d * self.D + m * self.M + mp * self.Mp + f * self.F


def _sun_longitude(n, f, a):
    """Apparent ecliptic longitude of the sun, degrees."""
    m = a.M
    c = 1.914602 * sin(m) + 0.019993 * sin(2 * m) + 0.000289 * sin(3 * m)
    return (_angle(_SUN_L, n, f) + c - 0.00569) % 360.0


def _moon_position(n, f, a):
    """Moon's (longitude deg, latitude deg, distance km)."""
    lon = 0.0  # Sum the small terms first to limit float rounding
    for c, d, m, mp, ff in _LON_TERMS:
        lon += c * 1e-6 * sin(a.arg(d, m, mp, ff))
    lon += _angle(_MOON_L, n, f)
    lat = 0.0
    for c, d, m, mp, ff in _LAT_TERMS:
        lat += c * 1e-6 * sin(a.arg(d, m, mp, ff))
    dist = 385000.56
    for c, d, m, mp, ff in _DIST_TERMS:
        dist += c * 1e-3 * cos(a.arg(d, m, mp, ff))
    return lon % 360.0, lat, dist


def _equatorial(lon, lat):
    """Ecliptic (deg) to (right ascension rad, declination rad)."""
    lon, lat = radians(lon), radians(lat)
    se, ce = sin(_OBLIQUITY), cos(_OBLIQUITY)
    ra = atan2(sin(lon) * ce - (sin(lat) / cos(lat)) * se, cos(lon))
    dec = asin(sin(lat) * ce + cos(lat) * se * sin(lon))
    return ra, dec


class Ephemeris:
    """
    Sun and moon events for one local calendar day.

    Attributes (None when the event does not occur that day):
      sunrise, sunset, moonrise, moonset -- minutes after local midnight (0-1439)
      percent -- moon illumination percent at local noon (0-100)
      phase   -- 'New Moon', 'Waxing Crescent', 'Waxing Gibbous', 'Full Moon',
                 'Waning Gibbous' or 'Waning Crescent'
    """

    def __init__(self, year, month, day, latitude, longitude, tz_hours):
        self._n = _days_from_civil(year, month, day) - _J2000_DAY
        self._f0 = -0.5 - tz_hours / 24.0  # local midnight, relative to day n at 12:00 UT
        self._lat = radians(latitude)
        self._lon = longitude

        self.sunrise, self.sunset = self._rise_set(self._sun_altitude)
        self.moonrise, self.moonset = self._rise_set(self._moon_altitude)

        # Illumination and waxing/waning at local noon
        f = self._f0 + 0.5
        a = _Args(self._n, f)
        sun_lon = _sun_longitude(self._n, f, a)
        moon_lon, moon_lat, moon_dist = _moon_position(self._n, f, a)
        psi = acos_clamped(cos(radians(moon_lat)) * cos(radians(moon_lon - sun_lon)))
        i = atan2(149597870.0 * sin(psi), moon_dist - 149597870.0 * cos(psi))
        self.percent = round((1 + cos(i)) * 50, 1)

        elong_start = self._elongation(0.0)
        elong_end = self._elongation(1.0)
        waxing = ((moon_lon - sun_lon) % 360.0) < 180.0
        if elong_start < 180.0 <= elong_end:
            self.phase = 'Full Moon'
        elif elong_end < elong_start:     # Wrapped past 360 -> new moon today
            self.phase = 'New Moon'
        else:
            self.phase = ('Waxing ' if waxing else 'Waning ') + ('Crescent' if self.percent < 50 else 'Gibbous')

    def _elongation(self, day_fraction):
        f = self._f0 + day_fraction
        a = _Args(self._n, f)
        return (_moon_position(self._n, f, a)[0] - _sun_longitude(self._n, f, a)) % 360.0

    def _altitude(self, f, ra, dec):
        gmst = _angle(_GMST, self._n, f)
        h = radians(gmst + self._lon) - ra
        return degrees(asin(sin(self._lat) * sin(dec) + cos(self._lat) * cos(dec) * cos(h)))

    def _sun_altitude(self, hour):
        f = self._f0 + hour / 24.0
        ra, dec = _equatorial(_sun_longitude(self._n, f, _Args(self._n, f)), 0.0)
        return self._altitude(f, ra, dec) - _SUN_H0

    def _moon_altitude(self, hour):
        f = self._f0 + hour / 24.0
        lon, lat, dist = _moon_position(self._n, f, _Args(self._n, f))
        ra, dec = _equatorial(lon, lat)
        h0 = 0.7275 * degrees(asin(6378.14 / dist)) - 0.5667
        return self._altitude(f, ra, dec) - h0

    @staticmethod
    def _rise_set(altitude):
        """Scan the local day hourly for horizon crossings, then refine by bisection."""
        rise = set_ = None
        prev = altitude(0)
        for hour in range(1, 25):
            cur = altitude(hour)
            if (prev < 0) != (cur < 0):
                lo, hi, lo_alt = hour - 1.0, float(hour), prev
                for _ in range(10):   # 1 hour / 2^10 = ~3.5 seconds
                    mid = (lo + hi) / 2
                    mid_alt = altitude(mid)
                    if (mid_alt < 0) == (lo_alt < 0):
                        lo, lo_alt = mid, mid_alt
                    else:
                        hi = mid
                minutes = min(int((lo + hi) * 30 + 0.5), 1439)
                if prev < 0 and rise is None:
                    rise = minutes
                elif prev >= 0 and set_ is None:
                    set_ = minutes
            prev = cur
        return rise, set_


def acos_clamped(x):
    """acos() via atan2, tolerant of tiny float overshoot past +/-1."""
    x = max(-1.0, min(1.0, x))
    return atan2(sqrt(1 - x * x), x)
