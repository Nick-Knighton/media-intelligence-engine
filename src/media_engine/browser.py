"""Run through Streamlit. No source media access or indexing controls."""
import base64
from fractions import Fraction
from html import escape
from pathlib import PureWindowsPath
import sqlite3

import streamlit as st

from media_engine import library

st.set_page_config(page_title="Media Intelligence · Library", page_icon="🎞️", layout="wide")
st.html("""
<style>
.stMainBlockContainer {max-width:1580px;padding:3.1rem clamp(1rem,3vw,4rem)}
[data-testid="stMetricValue"] {font-size:clamp(20px,2.5vw,32px)}
.eyebrow {color:#73dfbd;letter-spacing:.16em;font:600 12px monospace}
.clip {width:100%;aspect-ratio:1.18;background:#090d11;border-radius:9px;
       display:grid;place-items:center;position:relative;overflow:hidden;color:#a3adbd}
.clip img {position:absolute;width:100%;height:100%;object-fit:contain}
.stamp {position:absolute;right:8px;bottom:8px;padding:3px 6px;
        font:12px monospace;border-radius:4px;background:#090d11e6;color:white}
.name {font-weight:650;font-size:1.03rem;overflow-wrap:anywhere;margin-top:12px}
.desc {font-size:.86rem;color:#adb8c7;margin-top:5px}
</style>""")


def duration(us):
    if us is None:
        return "—"
    minutes, tenths = divmod(round(us / 100000), 600)
    return f"{minutes:02}:{tenths / 10:04.1f}"


def resolution(a):
    v = a.get("video", {})
    return f"{v['width']} × {v['height']}" if v.get("width") else "Unknown"


def fps(a):
    try:
        return f"{float(Fraction(a['video']['avg_frame_rate'])):.2f} fps"
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        return "Unknown fps"


def filename(a):
    return PureWindowsPath(a["locations"][0]["absolute_path"]).name


