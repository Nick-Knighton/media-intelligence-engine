"""Project and creative asset views, isolated from the everyday footage grid."""
import json
from pathlib import Path
import streamlit as st
from . import projects as p, creative, library, management, panel, refresh, selection


def media_actions(a,chosen):
    left,right=st.columns(2)
    if left.button("Reveal in Explorer",width="stretch"):
        try:
            p.reveal(a["locations"][0]["absolute_path"])
        except (OSError,ValueError):
            st.warning("Reconnect the drive or refresh the index to locate this file.")
    pid=st.session_state.get("active_project")
    current=p.directory().get(pid) if pid else None
    if current and not current["archived"]:
        right.caption("Project · "+current["name"])
        if right.button("Add range to project" if chosen else "Add to project",width="stretch"):
            try:
                data=p.select(p.load(pid),a,chosen)
                st.success("Saved to "+data["name"])
            except (OSError,ValueError) as exc:
                st.error(str(exc))


def page(section,work,index,assets,inspect):
    if section=="Settings":
        tab=st.segmented_control("Settings",["Libraries","Processing","Master style guide"],default="Libraries")
        if tab=="Processing":
            panel.manage(work,index,assets)
        elif tab=="Master style guide":
            st.title("Master style guide")
            st.caption("This Markdown file is tracked in Git. Keep private notes in the project brief.")
            if st.button("Reveal style guide"):
                p.reveal(p.GUIDE)
            original=p.style()
            st.markdown(original)
            with st.expander("Edit master preferences"):
                with st.form("master_preferences"):
                    updated=st.text_area("Public style guide",original,height=420)
                    st.caption("Only add reusable preferences. Existing projects retain their snapshots.")
                    if st.form_submit_button("Save guide in Git folder"):
                        p.save_style(original,updated)
                        st.rerun()
        else:
            st.title("Media libraries")
            st.caption("Choose the active library in the sidebar. Projects share these indexes.")
            for i,entry in enumerate(management.registry()):
                with st.container(border=True):
                    st.subheader(entry.get("name") or Path(entry["workspace"]).name)
                    st.text(entry["workspace"])
                    st.caption("Active" if i==index else "Registered")
            with st.expander("Create a new media library"):
                panel.create()
        return
    if section=="Creative assets":
        st.title("Creative assets")
        st.caption("Shared graphics, animations and reference videos. Approval is always manual.")
        if not p.shared_workspace().exists():
            if st.button("Prepare creative library"):
                p.setup()
                st.rerun()
            return
        media(p.SHARED)
        return
    st.title("Projects")
    active=refresh.engine.state.running
    rows=p.directory()
    with st.expander("New project",expanded=not rows):
        name=st.text_input("Project name",max_chars=80)
        kind=st.selectbox("Format",["Short form","Long form"])
        short=kind=="Short form"
        with st.form("project_creation"):
            brief=st.text_area("Creative brief",placeholder="What should this video communicate?")
            left,right=st.columns(2)
            seconds=left.number_input("Target seconds",1,86400,30 if short else 600)
            aspect=right.selectbox("Aspect ratio",["9:16","16:9","1:1","4:5"],index=0 if short else 1)
            if st.form_submit_button("Create project",type="primary",disabled=active):
                data=p.create(name,kind,brief,seconds,aspect)
                st.session_state.active_project=data["id"]
                st.session_state.pop("project_picker",None)
                st.rerun()
    with st.expander("Reconnect a moved project"):
        path=st.text_input("Project folder",placeholder="Full path to the folder containing project.json")
        if st.button("Reconnect",disabled=active):
            st.session_state.active_project=p.reopen(path)
            st.session_state.pop("project_picker",None)
            st.rerun()
    if not rows:
        st.caption("Projects are created under "+str(p.locations()[0]))
        return
    archived=st.checkbox("Show archived projects")
    ids=sorted((k for k,v in rows.items() if archived or not v["archived"]),
               key=lambda k:rows[k]["updated"],reverse=True)
    if not ids:
        return
    current=st.session_state.get("active_project")
    pid=st.selectbox("Recent projects",ids,format_func=lambda k:rows[k]["name"]+" · "+rows[k]["kind"],
                     index=ids.index(current) if current in ids else 0,key="project_picker",disabled=active)
    data=p.load(pid)
    st.session_state.active_project=pid
    folder=p.folder_for(pid)
    st.caption(f"{data['aspect']}  ·  {data['seconds']} seconds  ·  {folder}")
    if st.button("Reveal project in Explorer"):
        p.reveal(folder/"project.json")
    mode=st.segmented_control("Workspace",["Brief","References","Footage","Shared assets","Handoff"],
                              default="Brief",key="mode_"+pid)
    with st.container(key="workspace_"+pid):
        if mode=="References":
            media(pid)
        elif mode=="Footage":
            footage(data,assets,inspect)
        elif mode=="Shared assets":
            shared(data)
        elif mode=="Handoff":
            st.caption("Includes project instructions, timing, notes and content IDs. No original files.")
            payload=p.context(pid,assets)
            st.download_button("Download project context",json.dumps(payload,indent=2),
                               "project-context.json","application/json")
            st.json(payload,expanded=False)
        else:
            brief_editor(data)


