# FlashAir Webcam Pipeline

A lightweight, automated suite of Python and Bash scripts that turns a **DJI Osmo Action 1** with a **Toshiba FlashAir Wi-Fi SD card** into a live, self-updating outdoor webcam.

Images are pulled over Wi-Fi from the FlashAir card to a local server, optionally resized and postprocessed (selective foreground blur + high-contrast text/timestamp overlay), and atomically uploaded via FTP to an external web server for display (e.g., on a WordPress site).

---

## Pipeline Overview

```text
[DJI Osmo Action 1 + Toshiba FlashAir]
                 │  (Wi-Fi / HTTP CGI)
                 ▼
          flashair.py           ──► Pulls & deletes JPGs into ./pulled/
                 │
                 ▼
       process_webcam.py        ──► Downsizes (default 1280px), optional masked blur,
                 │                  adds high-contrast text + local file timestamp
                 ▼
           webcam.sh            ──► Atomic FTP upload (.part → rename) via curl
                 │
                 ▼
     [External Web Server]      ──► Displayed via WordPress with cache-busting
```

---

## Project Structure

```text
.
├── flashair.py                    # CLI entry point for FlashAir card operations
├── classes/
│   ├── __init__.py
│   ├── FlashAirClient.py          # HTTP CGI wrapper (command.cgi / upload.cgi)
│   ├── FlashAirEntry.py           # Entry dataclass & FAT metadata
│   └── FlashAirOperations.py      # High-level list/get/delete logic
├── process_webcam.py              # Image resize, masked blur, and watermark overlay
├── webcam.sh                      # Orchestration script intended for cron
└── pulled/                        # Temporary local staging folder for retrieved JPGs
```

---

## Requirements

* **Hardware:**
  * DJI Osmo Action 1 (or any camera using a Toshiba FlashAir W-03/W-04 SD card)
  * Local Linux server on the same Wi-Fi network as the FlashAir card
* **Software:**
  * Python 3.10+
  * `Pillow` (`pip install pillow`) for `process_webcam.py`
  * `curl` (for reliable FTP uploads with `--noproxy` and `.netrc` support)
  * Standard utilities: `bash`, `cron`

---

## Setup & Configuration

### 1. Toshiba FlashAir Card (`/SD_WLAN/CONFIG`)

Configure the FlashAir card in station mode (`APPMODE=5`) so it joins your local Wi-Fi network, and enable `UPLOAD=1` so remote deletions via `upload.cgi?DEL=` are permitted.

```ini
[WLANSD]
DHCP_Enabled=NO
IP_Address=192.168.1.50
Subnet_Mask=255.255.255.0
Default_Gateway=192.168.1.1
Preferred_DNS_Server=192.168.1.1

[Vendor]
CIPATH=/DCIM/100__TSB/FA000001.JPG
APPMODE=5
APPSSID=your_wifi_ssid
APPNETWORKKEY=your_wifi_password
UPLOAD=1
```

> **Tip:** Alternatively, leave `DHCP_Enabled=YES` (or omit `[WLANSD]`) and assign a static DHCP lease/reservation in your router using the FlashAir card's MAC address.

### 2. FTP Credentials (`~/.netrc`)

To keep passwords out of `webcam.sh` and process listings, store your FTP credentials in `~/.netrc` with strict permissions (`chmod 600 ~/.netrc`):

```text
machine ftp.example.com
login your_ftp_username
password your_ftp_password
```

---

## Usage

### 1. Retrieving Images (`flashair.py`)

`flashair.py` communicates with the card's HTTP CGI endpoints (`command.cgi?op=100` for listing and `upload.cgi?DEL=` for deleting after download).

```bash
# List files recursively under /DCIM (with size and FAT date/time)
python3 flashair.py --url http://192.168.1.50 list

# Pull matching JPGs and delete them from the card
python3 flashair.py --url http://192.168.1.50 get '/DCIM/???MEDIA/*.JPG'

# Keep files on the card after downloading
python3 flashair.py --url http://192.168.1.50 get '*.JPG' --keep --out-dir ./pulled
```

### 2. Postprocessing (`process_webcam.py`)

`process_webcam.py` takes a raw (e.g., 4K) JPG and performs the following steps:

1. **Downsize** to `--width` (default: `1280` px) while preserving aspect ratio.
2. **Optional Masked Blur** — if `--mask` is supplied (B/W grayscale or RGBA alpha channel), feathers the mask and blurs the masked foreground regions.
3. **High-Contrast Text Overlay** — renders a character-only label and the input file's creation/modification timestamp in the machine's local timezone with a dark stroke and subtle drop shadow for legibility against both bright clouds and night skies.

> **Note:** DJI JPEGs can trigger a harmless Pillow `UserWarning: Image appears to be a malformed MPO file`. The script suppresses this specific warning while leaving all other warnings intact.

```bash
# Resize + watermark only (no mask)
python3 process_webcam.py pulled/102MEDIA/DJI_0001.JPG latest.jpg --width 1280

# Resize + selective foreground blur + custom label
python3 process_webcam.py pulled/102MEDIA/DJI_0001.JPG latest.jpg \
  --mask masks/cam01_mask.png \
  --width 1280 \
  --label "CAM-01 // RIDGE VIEW" \
  --blur-radius 12 \
  --feather-radius 4
```

### 3. Automated Pipeline (`webcam.sh` & Cron)

See the example `example_webcam.sh` script tying pull, processing, and atomic FTP upload together.

Modify it to your requirements, rename it to `webcam.sh`, make it executable and schedule it with `crontab -e`:

```bash
cp example_webcam.sh webcam.sh
chmod +x webcam.sh
```

```cron
*/5 * * * * /home/your_user/webcam/webcam.sh >> /home/your_user/webcam/webcam.log 2>&1
```

---

## WordPress Display & Cache Busting

Because the uploaded image always uses the same filename (`webcam.jpg`), prevent stale images by combining:

1. **Origin headers** (`.htaccess` inside `/webcam/` on Apache):
   ```apache
   <Files "webcam.jpg">
     Header set Cache-Control "no-store, no-cache, must-revalidate, max-age=0"
     Header set Pragma "no-cache"
     Header set Expires "0"
   </Files>
   ```
2. **CDN / Page Cache:** Bypass caching for `/webcam/webcam.jpg` in your CDN (e.g., Cloudflare) and exclude the webcam page or lower its TTL in your WordPress cache plugin.
3. **Timestamped `<img>` reload:** Use a small WordPress shortcode with JavaScript (`?t=Date.now()`) to refresh the image automatically at your cron interval.

---

## License

MIT