"""Run through Streamlit. No source media access or indexing controls."""
import base64
import json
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
[class*="st-key-places_"] {padding-left:1.35rem;border-left:1px solid #425363;margin-left:.55rem}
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


def geography(loc):
    if loc["country"] == "Unknown":
        return loc["place"]
    return " › ".join(filter(None, [loc["country"], loc["subplace"]]))


def filename(a):
    return PureWindowsPath(a["locations"][0]["absolute_path"]).name


def size(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def preview(a):
    try:
        return library.thumbnail(work, a["sha256"])
    except (ValueError, OSError):
        return None


@st.dialog("Media details", width="large")
def inspect(a):
    st.text(filename(a))
    left, right = st.columns(2)
    image = preview(a)
    if image:
        left.image(image, width="stretch")
    else:
        left.info("No cached preview")
    right.metric(a["kind"], a["orientation"])
    timing = f"{duration(a['duration_us'])}  ·  {fps(a)}" if a["kind"] == "Video" else "Still image"
    right.text(f"{resolution(a)}  ·  {timing}\n{size(a['size_bytes'])}\n"
               f"Recorded: {a['creation_time'] or 'Unknown'}\nIndexed (UTC): {a['indexed_at']}")
    if a.get("visual"):
        show_visual(a)
    if a["kind"] == "Video":
        with st.expander("Detected scenes"):
            show_shots(a)
    st.subheader("Last known file location")
    st.caption("Paths are dated observations. They can be viewed while a drive is offline.")
    if a.get("correction"):
        st.caption(f"Labels updated (UTC) · {a['correction']['updated_at']}")
    for loc in a["locations"]:
        st.text(f"Camera: {loc['camera']} ({loc['camera_source']})  ·  Location: {geography(loc)} ({loc.get('place_source','Folder')})")
        if loc.get("status") == "not_seen":
            st.warning("Not found during the last complete scan of this folder.")
        if loc.get("embedded_camera") and loc["embedded_camera"] != loc["camera"]:
            st.text(f"Camera in source metadata: {loc['embedded_camera']}")
        st.code(loc["absolute_path"], language=None)
        st.text(f"Folder hint: {loc['folder_hint']}  ·  Last seen (UTC): {loc['last_seen_at']}")
    if a.get("history"):
        with st.expander("File location history · UTC"):
            st.dataframe([{"Path": h["observed_path"], "First seen": h["first_seen"],
                           "Last seen": h["last_seen"]} for h in a["history"]],
                         hide_index=True, width="stretch")
    st.subheader("Streams")
    st.dataframe([{k:v for k,v in s.items() if k != "asset_id"} for s in a["streams"]],
                 hide_index=True, width="stretch")
    st.caption("SHA-256")
    st.code(a["sha256"], language=None)
    st.text(a["ffprobe_version"])
    with st.expander("Correct camera or filming location"):
        st.caption("From the project folder, run the local editor. Paste the hash above or a recorded path. Refresh the index after saving.")
        st.code("python -B edit_labels.py", language="powershell")


def show_visual(item):
    info = item["visual"]
    result = info["result"]
    if result:
        profile = json.loads(info["profile"])
        st.subheader("Suggested tags")
        st.caption(f"{profile['model']} · Local · {info['elapsed_ms']/1000:.1f} seconds · Unreviewed")
        st.text(result["description"])
        for key in ("animals", "subjects", "actions", "environment", "categories"):
            if result[key]:
                st.text(f"{key.title()} · " + ", ".join(result[key]))
    frames = library.sample_list(work, info["sample_id"])
    with st.expander(f"Sampled frames · {len(frames)}", expanded=True):
        for i, frame in enumerate(frames):
            if i % 3 == 0:
                cols = st.columns(3)
            cols[i%3].image(frame["jpeg"], width="stretch",
                            caption=f"{timestamp(frame['timestamp_us'])} · {frame['reason']}")


def card(a):
    image = preview(a)
    picture = "Preview pending"
    if image:
        encoded = base64.b64encode(image).decode()
        picture = f'<img alt="Clip preview" src="data:image/jpeg;base64,{encoded}">'
    stamp = duration(a["duration_us"]) if a["kind"] == "Video" else "Photo"
    label = ""
    count = a.get("detection", {}).get("shots")
    if count:
        label = f" · {count} scene" + ("s" if count != 1 else "")
    cameras = a["locations"][0]["camera"]
    places = geography(a["locations"][0])
    with st.container(border=True):
        st.html(f"""<div class="clip">{picture}<span class="stamp">{stamp}</span></div>
            <div class="name">{escape(filename(a))}</div>
            <div class="desc">{escape(cameras)} &nbsp; · &nbsp; {escape(places)}</div>
            <div class="desc">{a['orientation']} &nbsp; · &nbsp; {resolution(a)}</div>
            <div class="desc">Last seen · {escape(a['locations'][0]['last_seen_at'][:10])}{label}</div>""")
        description = a.get("visual", {}).get("result", {}).get("description")
        if description:
            st.html(f'<div class="desc"><b style="color:#73dfbd">AI suggestion</b> · {escape(description)}</div>')
        if st.button("Inspect details", key=f"clip_{a['id']}", width="stretch"):
            inspect(a)


def timestamp(us):
    seconds, ms = divmod(round(us / 1000), 1000)
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes:02}:{seconds:02}.{ms:03}"


def show_shots(item):
    run = item.get("detection")
    if not run:
        st.info("This video has not been analyzed yet.")
        return
    if run["status"] != "complete":
        st.error("Scene detection failed")
        st.text(run["error_message"])
        return
    shots = library.shot_list(work, run["id"])
    if len(shots) == 1:
        st.caption("One continuous shot · No internal cuts detected")
    if sum(s["stream_type"] == "video" for s in item["streams"]) > 1:
        st.caption("First video stream only. Multi-lens footage has not been stitched.")
    for index, shot in enumerate(shots):
        if index % 3 == 0:
            columns = st.columns(3)
        with columns[index % 3]:
            st.image(shot["preview"], width="stretch")
            st.markdown(f"**Scene {index+1:02}** · {duration(shot['end_us']-shot['start_us'])}")
            st.caption(f"{timestamp(shot['start_us'])} – {timestamp(shot['end_us'])}")
    with st.expander("Timestamps and detector settings"):
        st.dataframe([{"Scene": i+1, "Start": timestamp(s["start_us"]),
                       "End": timestamp(s["end_us"]), "Start frame": s["start_frame"]}
                      for i,s in enumerate(shots)], hide_index=True, width="stretch")
        st.caption(f"{run['frame_count']:,} frames · {run['created_at']} UTC")
        st.json(json.loads(run["profile"]), expanded=False)


def scene_browser():
    st.title("Scene detection")
    st.caption("Each scene starts at the beginning of a clip or a detected visual cut.")
    videos = [a for a in assets if a["kind"] == "Video"]
    complete = [a for a in videos if a.get("detection", {}).get("status") == "complete"]
    failed = [a for a in videos if a.get("detection", {}).get("status") == "failed"]
    total = sum(a["detection"]["shots"] for a in complete)
    left, mid, right = st.columns(3)
    left.metric("Videos analyzed", f"{len(complete)} / {len(videos)}")
    mid.metric("Scenes", total)
    right.metric("Internal cuts", total - len(complete))
    if failed:
        with st.expander(f"Failed videos · {len(failed)}"):
            for a in failed:
                st.text(filename(a) + " · " + a["detection"]["error_message"])
    if len(complete) + len(failed) < len(videos):
        st.caption("Refresh index to see newly processed videos.")
    if not complete:
        st.info("No scene results yet.")
        return
    complete.sort(key=lambda a: (-a["detection"]["shots"], filename(a)))
    multiple = st.checkbox("Only videos with internal cuts")
    choices = [a for a in complete if not multiple or a["detection"]["shots"] > 1]
    if not choices:
        st.info("No internal cuts detected in the analyzed clips.")
        return
    def option(a):
        loc = a["locations"][0]
        return f"{filename(a)}  ·  {geography(loc)}  ·  {loc['camera']}  ·  {a['detection']['shots']} shot(s)  ·  #{a['id']}"
    current = st.selectbox("Video", choices, format_func=option)
    st.text(current["locations"][0]["absolute_path"])
    show_shots(current)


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


def toggle_country(parent, children):
    for key in children:
        st.session_state[key] = st.session_state[parent]


def sync_country(parent, children):
    st.session_state[parent] = all(st.session_state[k] for k in children)


def location_filter(locations, section):
    tree = {}
    for loc in locations:
        tree.setdefault(loc["country"], set()).add(loc["subplace"])
    selected = set()
    st.markdown("**Location**")
    for index, country in enumerate(sorted(tree, key=str.casefold)):
        places = sorted(tree[country], key=lambda p: (not p, p.casefold()))
        parent = repr((section, country))
        keys = {p: repr((section, country, p)) for p in places}
        children = list(keys.values()) if places != [""] else []
        checked = st.checkbox(country, value=True, key=parent,
                              on_change=toggle_country, args=(parent, children))
        if not children:
            if checked:
                selected.add((country, ""))
            continue
        with st.container(key=f"places_{index}", gap="small"):
            for place, key in keys.items():
                if st.checkbox(place or "Unspecified", value=True, key=key,
                               on_change=sync_country, args=(parent, children)):
                    selected.add((country, place))
    return selected


def browse(duplicates):
    st.title("Duplicate locations" if duplicates else "Footage library")
    subset = [a for a in assets if not duplicates or len(a["locations"]) > 1]
    if duplicates:
        st.caption("Identical SHA-256 at multiple recorded paths. Offline copies may still be listed.")
    if not subset:
        st.info("No duplicate locations found." if duplicates else "No footage indexed yet.")
        return
    with st.sidebar:
        st.divider()
        st.subheader("Filters")
        locations = [loc for a in subset for loc in a["locations"]]
        cameras = st.multiselect("Camera", sorted({l["camera"] for l in locations}))
        selected = location_filter(locations, duplicates)
        orientations = st.multiselect("Orientation", sorted({"Horizontal", "Vertical"} |
                                                            {a["orientation"] for a in subset}))
        left, right = st.columns(2)
        video = left.checkbox("Videos", value=True, key="videos")
        photo = right.checkbox("Photos", value=False, key="photos")
        st.divider()
        order = st.selectbox("Sort by", ["Filename", "Longest first", "Largest first", "Recently indexed"])
    query = st.text_input("Search", placeholder="Search subjects, actions, tags, filenames or locations",
                          label_visibility="collapsed")
    items = [a for a in subset if (video if a["kind"] == "Video" else photo)
             and (not orientations or a["orientation"] in orientations)
             and any((not cameras or l["camera"] in cameras) and
                     (l["country"], l["subplace"]) in selected
                     for l in a["locations"]) and library.matches(a, query)]
    first, second, third, fourth = st.columns(4)
    first.metric("Unique items", len(items))
    second.metric("Video · mm:ss", duration(sum(a["duration_us"] or 0 for a in items)))
    third.metric("Unique media", size(sum(a["size_bytes"] for a in items)))
    fourth.metric("Recorded paths", sum(len(a["locations"]) for a in items))
    if order != "Filename":
        key = {"Longest first":"duration_us","Largest first":"size_bytes","Recently indexed":"indexed_at"}[order]
        items.sort(key=lambda a:a[key] or 0, reverse=True)
    else:
        items.sort(key=lambda a:filename(a).casefold())
    st.caption(f"{len(items)} of {len(subset)} items  ·  {order}")
    if not items:
        st.info("Select a country or place." if not selected else "No matches. Try a different search or clear the filters.")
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
    section = st.radio("View", ["Library", "Scenes", "Duplicates", "Scan history"], label_visibility="collapsed")
    st.button("Refresh index", width="stretch")
    st.caption("Local index · Read only")
    if runs:
        st.caption(f"Last scan (UTC) · {runs[0]['started_at']}")
st.html('<div class="eyebrow">LOCAL ARCHIVE &nbsp; / &nbsp; V2.2 · PILOT</div>')
if section == "Scenes":
    scene_browser()
elif section == "Scan history":
    history()
else:
    browse(section == "Duplicates")
