# 🎬 ClipStream Studio

Fast, minimal, and clean YouTube stream and clip downloader with full **Light & Dark mode** support, automatic audio merging into **MP4 / MKV**, fast 2-second timestamp trimming, and configurable download locations.

---

## ⚡ Quick Start (Local Computer)

### Method 1: One-Click Launch (macOS Finder)
Simply **double-click** the [`run.command`](run.command) file in Finder. It will open Terminal and launch the app in your default browser.

---

### Method 2: Run via Terminal Script
Open your terminal in this directory and run:

```bash
./run.sh
```

The script will automatically:
1. Verify Python 3 and FFmpeg.
2. Check and install all dependencies (`streamlit`, `yt-dlp`).
3. Launch the web UI at `http://localhost:8501`.

---

### Method 3: Manual Run
If you prefer running manual commands:

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the Streamlit web app
streamlit run app.py
```

Then open your browser at **`http://localhost:8501`**.

---

## 💻 CLI Downloader ([`yt.py`](yt.py))

You can also download videos directly from your terminal:

```bash
# 1. Download full video in MP4 (default) to ~/Downloads
python3 yt.py "https://youtu.be/..."

# 2. Download in MKV format
python3 yt.py "https://youtu.be/..." --mkv

# 3. Fast timestamp clipping (e.g., from 00:10 to 01:30)
python3 yt.py "https://youtu.be/..." 00:10 01:30

# 4. Save to a custom destination (Desktop, external drive, etc.)
python3 yt.py "https://youtu.be/..." --out ~/Desktop
```

---

## 🛠️ Prerequisites

- **Python 3.10+**: Pre-installed on macOS or install via `brew install python`.
- **FFmpeg**: Required for stream muxing and timestamp trimming.
  ```bash
  brew install ffmpeg
  ```
- **Deno or Node.js** (Optional but recommended): Enables full 4K/1080p60 DASH format extraction on recent YouTube player clients.
  ```bash
  brew install deno
  ```

---

## 📁 Key Files

- [`app.py`](app.py): The main web application (Streamlit).
- [`yt.py`](yt.py): Command-line downloader script.
- [`run.sh`](run.sh): Shell launcher script.
- [`run.command`](run.command): Double-clickable macOS Finder launcher.
- [`requirements.txt`](requirements.txt): Python package dependencies.
- [`.streamlit/config.toml`](.streamlit/config.toml): Colours, font and light/dark theme. Light/dark follows your Mac's appearance; switch it from the ⋮ menu → Settings.
