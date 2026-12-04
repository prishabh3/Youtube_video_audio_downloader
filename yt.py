import os
import re
import sys
import yt_dlp
from yt_dlp.utils import download_range_func

USAGE = """Usage:
  python3 yt.py URL [START END] [--mkv | --mp4] [--out DIR]

Examples:
  python3 yt.py "https://youtu.be/..."
  python3 yt.py "https://youtu.be/..." --out ~/Downloads
  python3 yt.py "https://youtu.be/..." --mkv -o ~/Desktop
  python3 yt.py "https://youtu.be/..." 00:10 01:00 --out ~/Downloads"""


def parse_ts(t: str) -> float:
    """Parse SS, MM:SS or HH:MM:SS into seconds."""
    pts = [float(x) for x in t.strip().split(":")]
    if len(pts) == 3:
        return pts[0] * 3600 + pts[1] * 60 + pts[2]
    if len(pts) == 2:
        return pts[0] * 60 + pts[1]
    if len(pts) == 1:
        return pts[0]
    raise ValueError(f"Invalid timestamp: '{t}' (expected MM:SS or HH:MM:SS)")


def safe_ts_label(t: str) -> str:
    """Filename-safe version of a timestamp (no ':', '/', '%' ...)."""
    return re.sub(r"[^0-9.\-]", "-", t.strip().replace(":", "-")) or "0"


def main() -> int:
    raw_args = sys.argv[1:]
    container = "mp4"  # Default universal container
    out_dir = os.path.expanduser("~/Downloads")

    clean_args = []
    i = 0
    while i < len(raw_args):
        arg = raw_args[i]
        low = arg.lower()
        if low in ("-h", "--help"):
            print(USAGE)
            return 0
        if low in ("--mkv", "-mkv"):
            container = "mkv"
        elif low in ("--mp4", "-mp4"):
            container = "mp4"
        elif low in ("--out", "-o", "--output"):
            if i + 1 >= len(raw_args):
                print(f"❌ {arg} needs a folder path.\n\n{USAGE}")
                return 2
            i += 1
            out_dir = os.path.expanduser(raw_args[i])
        else:
            clean_args.append(arg)
        i += 1

    if len(clean_args) not in (1, 3):
        print(f"❌ Expected a URL, optionally followed by START and END.\n\n{USAGE}")
        return 2

    url = clean_args[0]
    os.makedirs(out_dir, exist_ok=True)

    v_fmt = "bestvideo+bestaudio[ext=m4a]/bestvideo+bestaudio/best" if container == "mp4" else "bestvideo+bestaudio/best"
    ydl_opts = {
        "format": v_fmt,
        "merge_output_format": container,
        "noplaylist": True,
        "socket_timeout": 15,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 8,
        "outtmpl": os.path.join(out_dir, "%(title)s [%(id)s].%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegVideoRemuxer",
                "preferedformat": container,  # (sic) yt-dlp's spelling
            }
        ],
        "nocheckcertificate": True,
        "cachedir": False,
        "js_runtimes": {
            "deno": {},
            "node": {},
        },
        "extractor_args": {
            "youtube": {
                "player_client": ["default", "android_vr", "web_safari"],
            }
        },
    }

    if container == "mp4":
        # Same resolution, but prefer H.264 + AAC so the MP4 plays in QuickTime / iPhone / everywhere
        ydl_opts["format_sort"] = ["res", "fps", "vcodec:h264", "acodec:aac"]

    if len(clean_args) == 3:
        start_time, end_time = clean_args[1], clean_args[2]
        try:
            s_sec, e_sec = parse_ts(start_time), parse_ts(end_time)
        except ValueError as e:
            print(f"❌ {e}")
            return 2
        if s_sec >= e_sec:
            print(f"❌ Start ({start_time}) must be before End ({end_time}).")
            return 2
        # Fast clip path: YouTube throttles FFmpeg on the single-file streams (~0.8 MB/s),
        # but small HLS segments download at full speed. Fall back to normal streams if absent.
        ydl_opts["format"] = f"bestvideo[protocol^=m3u8]+bestaudio[protocol^=m3u8]/{v_fmt}"
        ydl_opts["download_ranges"] = download_range_func(None, [(s_sec, e_sec)])
        # Fast Stream-Copy: prevents slow CPU re-encoding
        ydl_opts["force_keyframes_at_cuts"] = False
        ydl_opts["outtmpl"] = os.path.join(
            out_dir, f"%(title)s [{safe_ts_label(start_time)}_to_{safe_ts_label(end_time)}].%(ext)s"
        )
        print(f"✂️ Clipping from {start_time} to {end_time} using fast stream-copy...")

    print(f"⬇️ Downloading to {out_dir} as {container.upper()}...")
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except yt_dlp.utils.DownloadError as e:
        print(f"❌ Download failed: {e}")
        return 1
    print("✅ Done!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
