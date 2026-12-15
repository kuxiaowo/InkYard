# 🌱 InkYard

> **Unified, zero-driver eco-printing web portal for iPadOS, macOS, and Windows.**  
> Enter your printer IP in Print Details before printing. The default address `192.0.2.1` is a placeholder. Use only on a trusted network. The server stores uploaded documents in `spool/` and print records in `logs/`.

---

## ✨ Key Features

- 🍏 **Minimalist Apple Design**: Clean Cupertino aesthetic with San Francisco typography, glassmorphism, responsive grid, and dark mode support.
- 🖨️ **Zero-Install Web Architecture**: No \$99 Apple developer fees, no mobile app approval delays, no Windows driver hassles. Runs seamlessly in Safari, Chrome, and Edge on iPadOS, macOS, and Windows.
- ⚡ **OpenCV & PyMuPDF Ink-Saving Engine**:
  - **Matrix Mode (50% Saved)**: Bayer 8x8 ordered dithering replaces solid black blocks with high-frequency dot matrix patterns.
  - **Eco Mode (25% Saved)**: Gamma curve lightening & scan noise suppression.
  - **Slide Whitening (60% Saved)**: Detects black/dark-blue PPT presentation backgrounds and turns them pure white while keeping text and diagrams crisp.
  - **Line Art (75% Saved)**: Canny edge sketch on pure white.
  - **Normal (0% Saved)**: Standard original print.
- 🔄 **Duplex by Default**: Two-sided printing is turned ON by default to maximize paper conservation.
- 📄 **Universal Format Support**: Drag and drop `.pdf`, `.pages` (native zip QuickLook extraction), `.docx`, `.pptx`, `.png`, `.jpg`, `.webp`.
- 🔍 **Interactive Live Split-View**: Real-time slider comparison showing original vs ink-saved version page-by-page before printing.
- 📢 **Humorous "Propaganda" Eco-Ticker**: Live dynamic JavaScript ticker showing exact paper sheets, ink volume (mL), trees spared, and punchy slogans.
- 🔒 **Canon Hold Queue Integration**: Automatically embeds student name and job title via LPD (RFC 1179) and PJL, so prints appear neatly in the Canon touchscreen hold list for manual release.
- 📊 **Telemetry & Analytics**: All prints logged to `logs/print_log.csv` with live in-app campus sustainability statistics.
- 🏷️ **Student Community Board**: Subtle card slot for campus clubs, study groups, and announcements.

---

## 🚀 Quick Start (macOS)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Launch the portal
./run_server_mac.sh
```

Visit **`http://localhost:5000`** in your browser.

---

## 🏫 Classroom PC Deployment (Windows 10/11)

See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for full instructions on configuring an idle classroom PC (such as Seewo 希沃一体机) to act as a permanent, zero-cost 24/7 print server for the entire school.

1. **If Python is not installed**: Double-click `install_python.bat` for 1-click auto-setup.
2. Run `setup_windows.ps1` (disables sleep, opens firewall).
3. Double-click `run_server_windows.bat`.
4. Put a QR code on the Canon printer pointing to `http://<CLASSROOM_PC_IP>:5000`.

---

## 🧪 Running Automated Tests

```bash
python3 -m unittest discover tests
```
The tests cover document conversion, image processing, print dispatch, packaging and server endpoints. Physical printing requires a compatible printer.
