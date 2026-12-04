#!/usr/bin/env bash

# Resolve project directory
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR" || exit 1

# Ensure Homebrew and standard paths are loaded on macOS
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

echo "=========================================================="
echo "🎬  ClipStream Studio - YouTube Stream & Clip Downloader"
echo "=========================================================="
echo ""

# 1. Check Python 3
if ! command -v python3 &>/dev/null; then
    echo "❌ Error: Python 3 was not found in your system PATH."
    echo "👉 Please install Python 3 (e.g. 'brew install python' or from https://python.org)"
    exit 1
fi

# 2. Check FFmpeg (essential for stream merging and trimming)
if ! command -v ffmpeg &>/dev/null; then
    echo "⚠️  Warning: FFmpeg is not found in your PATH."
    echo "   FFmpeg is required to merge video and audio into MP4/MKV."
    echo "   Install it on Mac using: brew install ffmpeg"
    echo ""
fi

# 3. Check dependencies (streamlit, yt-dlp & yt-dlp-ejs YouTube challenge solver)
if python3 -c "import streamlit, yt_dlp, yt_dlp_ejs" &>/dev/null; then
    echo "✅ Dependencies verified!"
elif [ -x "$PROJECT_DIR/.venv/bin/python3" ] && "$PROJECT_DIR/.venv/bin/python3" -c "import streamlit, yt_dlp, yt_dlp_ejs" &>/dev/null; then
    source "$PROJECT_DIR/.venv/bin/activate"
    echo "✅ Virtual environment activated!"
else
    echo "📦 Dependencies missing. Setting up virtual environment (.venv)..."
    [ -x "$PROJECT_DIR/.venv/bin/python3" ] || python3 -m venv "$PROJECT_DIR/.venv" || exit 1
    source "$PROJECT_DIR/.venv/bin/activate"
    echo "⬇️ Installing requirements..."
    python3 -m pip install --upgrade pip
    if ! python3 -m pip install --upgrade -r "$PROJECT_DIR/requirements.txt"; then
        echo "❌ Failed to install requirements. Check your internet connection and try again."
        exit 1
    fi
    echo "✅ Setup complete!"
fi

echo ""
echo "🚀 Launching ClipStream Studio at http://localhost:8501..."
echo "💡 Press Ctrl+C in this terminal window to stop the app."
echo "=========================================================="
echo ""

# 4. Run Streamlit
python3 -m streamlit run app.py --server.headless=false
