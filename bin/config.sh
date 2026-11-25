# Shared settings and helpers for the bin/ scripts. Sourced, not run directly.
#
# To upgrade CircuitPython or the library bundle, change the versions here.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="${ROOT}/bin"
SRC="${ROOT}/src"
BUILD="${ROOT}/build"
CP_HOME="$(dirname "${ROOT}")"            # The "Circuit Python" folder that holds Firmware/ and Libraries/
FIRMWARE="${CP_HOME}/Firmware"

CP_VERSION="10.0.3"
BUNDLE="adafruit-circuitpython-bundle-10.x-mpy-20251114"

CP_UF2="${FIRMWARE}/adafruit-circuitpython-matrixportal_m4-en_US-${CP_VERSION}.uf2"
ERASE_UF2="${FIRMWARE}/Matrix_Portal_M4_Erase_Filesystem.uf2"
PASSTHROUGH_UF2="${FIRMWARE}/MatrixPortal_M4_ESP32_Passthrough_TinyUSB_2023_07_30.uf2"
NINA_BIN="${FIRMWARE}/NINA_W102-1.7.7.bin"
LIB_SRC="${CP_HOME}/Libraries/${BUNDLE}/lib"

# Libraries copied from the bundle into lib/
LIBS=(
  adafruit_bitmap_font
  adafruit_bus_device
  adafruit_display_text
  adafruit_esp32spi
  adafruit_fakerequests.mpy
  adafruit_io
  adafruit_lis3dh.mpy
  adafruit_matrixportal
  adafruit_minimqtt
  adafruit_portalbase
  adafruit_requests.mpy
  adafruit_ticks.mpy
  neopixel.mpy
)

# Files and folders copied from src/
FILES=(
  boot.py
  code.py
  color.py
  dst.py
  ephemeris.py
  fonts
  moon
  secrets.py
  settings.toml
  sleeping.bmp
  splash-landscape.bmp
  splash-portrait.bmp
)

# Modules compiled to .mpy when a matching mpy-cross is installed (saves RAM on the board)
MPY_MODULES=(color dst ephemeris)

########################################################################################################################

die() { echo "ERROR: $*" >&2; exit 1; }

require_file() { [ -e "$1" ] || die "Missing $1"; }

# Boards are identified by USB location (the physical port), which survives restarts into the bootloader. See bin/boards.

# board_get <location> <field>: prints number, mode, volume, cu, tty or serial for an attached board (fails if absent)
board_get() {
  local want="$1" field="$2" number location mode volume cu tty serial value
  while IFS=$'\t' read -r number location mode volume cu tty serial; do
    [ "${location}" = "${want}" ] || continue
    case "${field}" in
      number) value="${number}" ;; mode) value="${mode}" ;; volume) value="${volume}" ;;
      cu) value="${cu}" ;; tty) value="${tty}" ;; serial) value="${serial}" ;;
    esac
    [ "${value}" = "-" ] && value=""
    echo "${value}"
    return 0
  done < <("${BIN}/boards" --tsv)
  return 1
}

# board_label <location>: e.g. "board 2 (A5CBC606)". Remembered from selection time, since a restarting board briefly
# disappears from USB.
board_label() {
  local saved="LABEL_$1"
  if [ -z "${!saved:-}" ]; then
    eval "${saved}=\"board \$(board_get \"\$1\" number || echo '?') (\$(board_get \"\$1\" serial | cut -c1-8))\""
  fi
  echo "${!saved}"
}

