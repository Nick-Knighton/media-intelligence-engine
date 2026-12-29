"""Run through Streamlit. Only the restricted worker opens original footage."""
import base64
import json
from fractions import Fraction
from html import escape
from pathlib import PureWindowsPath
import sqlite3
import time
from media_engine import refresh, editing, selection, management, panel, retrieval, reframe, studio

import streamlit as st

from media_engine import library, catalog, details, intelligence, project_ui
from media_engine.details import date

st.set_page_config(page_title="Media Intelligence · Library", page_icon="🎞️", layout="wide")
st.html("""
<style>
.stMainBlockContainer {max-width:1580px;padding:3.1rem clamp(1rem,3vw,4rem)}
[data-testid="stMetricValue"] {font-size:clamp(20px,2.5vw,32px)}
[class*="st-key-places_"] {padding-left:1.35rem;border-left:1px solid #425363;margin-left:.55rem}
.eyebrow {color:#73dfbd;letter-spacing:.16em;font:600 12px monospace}
[data-testid="stSidebarHeader"] {display:flex;align-items:center;justify-content:flex-end;position:relative;
    padding:0;min-height:3.2rem;height:auto}
[data-testid="stSidebarHeader"] button {margin-right:-8px}
[data-testid="stSidebarHeader"]::before {content:"MEDIA INTELLIGENCE";color:#73dfbd;
    position:absolute;left:50%;transform:translateX(-50%);white-space:nowrap;pointer-events:none;
    font:600 12px monospace;letter-spacing:.13em}
[data-testid="stSidebarUserContent"] {padding-top:0!important}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {gap:.55rem}
[data-testid="stSidebar"] .st-key-db_info [data-testid="stVerticalBlock"] {gap:.15rem}
.filter-title {border-top:1px solid #35404d;padding-top:.65rem;margin-top:.2rem;font-weight:700;font-size:1.15rem}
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


@st.dialog("Media details", width="large",on_dismiss="rerun")
def inspect(a,chosen=None):
    timing = f"{duration(a['duration_us'])} · {fps(a)}" if a["kind"] == "Video" else "Still image"
    details.summary(a,filename(a),resolution(a),timing,size(a["size_bytes"]),
                    geography(a["locations"][0]),preview(a),work,chosen,assets)
    project_ui.media_actions(a,chosen)
    panel.personal(work,a,assets)
    if catalog.current(a):
        details.review(work,a)
    frames=library.sample_list(work,a["visual"]["sample_id"]) if a.get("visual") else []
    if a.get("portrait"):
        studio.framing(work,library_index,a,frames,chosen)
    sections=[name for name,available in [
        ("Shot notes",a.get("edit")),("Frames",frames),("Quality & timing",a.get("edit")),
        ("Transcript",a.get("speech",{}).get("talking_head")),
        ("Wildlife",a.get("field")),("Motion",a.get("motion"))] if available]
    if sections:
        with st.expander("Shot analysis and samples",expanded=chosen is not None):
            tabs=dict(zip(sections,st.tabs(sections)))
            if a.get("edit"):
                with tabs["Shot notes"]:
                    selection.highlight(a,chosen)
                selection.analysis(a,tabs)
            if frames:
                with tabs["Frames"]:
                    for i,frame in enumerate(frames):
                        if i%3 == 0:
                            cols = st.columns(3)
                        cols[i%3].image(frame["jpeg"],width="stretch",
                            caption=f"{timestamp(frame['timestamp_us'])} · {frame['reason']}")
            panel.extras(work,a,tabs)
    details.metadata(a,geography,show_shots)


def animal_choices(a):
    tags = set(catalog.animals(a))
    tags.update(a.get("personal",{}).get("species",[]))
    if any("gorilla" in tag.split() for tag in tags):
        tags.add("gorilla")
    return tags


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
    animals = ", ".join(v.capitalize() for v in catalog.animals(a))
    if not animals:
        animals = "None detected" if catalog.current(a) else "Not analyzed"
    cameras = a["locations"][0]["camera"]
    places = geography(a["locations"][0])
    description = catalog.current(a).get("description")
    badge = " · Talking head" if a.get("speech",{}).get("talking_head") else ""
    if a.get("personal",{}).get("favorite"):
        badge += " · ★"
    if a.get("photo") and catalog.rating(a):
        badge+=f" · {catalog.rating(a)}★ {catalog.rating_source(a)}"
    review_line = (f'<div class="desc"><b style="color:#73dfbd">{escape(details.status(a))}</b>'
                   f' · {escape(description)}</div>' if description else "")
    with st.container(border=True):
        st.html(f"""<div class="clip">{picture}<span class="stamp">{stamp}</span></div>
            <div class="name">{escape(filename(a))}{badge}</div>
            {details.species_line(a)}
            <div class="desc">{escape(cameras)} &nbsp; · &nbsp; {escape(places)}</div>
            <div class="desc">{a['orientation']} &nbsp; · &nbsp; {resolution(a)}{label}</div>
            <div class="desc"><b style="color:#87deff">Animal:</b> {escape(animals)}</div>
            {studio.badge(a)}{review_line}""")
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
        st.caption(f"{run['frame_count']:,} frames · {date(run['created_at'],True)}")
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
        f"#{r['id']}  ·  {date(r['started_at'],True)}  ·  {r['scan_mode']}  ·  {r['status']}")
    st.text(run["source_root"])
    results = run["results"]
    if st.checkbox("Changes and errors only"):
        results = [r for r in results if r["result"] not in
                   {"indexed", "unchanged", "duplicate", "unsupported", "skipped_link"}]
    if results:
        st.dataframe([dict(r,processed_at=date(r["processed_at"],True)) if "processed_at" in r else r for r in results], hide_index=True, width="stretch")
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


def filtered(subset):
    with st.sidebar:
        st.html('<div class="filter-title">Filters</div>')
        locations = [loc for a in subset for loc in a["locations"]]
        cameras = st.multiselect("Camera", sorted({l["camera"] for l in locations}))
        selected = location_filter(locations, section)
        orientations = st.multiselect("Orientation", sorted({"Horizontal", "Vertical"} |
                                                            {a["orientation"] for a in subset}))
        animals = st.multiselect("Animal",sorted({t for a in subset for t in animal_choices(a)}),
                                 format_func=str.capitalize,placeholder="All animals")
        suitability=st.multiselect("9:16 suitability",reframe.RATINGS,placeholder="Any rating")
        with st.expander("More filters"):
            favorite=st.checkbox("Favorites only")
            talking=st.checkbox("Talking heads only")
            rejected=st.checkbox("Include rejected items") if section!="Shot selection" else False
            collections=sorted({v for a in subset for v in a.get("personal",{}).get("collections",[])})
            collection=st.selectbox("Collection",["",*collections],format_func=lambda v:v or "All collections")
            minimum=st.slider("Minimum rating",0,5,0)
            months=sorted({a["creation_time"][:7].replace(":","-") for a in subset if a.get("creation_time")},reverse=True)
            month=st.selectbox("Recorded month",["",*months],format_func=lambda v:v or "Any month")
    subset=retrieval.filters(subset,favorites=favorite,collection=collection,talking_head=talking,rejected=rejected,suitability=suitability)
    return [a for a in subset if catalog.rating(a)>=minimum
             and (not month or (a.get("creation_time") or "")[:7].replace(":","-")==month)
             and (not animals or animal_choices(a).intersection(animals))
             and (not orientations or a["orientation"] in orientations)
             and any((not cameras or l["camera"] in cameras) and
                     (l["country"], l["subplace"]) in selected
                     for l in a["locations"])]


def browse(duplicates=False,search=False):
    st.title("Duplicate locations" if duplicates else "Search" if search else "Footage library")
    subset = [a for a in assets if not duplicates or len(a["locations"]) > 1]
    if duplicates:
        st.caption("Identical SHA-256 at multiple recorded paths. Offline copies may still be listed.")
    if not subset:
        st.info("No duplicate locations found." if duplicates else "No footage indexed yet.")
        return
    subset = filtered(subset)
    with st.sidebar:
        left, right = st.columns(2)
        video = left.checkbox("Videos", value=True, key="videos")
        photo = right.checkbox("Photos", value=False, key="photos")
        st.divider()
        order = st.selectbox("Sort by", ["Filename", "Longest first", "Largest first", "Recently indexed", "Recorded date", "Top rated"])
    query,example="",None
    if search:
        query = st.text_input("Search",placeholder="Search words or describe a scene · e.g. horizontal gorilla in foliage",
                              key="search_text",label_visibility="collapsed")
        with st.expander("Saved searches & image search"):
            saved=management.read(work,"queries",[])
            if saved:
                chosen=st.selectbox("Saved search",saved)
                def recall():
                    st.session_state.search_text=chosen
                st.button("Use search",on_click=recall)
            if st.button("Save search",disabled=not query.strip() or query in saved):
                management.put(work,"queries",list(dict.fromkeys([query.strip(),*saved])))
                st.rerun()
            example=st.file_uploader("Compare to a local image",type=["jpg","jpeg","png"],
                                     help="Processed in memory. Image search takes priority over text.")
    semantic=bool(query.strip() or example)
    items = [a for a in subset if (video if a["kind"] == "Video" else photo)]
    if semantic:
        try:
            with st.spinner("Searching locally…"):
                items=retrieval.search(work,items,query,example.getvalue() if example else None)
        except (OSError, ValueError, RuntimeError) as exc:
            st.warning(f"Visual search unavailable · {exc}")
            items=[] if example else [a for a in items if library.matches(a,query)]
    if search:
        st.caption("Image matches" if example else "Combined search · Matching words first, then visual matches")
    mapped=[a for a in items if a.get("gps")]
    if mapped:
        with st.expander(f"Recorded GPS · {len(mapped)}"):
            from media_engine import geo
            try:
                st.image(geo.world(mapped),width="stretch",caption="Embedded coordinates · Natural Earth · Offline")
            except OSError:
                st.caption("Install the offline outline for map view.")
            st.dataframe([{"Clip":filename(a),"Latitude":a["gps"][0],"Longitude":a["gps"][1]} for a in mapped],
                         hide_index=True,width="stretch")
    if search:
        details.bulk(work,items,filename)
    first, second, third, fourth = st.columns(4)
    first.metric("Unique items", len(items))
    second.metric("Video · mm:ss", duration(sum(a["duration_us"] or 0 for a in items)))
    third.metric("Unique media", size(sum(a["size_bytes"] for a in items)))
    fourth.metric("Recorded paths", sum(len(a["locations"]) for a in items))
    if semantic:
        order = "Relevance"
    elif order=="Recorded date":
        items.sort(key=lambda a:a.get("creation_time") or "",reverse=True)
    elif order=="Top rated":
        items.sort(key=lambda a:catalog.rating(a),reverse=True)
    elif order != "Filename":
        key = {"Longest first":"duration_us","Largest first":"size_bytes","Recently indexed":"indexed_at"}[order]
        items.sort(key=lambda a:a[key] or 0, reverse=True)
    else:
        items.sort(key=lambda a:filename(a).casefold())
    st.caption(f"{len(items)} of {len(subset)} items  ·  {order}")
    if not items:
        st.info("No matches. Try a different search or clear the filters.")
    page = st.selectbox("Page", range(1, (len(items)+11)//12+1)) if len(items)>12 else 1
    for i, a in enumerate(items[(page-1)*12:page*12]):
        if i % 3 == 0:
            columns = st.columns(3)
        with columns[i % 3]:
            card(a)


def refresh_panel(work,runs):
    engine = refresh.engine
    enabled = bool(management.roots(library_index))
    active = engine.state.running
    if st.button("Refresh footage" if section in ("Creative assets","Projects") else "Refresh index",width="stretch",disabled=active):
        if enabled:
            engine.start(library_index)
            st.rerun()
    if not enabled:
        st.caption("Reload only · Configure a refresh source to scan.")

    @st.fragment(run_every=1 if active else None)
    def progress():
        state = engine.state
        if active != state.running or (not active and state.generation != snapshot_generation):
            st.rerun()
        if state.running:
            elapsed = int(time.monotonic()-state.started)
            st.progress(state.progress,text=f"{state.label} · {elapsed//60}:{elapsed%60:02d}")
            if engine.eta and not engine.action:
                st.caption(engine.eta)
            if engine.work and engine.action!="cancel":
                left,right=st.columns(2)
                if left.button("Resume" if engine.action=="pause" else "Pause"):
                    engine.control("" if engine.action=="pause" else "pause")
                    st.rerun()
                if right.button("Cancel"):
                    engine.control("cancel")
                    st.rerun()
            if engine.action:
                st.caption("Pausing between items" if engine.action=="pause" else "Stopping after current item")
        elif state.error:
            st.error(f"Stopped at {state.label}")
            st.text(state.error)
            if "Tagging video" in state.label or "Writing shot notes" in state.label:
                st.caption("Check the local model service (serve_vision.py), then retry. Cached work is kept.")
        elif state.progress:
            st.progress(1.0,text=state.label)
    progress()
    with st.container(key="db_info"):
        st.markdown("**Database**")
        st.text(f"{entries[library_index].get('name') or work.name} / media.db")
        if runs:
            run = runs[0]
            st.text(date(run.get("completed_at") or run["started_at"],True))


snapshot_generation = refresh.engine.state.generation
try:
    entries=management.registry()
    if "open_library" in st.session_state:
        st.session_state.library_choice=st.session_state.pop("open_library")
        st.session_state.navigation="Library"
    library_index=st.sidebar.selectbox("Media library",range(len(entries)),key="library_choice",format_func=lambda i:
        entries[i].get("name") or PureWindowsPath(entries[i]["workspace"]).name,
        disabled=refresh.engine.state.running) if len(entries)>1 else 0
    work = library.workspace(library_index) if library_index else library.workspace()
    assets, runs = library.snapshot(work)
    catalog.attach(work,assets)
    editing.attach(work,assets)
    reframe.attach(work,assets)
except (OSError, ValueError, sqlite3.Error) as exc:
    st.error(f"Cannot read the local index. Check config.toml and run a scan first. {exc}")
    st.stop()

with st.sidebar:
    section=st.radio("View",["Library","Search","Creative assets","Projects","Scan history","Settings"],
                     key="navigation",label_visibility="collapsed")
    refresh_panel(work,runs)
st.html('<div class="eyebrow">LOCAL ARCHIVE &nbsp; / &nbsp; V5.0</div>')
if section in ("Projects","Creative assets","Settings"):
    try:
        project_ui.page(section,work,library_index,assets,inspect)
    except (OSError,ValueError,sqlite3.Error,RuntimeError,KeyError) as exc:
        st.error(f"Could not open or update this workspace. {exc}")
elif section=="Scan history":
    if st.toggle("Processing and settings"):
        try:
            panel.manage(work,library_index,assets)
        except (OSError,ValueError,sqlite3.Error,RuntimeError) as exc:
            st.error(str(exc))
    else:
        history()
elif section=="Search":
    tool=st.selectbox("Search mode",["All media","Project catalog","Shot selection","Scenes","Duplicates"],
                      label_visibility="collapsed")
    if tool=="Project catalog":
        studio.projects(work,filtered(assets),inspect,filename)
    elif tool=="Shot selection":
        st.title("Shot selection")
        selection.show(work,filtered([a for a in assets if a["kind"]=="Video"]),filename,inspect)
    elif tool=="Scenes":
        scene_browser()
    else:
        browse(tool=="Duplicates",True)
else:
    browse()
