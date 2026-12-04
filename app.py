import html
import os
import re
import subprocess
import urllib.parse
import streamlit as st
import yt_dlp
from yt_dlp.utils import download_range_func, format_bytes

# Folder this script lives in (so "./downloads" works no matter where streamlit is launched from)
APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DOWNLOADS_DIR = os.path.join(APP_DIR, "downloads")

MODE_MP4 = "MP4 video"
MODE_MKV = "MKV video"
MODE_AUDIO = "Audio only"

SAVE_LOCATIONS = {
    "Downloads": os.path.expanduser("~/Downloads"),
    "Desktop": os.path.expanduser("~/Desktop"),
    "Project folder": PROJECT_DOWNLOADS_DIR,
    "Other folder…": None,
}

COOKIE_BROWSERS = ["chrome", "safari", "firefox", "brave", "edge", "arc", "opera", "vivaldi", "chromium"]

AUDIO_FORMATS = {
    "mp3": "MP3",
    "m4a": "M4A (AAC)",
    "opus": "Opus",
    "flac": "FLAC (lossless)",
    "wav": "WAV (lossless)",
    "original": "Original, no conversion",
}

st.set_page_config(
    page_title="ClipStream",
    page_icon="▶",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Colours, font and radius come from .streamlit/config.toml. This only handles layout details.
st.markdown(
    """
    <style>
    .block-container { max-width: 720px; padding-top: 2.5rem; padding-bottom: 4rem; }
    .cs-name { font-size: 1.35rem; font-weight: 650; letter-spacing: -0.01em; line-height: 1.2; }
    .cs-sub { font-size: 0.9rem; opacity: 0.6; margin-top: 2px; }
    .cs-title { font-size: 1rem; font-weight: 600; line-height: 1.35; margin: 0 0 4px 0; }
    .cs-meta { font-size: 0.85rem; opacity: 0.6; font-variant-numeric: tabular-nums; }
    .cs-note { font-size: 0.85rem; opacity: 0.65; margin: -6px 0 10px 0; line-height: 1.45; }
    [data-testid="stImage"] img { border-radius: 6px; }
    [data-testid="stImage"] button { display: none; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------
def clean_youtube_url(raw_url: str) -> str:
    """Strip playlist and mix parameters (list, start_radio, index) while preserving video ID."""
    if not raw_url or not raw_url.strip():
        return raw_url
    try:
        parsed = urllib.parse.urlparse(raw_url.strip())
        query_params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        for param in ["list", "start_radio", "index"]:
            query_params.pop(param, None)
        new_query = urllib.parse.urlencode(query_params, doseq=True)
        return urllib.parse.urlunparse(
            (parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment)
        )
    except Exception:
        return raw_url.strip()


def parse_timestamp(ts_str: str) -> float:
    """Parse MM:SS, HH:MM:SS, or seconds string into total seconds."""
    if not ts_str or not ts_str.strip():
        raise ValueError("Time is empty.")
    try:
        parts = [float(p) for p in ts_str.strip().split(":")]
    except ValueError:
        raise ValueError(f"'{ts_str}' isn't a time. Use MM:SS or HH:MM:SS.")
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    elif len(parts) == 2:
        return parts[0] * 60 + parts[1]
    elif len(parts) == 1:
        return parts[0]
    raise ValueError(f"'{ts_str}' isn't a time. Use MM:SS or HH:MM:SS.")


def format_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def safe_ts_label(ts_str: str) -> str:
    """Turn a user-typed timestamp into a filename-safe label (no ':', '/', '%' etc.)."""
    return re.sub(r"[^0-9.\-]", "-", str(ts_str).strip().replace(":", "-")) or "0"


def base_ydl_opts() -> dict:
    """Options shared by metadata fetch and download (keeps both using the same clients/cookies)."""
    opts = {
        "cachedir": False,
        "nocheckcertificate": True,
        "noplaylist": True,
        "socket_timeout": 15,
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
    if st.session_state.get("use_cookies"):
        # Logged-in YouTube Premium accounts unlock the 256 kbps AAC audio stream (format 141)
        opts["cookiesfrombrowser"] = (st.session_state.get("cookie_browser") or "chrome",)
    return opts


def format_size(size_bytes):
    """Format bytes into short, human-readable size labels."""
    if not size_bytes:
        return ""
    mb = size_bytes / (1024 * 1024)
    if mb >= 1000:
        return f"{mb / 1024:.1f} GB"
    return f"{round(mb)} MB" if mb >= 10 else f"{mb:.1f} MB"


def audio_codec_name(acodec: str) -> str:
    acodec = (acodec or "").lower()
    if acodec.startswith("opus"):
        return "Opus"
    if acodec.startswith("mp4a"):
        return "AAC"
    return acodec.split(".")[0].upper() if acodec else ""


# ---------------------------------------------------------
# Header
# ---------------------------------------------------------
col_brand, col_settings = st.columns([5, 1], vertical_alignment="center")
with col_brand:
    st.markdown(
        '<div class="cs-name">ClipStream</div>'
        '<div class="cs-sub">Save YouTube videos, clips and audio.</div>',
        unsafe_allow_html=True,
    )
with col_settings:
    with st.popover("Settings", width="stretch"):
        st.markdown("**YouTube Premium audio**")
        st.caption(
            "Without Premium, YouTube's best audio is about 130–160 kbps. With Premium, signing in "
            "through your browser unlocks a 256 kbps stream. Fetch the video again after changing this."
        )
        st.checkbox("Use my browser's YouTube login", key="use_cookies")
        st.selectbox("Browser", COOKIE_BROWSERS, key="cookie_browser", format_func=str.capitalize)

st.write("")

# ---------------------------------------------------------
# URL input & metadata fetch
# ---------------------------------------------------------
with st.form("fetch_form", border=False, enter_to_submit=True):
    col_input, col_fetch = st.columns([4, 1], vertical_alignment="bottom")
    with col_input:
        url = st.text_input(
            "YouTube link",
            placeholder="Paste a YouTube link",
            label_visibility="collapsed",
        )
    with col_fetch:
        fetch_btn = st.form_submit_button("Fetch", type="primary", width="stretch")

if fetch_btn and url:
    cleaned_url = clean_youtube_url(url)
    with st.spinner("Looking up the video…"):
        ydl_opts = {**base_ydl_opts(), "quiet": True, "no_warnings": True}
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(cleaned_url, download=False, process=True)
                if info and info.get("_type") == "playlist":
                    entries = [e for e in (info.get("entries") or []) if e]
                    info = entries[0] if entries else None
                if info:
                    st.session_state["info"] = info
                    # Download the exact video that was previewed (playlist URLs resolve to their first entry)
                    st.session_state["url"] = info.get("webpage_url") or cleaned_url
                    st.session_state.pop("last_saved", None)
                else:
                    st.session_state.pop("info", None)
                    st.error("Couldn't find a video at that link.")
        except Exception as e:
            st.session_state.pop("info", None)
            st.error(f"Couldn't load the video. {e}")
elif fetch_btn:
    st.warning("Paste a YouTube link first.")

# ---------------------------------------------------------
# Video preview & download options
# ---------------------------------------------------------
if "info" in st.session_state:
    info = st.session_state["info"]
    duration = info.get("duration") or 0
    # Escape: these go into raw HTML, and titles often contain <, >, & characters
    title = html.escape(info.get("title") or "Untitled video")
    uploader = html.escape(info.get("uploader") or "Unknown channel")
    duration_str = html.escape(info.get("duration_string") or "")
    thumb = info.get("thumbnail", "")

    with st.container(border=True):
        col_t, col_m = st.columns([1, 2.2], vertical_alignment="center")
        with col_t:
            if thumb:
                st.image(thumb)
        with col_m:
            meta = " · ".join(x for x in (uploader, duration_str) if x)
            st.markdown(
                f'<div class="cs-title">{title}</div><div class="cs-meta">{meta}</div>',
                unsafe_allow_html=True,
            )

    # Parse and score video streams
    streams_by_res = {}
    # HLS (m3u8) streams per tier: used for timestamp clips, because YouTube throttles FFmpeg
    # reading the big single-file HTTPS stream (~0.8 MB/s) but serves small HLS segments at full speed.
    hls_by_res = {}
    for f in info.get("formats", []):
        vcodec = f.get("vcodec") or "none"
        if vcodec == "none":
            continue

        w = f.get("width") or 0
        h = f.get("height") or 0
        res_val = min(w, h) if (w > 0 and h > 0) else (h or w or 0)
        format_note = f.get("format_note") or ""

        if not res_val and not format_note:
            continue

        fps = f.get("fps") or 0
        fps_key = 60 if fps and fps > 30 else 30
        tier_key = (res_val, fps_key)

        size = f.get("filesize") or f.get("filesize_approx")
        if not size and f.get("tbr") and duration:
            size = int((f["tbr"] * 1000 / 8) * duration)

        tbr = f.get("tbr") or 0
        proto = f.get("protocol") or ""
        is_https = "https" in proto and "m3u8" not in proto
        is_mp4 = f.get("ext") == "mp4"
        has_known_size = bool(f.get("filesize") or f.get("filesize_approx"))

        score = (50000 if is_https else 0) + (10000 if has_known_size else 0) + (5000 if is_mp4 else 0) + tbr

        if "m3u8" in proto:
            is_avc = vcodec.startswith("avc")
            hls = hls_by_res.setdefault(tier_key, {})
            # "any": highest bitrate (MKV) / "mp4": prefer H.264, which plays everywhere in an MP4
            if tbr > hls.get("any_tbr", -1):
                hls["any"], hls["any_tbr"] = f.get("format_id"), tbr
            mp4_rank = (is_avc, tbr)
            if mp4_rank > hls.get("mp4_rank", (False, -1)):
                hls["mp4"], hls["mp4_rank"] = f.get("format_id"), mp4_rank

        if tier_key not in streams_by_res or score > streams_by_res[tier_key]["score"]:
            streams_by_res[tier_key] = {
                "format_id": f.get("format_id"),
                "res_val": res_val,
                "fps": fps,
                "size": size,
                "score": score,
                "tbr": tbr,
                "format_note": format_note,
            }

    video_options = {}
    for (res_val, fps_key), data in sorted(streams_by_res.items(), key=lambda x: (x[0][0], x[0][1]), reverse=True):
        fps_suffix = f"{int(data['fps'])}" if data["fps"] and data["fps"] > 30 else ""
        res_str = f"{res_val}p{fps_suffix}" if res_val else data["format_note"]
        if res_val >= 4320:
            res_str += " (8K)"
        elif res_val >= 2160:
            res_str += " (4K)"

        size_str = format_size(data["size"])
        label = f"{res_str}  ·  {size_str}" if size_str else res_str
        video_options[label] = (data["format_id"], res_val, data["tbr"], hls_by_res.get((res_val, fps_key), {}))

    if not video_options:
        video_options["Best available"] = ("bestvideo", 9999, 0, {})

    # Parse audio streams
    audio_by_rate = {}
    for f in info.get("formats", []):
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        if acodec == "none" or vcodec != "none":
            continue
        abr = f.get("abr") or f.get("tbr") or 0
        if not abr:
            continue

        rate_key = round(abr)
        size = f.get("filesize") or f.get("filesize_approx")
        if not size and f.get("tbr") and duration:
            size = int((f["tbr"] * 1000 / 8) * duration)

        score = (10000 if size else 0) + abr
        if rate_key not in audio_by_rate or score > audio_by_rate[rate_key]["score"]:
            audio_by_rate[rate_key] = {
                "format_id": f.get("format_id"),
                "abr": abr,
                "size": size,
                "score": score,
                "codec": audio_codec_name(acodec),
            }

    audio_options = {}
    for rate_key, data in sorted(audio_by_rate.items(), key=lambda x: x[1]["abr"], reverse=True):
        size_str = format_size(data["size"])
        name = " ".join(x for x in (f"{round(data['abr'])} kbps", data["codec"]) if x)
        label = f"{name}  ·  {size_str}" if size_str else name
        audio_options[label] = (data["format_id"], data["abr"])

    if not audio_options:
        audio_options["Best available"] = ("bestaudio", 999)

    st.write("")

    # Format
    mode = st.segmented_control(
        "Format",
        [MODE_MP4, MODE_MKV, MODE_AUDIO],
        default=MODE_MP4,
        key="mode",
    ) or MODE_MP4
    is_audio = mode == MODE_AUDIO

    chosen_v_id = chosen_hls_id = chosen_a_id = None
    audio_ext, audio_bitrate = "original", None

    if not is_audio:
        selected_v_label = st.selectbox("Quality", list(video_options.keys()))
        chosen_v = video_options.get(selected_v_label, ("bestvideo", 9999, 0, {}))
        chosen_v_id = chosen_v[0]
        chosen_hls_id = chosen_v[3].get("mp4" if mode == MODE_MP4 else "any")
        if mode == MODE_MKV:
            st.markdown(
                '<div class="cs-note">MKV keeps the original streams untouched. Use MP4 for QuickTime and iPhone.</div>',
                unsafe_allow_html=True,
            )
    else:
        col_a1, col_a2 = st.columns(2)
        with col_a1:
            selected_a_label = st.selectbox("Source", list(audio_options.keys()))
            chosen_a_id = audio_options[selected_a_label][0]
        with col_a2:
            audio_ext = st.selectbox("Save as", list(AUDIO_FORMATS.keys()), format_func=AUDIO_FORMATS.get)

        src_kbps = round(audio_options[selected_a_label][1])
        if audio_ext in ("mp3", "m4a", "opus"):
            audio_bitrate = st.select_slider("Bitrate (kbps)", options=[128, 192, 256, 320], value=320)
            if src_kbps < 900 and audio_bitrate > src_kbps:
                note = (
                    f"The source is {src_kbps} kbps. A higher bitrate keeps all of it, "
                    "but can't add detail that isn't there."
                )
            else:
                note = ""
        elif audio_ext in ("flac", "wav"):
            note = "Lossless, so no quality is lost in conversion. Files are much larger."
        else:
            note = "Saves YouTube's audio file as it is: no conversion, no quality loss."
        if note:
            st.markdown(f'<div class="cs-note">{html.escape(note)}</div>', unsafe_allow_html=True)

    # Trim
    use_clip = st.toggle("Only download part of it")
    start_ts, end_ts = None, None
    if use_clip:
        c1, c2 = st.columns(2)
        start_ts = c1.text_input("Start", value="0:00", help="MM:SS or HH:MM:SS")
        end_ts = c2.text_input("End", value=info.get("duration_string") or "1:00", help="MM:SS or HH:MM:SS")
        notes = []
        try:
            clip_len = parse_timestamp(end_ts) - parse_timestamp(start_ts)
            if clip_len > 0:
                notes.append(f"Clip length {format_duration(clip_len)}.")
        except ValueError:
            pass
        if not is_audio and not chosen_hls_id:
            notes.append("This quality can only be clipped slowly. Pick another quality if it takes too long.")
        if notes:
            st.markdown(f'<div class="cs-note">{" ".join(notes)}</div>', unsafe_allow_html=True)

    # Save location
    home = os.path.expanduser("~")
    save_choice = st.selectbox(
        "Save to",
        list(SAVE_LOCATIONS.keys()),
        key="save_choice",
        format_func=lambda k: f"{k}  ·  {SAVE_LOCATIONS[k].replace(home, '~', 1)}" if SAVE_LOCATIONS[k] else k,
    )
    if SAVE_LOCATIONS[save_choice] is None:
        custom_input = st.text_input(
            "Folder",
            key="custom_save_dir",
            placeholder="~/Movies/YouTube",
            label_visibility="collapsed",
        )
        active_save_dir = os.path.expanduser(custom_input.strip() if custom_input else "~/Downloads")
    else:
        active_save_dir = SAVE_LOCATIONS[save_choice]

    st.write("")
    download_clicked = st.button("Download", type="primary", width="stretch")
    progress_slot = st.empty()
    status_box = st.empty()

    def progress_hook(d):
        bar = st.session_state.get("_bar")
        if bar is None:
            return
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            speed = (d.get("_speed_str") or "").strip()
            if total > 0:
                pct = min(int(downloaded / total * 100), 100)
                eta = (d.get("_eta_str") or "").strip()
                bar.progress(pct, text=f"{pct}%  ·  {speed}  ·  {eta} left")
            elif downloaded:
                # Trimmed clips (FFmpeg downloader) don't report a total size
                bar.progress(0, text=f"{format_bytes(downloaded)}  ·  {speed}")
        elif d.get("status") == "finished":
            bar.progress(100, text="Finishing up…")

    saved_files = []

    if download_clicked:
        target_container = "mp4" if mode == MODE_MP4 else "mkv"

        if not is_audio:
            v_id = chosen_v_id or "bestvideo"
            if target_container == "mp4":
                # Prefer AAC (m4a) audio for MP4: Opus-in-MP4 won't play in QuickTime / iPhone
                fmt_str = f"{v_id}+bestaudio[ext=m4a]/{v_id}+bestaudio/best"
            else:
                fmt_str = f"{v_id}+bestaudio/best"
            if use_clip and chosen_hls_id:
                # Fast clip path: HLS segments download at full speed; fall back to the normal streams
                fmt_str = f"{chosen_hls_id}+bestaudio[protocol^=m3u8]/{chosen_hls_id}+bestaudio/{fmt_str}"
        else:
            fmt_str = f"{chosen_a_id}/bestaudio/best" if chosen_a_id else "bestaudio/best"

        dl_opts = {
            **base_ydl_opts(),
            "format": fmt_str,
            "quiet": True,
            "no_warnings": True,
            "retries": 10,
            "fragment_retries": 10,
            "concurrent_fragment_downloads": 8,  # parallel segments for HLS/DASH streams
            "progress_hooks": [progress_hook],
            "post_hooks": [saved_files.append],  # receives the final file path
            "outtmpl": os.path.join(active_save_dir, "%(title)s [%(id)s].%(ext)s"),
            "postprocessors": [],
        }

        if is_audio:
            extract_pp = {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "best" if audio_ext == "original" else audio_ext,
            }
            if audio_bitrate:
                # Without this, FFmpeg falls back to 128 kbps for MP3/AAC
                extract_pp["preferredquality"] = str(audio_bitrate)
            dl_opts["postprocessors"].append(extract_pp)
        else:
            dl_opts["merge_output_format"] = target_container
            dl_opts["postprocessors"].append(
                {
                    "key": "FFmpegVideoRemuxer",
                    "preferedformat": target_container,
                }
            )

        can_proceed = True
        if use_clip:
            try:
                s_sec = parse_timestamp(start_ts)
                e_sec = parse_timestamp(end_ts)
                if s_sec >= e_sec:
                    status_box.error("The start time has to be before the end time.")
                    can_proceed = False
                else:
                    dl_opts["download_ranges"] = download_range_func(None, [(s_sec, e_sec)])
                    # Video: fast stream-copy (no slow re-encode; cut snaps to nearest keyframe).
                    # Audio-only: exact cuts. Stream-copy would start up to ~10s early on Opus/WebM,
                    # and re-encoding audio is near-instant.
                    dl_opts["force_keyframes_at_cuts"] = is_audio
                    safe_start = safe_ts_label(start_ts)
                    safe_end = safe_ts_label(end_ts)
                    dl_opts["outtmpl"] = os.path.join(active_save_dir, f"%(title)s [{safe_start}_to_{safe_end}].%(ext)s")
            except ValueError as e:
                status_box.error(str(e))
                can_proceed = False

        if can_proceed:
            try:
                os.makedirs(active_save_dir, exist_ok=True)
            except OSError as e:
                status_box.error(f"Can't save to {active_save_dir}: {e}")
                can_proceed = False

        if can_proceed:
            st.session_state["_bar"] = progress_slot.progress(0, text="Starting…")
            try:
                with yt_dlp.YoutubeDL(dl_opts) as ydl:
                    ydl.download([st.session_state["url"]])
                progress_slot.empty()
                st.session_state["last_saved"] = saved_files[-1] if saved_files else active_save_dir
            except Exception as e:
                progress_slot.empty()
                st.session_state.pop("last_saved", None)
                status_box.error(f"Download failed. {e}")
            finally:
                st.session_state.pop("_bar", None)

    last_saved = st.session_state.get("last_saved")
    if last_saved:
        with status_box.container(border=True):
            col_s1, col_s2 = st.columns([4, 1.3], vertical_alignment="center")
            col_s1.markdown(
                f'<div class="cs-title">Saved</div>'
                f'<div class="cs-meta">{html.escape(os.path.basename(last_saved) or last_saved)}</div>',
                unsafe_allow_html=True,
            )
            if col_s2.button("Show in Finder", width="stretch"):
                target = last_saved if os.path.exists(last_saved) else os.path.dirname(last_saved)
                subprocess.run(["open", "-R", target] if os.path.isfile(target) else ["open", target], check=False)