# select_boards <allow_all yes|no>: sets SELECTED_BOARDS (space-separated locations) from $BOARD, which may be a number
# from bin/boards, a drive name ("CIRCUITPY 1"), a serial port, a serial number prefix, or "all". With no $BOARD: uses
# the only board attached, or asks which one when several are attached.
_select_boards() {
  local allow_all="$1" rows count matches number location mode volume cu tty serial choice
  rows="$("${BIN}/boards" --tsv)"
  [ -n "${rows}" ] || die "No boards found. Is one plugged in?"
  count="$(echo "${rows}" | wc -l | tr -d ' ')"

  if [ "${BOARD:-}" = all ]; then
    [ "${allow_all}" = yes ] || die "This script works on one board at a time; choose one with -b (see bin/boards)"
    SELECTED_BOARDS="$(echo "${rows}" | cut -f2 | tr '\n' ' ')"
  elif [ -n "${BOARD:-}" ]; then
    matches=""
    while IFS=$'\t' read -r number location mode volume cu tty serial; do
      case "${BOARD}" in
        "${number}" | "${location}" | "${volume}" | "${volume##*/}" | "${cu}" | "${tty}") matches="${matches} ${location}" ;;
        *) if [ "${#BOARD}" -ge 4 ] && [[ "${serial}" == "${BOARD}"* || "${cu}" == *"${BOARD}" ]]; then
             matches="${matches} ${location}"
           fi ;;
      esac
    done <<< "${rows}"
    set -- ${matches}
    [ "$#" -ge 1 ] || { "${BIN}/boards" >&2; die "No board matches '${BOARD}'"; }
    [ "$#" -eq 1 ] || { "${BIN}/boards" >&2; die "'${BOARD}' matches more than one board"; }
    SELECTED_BOARDS="$1"
  elif [ "${count}" -eq 1 ]; then
    SELECTED_BOARDS="$(echo "${rows}" | cut -f2)"
  elif [ -t 0 ]; then
    "${BIN}/boards"
    if [ "${allow_all}" = yes ]; then echo -n "Which board? (1-${count}, or a for all): "; else echo -n "Which board? (1-${count}): "; fi
    read -r choice
    case "${choice}" in a | A | all) BOARD=all ;; *) BOARD="${choice}" ;; esac
    _select_boards "${allow_all}"
    return
  else
    "${BIN}/boards" >&2
    die "${count} boards attached; choose one with -b <number>$([ "${allow_all}" = yes ] && echo ' or all with -a')"
  fi
}

select_boards() {
  local location
  _select_boards "$@"
  for location in ${SELECTED_BOARDS}; do board_label "${location}" > /dev/null; done
}

# require_mode <location> <mode>: fail unless the board is currently in that mode
require_mode() {
  local mode
  mode="$(board_get "$1" mode || echo disconnected)"
  [ "${mode}" = "$2" ] || die "$(board_label "$1") is ${mode}, not $2"
}

# wait_for_mode <location> <mode> <timeout seconds> <message>
wait_for_mode() {
  local location="$1" want="$2" timeout="$3" message="$4" waited=0
  [ "$(board_get "${location}" mode || true)" = "${want}" ] && return 0
  echo -n "${message}"
  until [ "$(board_get "${location}" mode || true)" = "${want}" ]; do
    [ "${waited}" -ge "${timeout}" ] && { echo; die "Timed out after ${timeout}s waiting for ${want} mode"; }
    echo -n "."
    sleep 1
    waited=$((waited + 1))
  done
  echo
}

# wait_while_mode <location> <mode> <timeout seconds> <message>: returns 1 on timeout
wait_while_mode() {
  local location="$1" mode="$2" timeout="$3" message="$4" waited=0
  echo -n "${message}"
  while [ "$(board_get "${location}" mode || true)" = "${mode}" ]; do
    [ "${waited}" -ge "${timeout}" ] && { echo; return 1; }
    echo -n "."
    sleep 1
    waited=$((waited + 1))
  done
  echo
}

# flash_uf2 <location> <uf2 file> <label>: copy firmware to the board's bootloader drive and wait for it to restart
flash_uf2() {
  local location="$1" uf2="$2" label="$3" volume
  require_file "${uf2}"
  wait_for_mode "${location}" bootloader 120 "Double-click the RESET button on $(board_label "${location}")"
  volume="$(board_get "${location}" volume)"
  echo "Flashing ${label} via ${volume}..."
  cp "${uf2}" "${volume}/" 2> /dev/null || true   # The board often restarts before cp finishes; check the result below
  wait_while_mode "${location}" bootloader 60 "Restarting" || die "Flashing ${label} failed. Double-click RESET and try again."
}