def brief_editor(data):
    with st.form("brief_"+data["id"]):
        data["brief"]=st.text_area("Creative brief",data["brief"])
        data["overrides"]=st.text_area("Project style overrides",data["overrides"])
        data["resolve"]=st.text_input("Resolve project name or identifier",data["resolve"])
        left,right=st.columns(2)
        data["seconds"]=left.number_input("Duration in seconds",1,86400,data["seconds"])
        choices=["9:16","16:9","1:1","4:5"]
        data["aspect"]=right.selectbox("Framing",choices,index=choices.index(data["aspect"]))
        data["archived"]=st.checkbox("Archive project",data["archived"])
        if st.form_submit_button("Save project",type="primary"):
            p.save(data)
            if data["archived"]:
                st.session_state.pop("active_project",None)
            st.rerun()
    with st.expander("Style guide snapshot"):
        st.markdown(p.format_style(data["style"],data["format"]))
        if data["style"]!=p.style() and st.button("Replace snapshot with current guide"):
            data["style"]=p.style()
            p.save(data)
            st.rerun()


def footage(data,assets,inspect):
    st.caption("Use Add to project from any library item or shot range. Selections link by content ID.")
    by_id={a["sha256"]:a for a in assets}
    for i,row in enumerate(data["selections"]):
        a=by_id.get(row["sha256"])
        left,mid,right=st.columns([3,1,1])
        left.text(row["name"]+(" · "+selection.span(row) if "start_us" in row else ""))
        if not a:
            left.caption("Unavailable in this library")
        elif mid.button("Inspect",key=f"see_{i}"):
            inspect(a)
        if right.button("Unlink",key=f"unlink_{i}"):
            data["selections"].pop(i)
            p.save(data)
            st.rerun()


def shared(data):
    rows=creative.shared_records()
    choices={row["sha256"]:row["filename"]+" · "+row["role"] for row in rows}
    for sha in data["shared"]:
        choices.setdefault(sha,"Unavailable · "+sha[:10])
    data["shared"]=st.multiselect("Include in this project",list(choices),default=data["shared"],
                                  format_func=choices.get,key="shared_"+data["id"])
    if st.button("Save shared assets"):
        p.save(data)
        st.rerun()


