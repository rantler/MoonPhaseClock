# This file is where you keep WiFi settings, passwords, and other settings.
# Copy it to secrets.py, then fill in your own values.
#
# DO NOT CHECK secrets.py INTO SOURCE CONTROL!
#
secrets = {
    # Required
    'ssid': 'MyWiFiNetwork',
    'password': 'WiFiPassword',
    'latitude': 47.608013,
    'longitude': -122.335167,

    # Optional
    'sleep_time': '23:30',   # 24-hour time. Leave out sleep_time or wake_time to turn off scheduled sleep
    'wake_time': '06:00',
    'utc_offset': '-08:00',  # Standard (winter) time offset from UTC
    'dst': 'US',             # Daylight saving rule: 'US', 'EU' or None
    'flipbook': True         # Run the moon through a lunar month at the top of each hour (and howl at full moons)
}
