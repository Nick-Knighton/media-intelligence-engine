"""The editor's shortlist, separate from the everyday footage grid."""
from html import escape
import json
import streamlit as st
from . import editing, library


def timecode(us):
    mins,ms = divmod(round(us/1000),60000)
    return f"{mins:02}:{ms/1000:06.3f}"


def span(m):
    return f"{timecode(m['start_us'])} – {timecode(m['end_us'])}"


def highlight(a,chosen=None):
    report = a["edit"]
    notes = report["notes"]
    moment = chosen or report["moments"][0]
    st.html(f"""<div style="background:#73dfbd0d;border-left:3px solid #73dfbd;
        padding:12px 16px;border-radius:5px;line-height:1.65">
        <div class="eyebrow">SUGGESTED RANGE &nbsp; · &nbsp; {span(moment)}</div>
        <b>{escape(moment['action'])}</b> &nbsp; · &nbsp; {escape(notes['shot'])}</div>""")
    if moment["warnings"]:
        st.caption("Check before cutting · "+" · ".join(moment["warnings"]))
    if moment["end_us"]>30000000:
        st.caption("This range extends beyond the silent preview. See Sampled frames.")


def analysis(a):
    report = a["edit"]
    notes = report["notes"]
    with st.expander("Shot notes & framing"):
        st.text(notes["description"])
        for title,keys in [("Composition",("shot","angle","framing")),("Camera",("movement",)),
                           ("Setting",("environment","lighting")),("Mood",("mood","energy")),
                           ("9:16 crop",("vertical_crop",)),("Suggested use",("edit_use",))]:
            st.html(f'<div style="display:grid;grid-template-columns:132px 1fr;gap:4px">'
                    f'<b style="color:#87deff">{title}</b><span>'+
                    escape(" · ".join(notes[k] for k in keys))+"</span></div>")
        st.caption(f"{notes['profile']['model']} · Inferred from sampled frames. Verify motion and crop.")
    with st.expander("Moments & quality"):
        st.caption("Ranges are estimates around sampled actions. Source times use minutes, seconds and milliseconds.")
        st.dataframe([{"Suggested range":span(m),"Observed at":timecode(m["observed_us"]),
                       "Action":m["action"],"Check":", ".join(m["warnings"]) or "—"}
                      for m in sorted(report["moments"],key=lambda m:m["observed_us"])],
                     hide_index=True,width="stretch")
        st.markdown("**Full clip measurements**")
        st.dataframe([report["summary"]],hide_index=True,width="stretch")
        st.caption("Low texture can resemble blur. Moving subjects and camera moves can affect stability. "
                   "The engine measures edge contrast and motion on reduced frames.")


def show(work,items,filename,inspect):
    pool = [a for a in items if a.get("edit")]
    st.caption(f"{len(pool)} of {len(items)} filtered videos analyzed · Suggested ranges use original clip time.")
    if not pool:
        st.info("Clear filters or refresh the index to prepare video analysis.")
        return
    brief = st.text_input("Describe the shot",placeholder="A young gorilla peering through leaves",
                          help="Leave blank to rank by technical quality and visual interest.")
    with st.expander("Selection options"):
        left,right = st.columns(2)
        seconds = left.number_input("Seconds per shot",1,60,4)
        limit = right.number_input("Maximum shots",1,50,6)
        vertical = st.checkbox("Require a usable 9:16 range")
        variety = st.checkbox("Avoid similar takes",value=True)
    try:
        with st.spinner("Comparing moments locally…"):
            picks = editing.shortlist(work,pool,brief,seconds,limit,vertical,variety)
    except (OSError,RuntimeError,ValueError) as exc:
        st.error(f"Unable to rank the shots. {exc}")
        return
    if not picks:
        st.info("No matching ranges. Try fewer seconds, a broader description or fewer filters.")
    else:
        left,right = st.columns([2,1])
        left.markdown(f"**{len(picks)} picks** · {len(picks)*seconds} seconds")
        right.download_button("Save shot list",json.dumps(editing.manifest(picks),indent=2),
                              "shot-list.json","application/json",width="stretch",
                              help="Local JSON with filenames, hashes, source times, review tags and suggested uses.")
        if brief:
            st.caption("Closest matches first · Weak matches omitted. Check the sample before cutting.")
        for idx,(a,m) in enumerate(picks):
            notes = a["edit"]["notes"]
            with st.container(border=True):
                left,right = st.columns([1,2])
                frames = library.sample_list(work,a["visual"]["sample_id"])
                frame = next((f for f in frames if f["timestamp_us"]==m["observed_us"]),None)
                if frame:
                    left.image(frame["jpeg"],width="stretch",caption=f"Sample · {timecode(m['observed_us'])}")
                right.html(f'<div class="eyebrow">{idx+1:02} &nbsp; / &nbsp; {span(m)}</div>'
                           f'<div class="name">{escape(m["action"])}</div>')
                right.text(f"{filename(a)} · {notes['shot']} · {notes['movement']}")
                right.caption(notes["edit_use"])
                if vertical and a.get("portrait"):
                    right.caption("9:16 · "+a["portrait"]["rating"])
                if m["warnings"]:
                    right.caption("Check · "+" · ".join(m["warnings"]))
                if right.button("Inspect range",key="pick_"+str(a["id"])):
                    inspect(a,m)
    with st.expander("Similar takes"):
        st.caption("Grouped by visual similarity across the clip. The suggested take has the strongest "
                   "technical result in its recommended range. Check the action before choosing.")
        groups = [g for g in editing.groups(pool) if len(g)>1]
        if not groups:
            st.caption("No close matches among these videos.")
        for i,group in enumerate(groups):
            st.markdown(f"**Group {i+1}**")
            for j,a in enumerate(group):
                m = a["edit"]["moments"][0]
                left,right = st.columns([3,1])
                left.text(f"{filename(a)} · {span(m)}"+(" · Suggested take" if not j else ""))
                left.caption(m["action"]+" · "+(", ".join(m["warnings"]) or "No quality flags"))
                if right.button("Inspect",key="compare_"+str(a["id"])):
                    inspect(a,m)