def size(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def preview(a):
    try:
        return library.thumbnail(work, a["sha256"])
    except (ValueError, OSError):
        return None


@st.dialog("Clip details", width="large")
def inspect(a):
    st.text(filename(a))
    left, right = st.columns(2)
    image = preview(a)
    if image:
        left.image(image, width="stretch")
    else:
        left.info("No cached preview")
    right.metric("Duration", duration(a["duration_us"]))
    right.text(f"{resolution(a)}  ·  {fps(a)}\n{size(a['size_bytes'])}\n"
               f"Recorded: {a['creation_time'] or 'Unknown'}\nIndexed (UTC): {a['indexed_at']}")
    st.subheader("Locations")
    for loc in a["locations"]:
        st.code(loc["absolute_path"], language=None)
        st.text(f"Folder hint: {loc['folder_hint']}  ·  Last seen (UTC): {loc['last_seen_at']}")
    st.subheader("Streams")
    st.dataframe([{k:v for k,v in s.items() if k != "asset_id"} for s in a["streams"]],
                 hide_index=True, width="stretch")
    st.caption("SHA-256")
    st.code(a["sha256"], language=None)
    st.text(a["ffprobe_version"])


def card(a):
    image = preview(a)
    picture = "Preview pending"
    if image:
        encoded = base64.b64encode(image).decode()
        picture = f'<img alt="Clip preview" src="data:image/jpeg;base64,{encoded}">'
    codec = (a.get("video", {}).get("codec_name") or "Unknown").upper()
    with st.container(border=True):
        st.html(f"""<div class="clip">{picture}<span class="stamp">{duration(a['duration_us'])}</span></div>
            <div class="name">{escape(filename(a))}</div>
            <div class="desc">{resolution(a)} &nbsp; · &nbsp; {fps(a)} &nbsp; · &nbsp; {escape(codec)}</div>
            <div class="desc">{size(a['size_bytes'])} &nbsp; · &nbsp; {len(a['locations'])} location{"s" if len(a["locations"]) != 1 else ""}</div>""")
        if st.button("Inspect clip", key=f"clip_{a['id']}", width="stretch"):
            inspect(a)


def history():
    st.title("Scan history")
    st.caption("All timestamps are UTC. Verification scans recalculate each file’s SHA-256.")
    if not runs:
        st.info("No scans yet.")
        return
    run = st.selectbox("Scan", runs, format_func=lambda r:
        f"#{r['id']}  ·  {r['started_at']}  ·  {r['scan_mode']}  ·  {r['status']}")
    st.text(run["source_root"])
    results = run["results"]
    if st.checkbox("Changes and errors only"):
        results = [r for r in results if r["result"] not in
                   {"indexed", "unchanged", "duplicate", "unsupported", "skipped_link"}]
    if results:
        st.dataframe(results, hide_index=True, width="stretch")
    else:
        st.info("No matching results.")


def browse(duplicates):
    st.title("Duplicate locations" if duplicates else "Footage library")
    subset = [a for a in assets if not duplicates or len(a["locations"]) > 1]
    if duplicates:
        st.caption("Identical SHA-256 at multiple recorded paths. Offline copies may still be listed.")
    if not subset:
        st.info("No duplicate locations found." if duplicates else "No footage indexed yet.")
        return
    first, second, third, fourth = st.columns(4)
    first.metric("Unique clips", len(subset))
    second.metric("Duration · mm:ss", duration(sum(a["duration_us"] or 0 for a in subset)))
    third.metric("Unique media", size(sum(a["size_bytes"] for a in subset)))
    fourth.metric("Recorded paths", sum(len(a["locations"]) for a in subset))
    query = st.text_input("Search", placeholder="Search filenames, folders, codecs or hashes",
                          label_visibility="collapsed")
    with st.sidebar:
        st.divider()
        st.subheader("Filters")
        folders = st.multiselect("Folder hints", sorted({l["folder_hint"] for a in subset for l in a["locations"]}))
        dims = st.multiselect("Resolution", sorted({resolution(a) for a in subset}))
        codecs = st.multiselect("Video codec", sorted({a["video"]["codec_name"] for a in subset
                                                       if a.get("video", {}).get("codec_name")}))
        order = st.selectbox("Sort by", ["Filename", "Longest first", "Largest first", "Recently indexed"])
    items = [a for a in subset if library.matches(a, query)
             and (not folders or any(l["folder_hint"] in folders for l in a["locations"]))
             and (not dims or resolution(a) in dims)
             and (not codecs or a.get("video", {}).get("codec_name") in codecs)]
    if order != "Filename":
        key = {"Longest first":"duration_us","Largest first":"size_bytes","Recently indexed":"indexed_at"}[order]
        items.sort(key=lambda a:a[key] or 0, reverse=True)
    else:
        items.sort(key=lambda a:filename(a).casefold())
    st.caption(f"{len(items)} of {len(subset)} clips  ·  {order}")
    if not items:
        st.info("No matches. Try a different search or clear the filters.")
    page = st.selectbox("Page", range(1, (len(items)+11)//12+1)) if len(items)>12 else 1
    for i, a in enumerate(items[(page-1)*12:page*12]):
        if i % 3 == 0:
            columns = st.columns(3)
        with columns[i % 3]:
            card(a)


try:
    work = library.workspace()
    assets, runs = library.snapshot(work)
except (OSError, ValueError, sqlite3.Error) as exc:
    st.error(f"Cannot read the local index. Check config.toml and run a scan first. {exc}")
    st.stop()

with st.sidebar:
    st.html('<div class="eyebrow">MEDIA INTELLIGENCE</div>')
    section = st.radio("View", ["Library", "Duplicates", "Scan history"], label_visibility="collapsed")
    st.button("Refresh index", width="stretch")
    st.caption("Local index · Read only")
    if runs:
        st.caption(f"Last scan (UTC) · {runs[0]['started_at']}")
st.html('<div class="eyebrow">LOCAL ARCHIVE &nbsp; / &nbsp; V1.3</div>')
if section == "Scan history":
    history()
else:
    browse(section == "Duplicates")
