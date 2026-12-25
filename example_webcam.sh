#!/bin/bash
#
# Webcam image download and processing
#
# GH, Dec. 2026

set -euo pipefail

# FlashAir card settings
FLASHAIR_URL="http://192.168.2.6"

# Webcam image options
WEBCAM_IMGWIDTH=1280
WEBCAM_FONT="/usr/share/fonts/TTF/IBMPlexMono-Text.ttf"
WEBCAM_FONTSIZE=24
WEBCAM_LABEL="SCHMITTEN-TOURISMUS.CH"

# Webcam retrieval options
SCRIPT_DIR="$HOME/webcam"
OUT_DIR="$SCRIPT_DIR/pulled"
ARCHIVE_DIR="$SCRIPT_DIR/archive"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MASK="$SCRIPT_DIR/mask.png"

# FTP transfer options
LOCAL_FILE="$SCRIPT_DIR/latest.jpg"
FTP_HOST="my.webcam-server.com"
FTP_REMOTE_FILE="webcam.jpg"

cd "$SCRIPT_DIR"


# Check options for "-a" archive mode flag
archive_mode=false
while getopts ":a" opt; do
    case "$opt" in
        a)
            archive_mode=true
            ;;
        \?)
            echo "Invalid option: -$OPTARG" >&2
            exit 1
            ;;
    esac
done
shift $((OPTIND - 1))


# Download all recorded images from the card
"$PYTHON_BIN" flashair.py \
  --url "$FLASHAIR_URL" \
  --quiet \
  get '/DCIM/???MEDIA/*.JPG' \
  --out-dir "$OUT_DIR"


# Find the most recent image among them
latest_file="$(
  find "$OUT_DIR" -type f -printf '%T@ %p\n' 2>/dev/null \
    | sort -n \
    | tail -n 1 \
    | cut -d' ' -f2-
)"


# Process the latest file for publication
if [ -n "$latest_file" ]; then
  "$PYTHON_BIN" process_webcam.py \
    --width "$WEBCAM_IMGWIDTH" \
    --font "$WEBCAM_FONT" \
    --font-size "$WEBCAM_FONTSIZE" \
    --label "$WEBCAM_LABEL" \
    --mask "$MASK" \
    "$latest_file" \
    "$LOCAL_FILE"

  # Move the latest file to archive if in archive mode
  if [[ "$archive_mode" == true ]]; then
      archive_file="$ARCHIVE_DIR/$(date -r "$latest_file" +%Y%m%d%H%M).jpg"
      mv "$latest_file" "$archive_file"
  fi

  # Remove all downloaded files
  rm -rf "$OUT_DIR"/???MEDIA
fi


# Upload the processed file
if [ -n "$LOCAL_FILE" ]; then
  # Uses ~/.netrc (chmod 600) for credentials, or pass -u "$FTP_USER:$FTP_PASS"
  curl --fail --silent --show-error \
    --noproxy '*' \
    --netrc-file "$HOME/.netrc" \
    --ftp-create-dirs \
    --connect-timeout 10 \
    --max-time 60 \
    --retry 2 \
    --retry-delay 3 \
    -T "$LOCAL_FILE" \
    "ftp://${FTP_HOST}/${FTP_REMOTE_FILE}"

  rm -f "$LOCAL_FILE"
fi