def media(pid):
    index="project:"+pid
    work=management.folder(index)
    sources=management.roots(index)
    for root in sources:
        st.code(root,language=None)
    st.caption("Add files to these folders in Explorer. Music analysis is reserved for V6.")
    left,right=st.columns([2,1])
    ai=left.checkbox("Include local AI descriptions",value=True)
    if right.button("Index assets",type="primary",disabled=refresh.engine.state.running,width="stretch"):
        preset="Reference analysis" if ai else "Reference index"
        refresh.engine.start(index,list(range(len(sources))),preset)
        st.rerun()
    rows=creative.records(pid)
    if pid==p.SHARED:
        linked=[r for r in creative.shared_records() if r.get("linked")]
        if linked:
            with st.expander("Shared from projects · "+str(len(linked))):
                for item in linked:
                    st.text(item["filename"]+" · "+item["role"])
                    st.caption(item.get("purpose",""))
    if not rows:
        st.info("No assets indexed in these folders yet.")
        return
    query=st.text_input("Find an asset",placeholder="Search descriptions, filenames and notes").casefold().split()
    matches=[r for r in rows if all(word in json.dumps(r,ensure_ascii=False).casefold() for word in query)]
    if not matches:
        st.info("No matches")
        return
    names={r["sha256"]:r["filename"]+" · "+r["role"] for r in matches}
    sha=st.selectbox("Asset",list(names),format_func=names.get,key="asset_"+pid)
    row=next(r for r in matches if r["sha256"]==sha)
    a=next(a for a in library.snapshot(work)[0] if a["sha256"]==sha)
    key=pid+sha
    left,right=st.columns([1.2,1])
    movie=library.movie(work,sha) if a["kind"]=="Video" else None
    image=library.thumbnail(work,sha)
    if movie:
        left.video(movie)
        left.caption("Silent preview · Up to 30 seconds")
    elif image:
        left.image(image,width="stretch")
    if left.button("Reveal in Explorer"):
        p.reveal(a["locations"][0]["absolute_path"])
    timing=row["timing"]
    if timing:
        left.caption(f"{timing['shots']} shots · {timing['average_seconds']}s average · {timing['median_seconds']}s median")
    if row["alpha_channel"] is not None:
        left.caption("Alpha channel · "+("Present" if row["alpha_channel"] else "Absent"))
    ai_data=row["analysis"].get("data",{})
    if ai_data:
        right.text(ai_data["description"])
        with right.expander("Creative analysis"):
            for label,value in ai_data.items():
                if label!="description":
                    st.text(label.title()+" · "+value)
    with right.form("asset_"+key):
        kinds=["Graphic","Animation","Video"]
        roles=["Reference","Generated","Approved"]
        kind=st.selectbox("Asset type",kinds,index=kinds.index(row["kind"]))
        role=st.selectbox("Usage",roles,index=roles.index(row["role"]))
        purpose=st.text_input("Purpose or direction",row.get("purpose",ai_data.get("purpose","")))
        loop=st.checkbox("Verified loop",row.get("loop",False))
        if st.form_submit_button("Save asset"):
            creative.update(work,sha,kind=kind,role=role,purpose=purpose,loop=loop)
            st.rerun()
    if pid!=p.SHARED:
        linked=management.read(management.folder("project:shared"),"shared-links",{}).get(sha)==pid
        if st.button("Stop sharing" if linked else "Share with other projects",key="promote_"+key):
            creative.promote(pid,row,not linked)
            st.rerun()
        st.caption("Sharing links the asset and its description. Timestamped notes stay with this project.")
    with st.expander("Add a preference to the master style guide"):
        with st.form("preference_"+key):
            rule=st.text_input("Reusable style preference",max_chars=500)
            st.caption("Only this text goes into the public Git folder. Existing projects keep their snapshots.")
            if st.form_submit_button("Add preference"):
                guide=p.style()
                marker="## Shared preferences"
                if not rule.strip() or marker not in guide:
                    st.warning("Enter a preference and keep the Shared preferences heading in the guide.")
                else:
                    p.save_style(guide,guide.replace(marker,marker+"\n\n- "+rule.strip(),1))
                    st.success("Saved to the master guide.")
    if timing:
        with st.expander("Shot timeline"):
            shots=creative.shots(work,a)
            n=st.selectbox("Shot",range(len(shots)),format_func=lambda i:f"{i+1} · "+selection.span(shots[i]))
            st.image(shots[n]["preview"])
            st.dataframe([{"Shot":i+1,"Time":selection.span(s)} for i,s in enumerate(shots)],hide_index=True)
    st.subheader("Creative notes")
    for i,note in enumerate(row["notes"]):
        label=note["category"]
        if note["end_us"]:
            label+=" · "+selection.span(note)
        st.text(label+"  "+note["text"])
        if st.button("Remove note",key=key+str(i)):
            creative.update(work,sha,notes=row["notes"][:i]+row["notes"][i+1:])
            st.rerun()
    with st.form("note_"+key):
        start=end=0
        if a["duration_us"]:
            limit=a["duration_us"]/1e6
            left,right=st.columns(2)
            start=left.number_input("From second",0.,limit,0.,step=.1,format="%.3f")
            end=right.number_input("To second",0.,limit,limit,step=.1,format="%.3f")
        category=st.selectbox("Focus",["Hook","Pacing","Transitions","Graphics","Color","Sound","Composition","Avoid"])
        text=st.text_area("What should the editor take from this?")
        if st.form_submit_button("Add note"):
            creative.annotate(work,a,round(start*1e6),round(end*1e6),text,category)
            st.rerun()
