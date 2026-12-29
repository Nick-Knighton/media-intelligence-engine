"""Low-frequency library controls live here, away from the card grid."""
from datetime import datetime,timezone,timedelta
from fractions import Fraction
from io import BytesIO
from pathlib import Path,PureWindowsPath
import sqlite3
import time
from PIL import Image,ImageDraw
import streamlit as st
from . import catalog,details,jobs,library,management,refresh,selection,vision


def create():
    st.title("Create a new media library")
    st.caption("Each library has its own index, ratings, collections and previews. Original files stay in place.")
    with st.form("new_library"):
        name=st.text_input("Library name",max_chars=64)
        source=st.text_input("Media folder",placeholder="Absolute local NTFS directory")
        st.caption("Creation opens an empty library. Choose Refresh index to start processing.")
        if st.form_submit_button("Create library",type="primary",disabled=refresh.engine.state.running):
            try:
                idx=management.create_library(name,source)
            except (OSError,ValueError,sqlite3.Error) as exc:
                st.error(str(exc))
            else:
                st.session_state.open_library=idx
                st.rerun()


def manage(work,index,assets):
    st.title("Library management")
    engine=refresh.engine
    active=engine.state.running
    sources=management.roots(index)
    counts=management.size(work)
    for col,(label,value) in zip(st.columns(3),counts.items()):
        col.metric(label,f"{value/1e6:,.1f} MB")
    st.subheader("Processing")
    if active:
        st.caption(" · ".join(f"{k} {v}" for k,v in jobs.metrics().items()))
        st.caption(f"{len(engine.queue)} stages left · Pause and cancel take effect between items.")
        with st.expander("Queue"):
            st.dataframe([{"Stage":s[1],"Folder":s[0]} for s in engine.queue],hide_index=True)
    pending=management.read(work,"pending",[])
    if pending and not active:
        st.warning(f"{len(pending)} unfinished stages. Completed work is cached.")
        if st.button("Resume or retry"):
            engine.start(index,resume=pending)
            st.rerun()
    if sources:
        preset=st.selectbox("Processing preset",[k for k in refresh.PRESETS if not k.startswith("Reference ")])
        st.caption("Best includes photo ratings, video analysis, wildlife tracking, motion and 9:16 framing. "
                   "Photos only rates previews and checks animal species. Basic indexes files and builds previews.")
        selected=st.multiselect("Source folders in priority order",sources,default=sources[:1])
        with st.expander("Schedule & resources"):
            quiet=st.checkbox("Reduce CPU use for local analysis")
            schedule=st.checkbox("Delay start")
            hour=st.time_input("Next start · computer time",value=datetime.now().replace(hour=1,minute=0))
            st.caption("Keep this library server running for delayed jobs.")
        if st.button("Start job",type="primary",disabled=active or not selected):
            now=datetime.now()
            target=datetime.combine(now.date(),hour)
            if target<=now:
                target+=timedelta(days=1)
            engine.start(index,[sources.index(s) for s in selected],preset,target.timestamp() if schedule else 0,quiet)
            st.rerun()
    with st.expander("Processing history"):
        history=management.read(work,"history",[])
        if history:
            st.dataframe([{**r,"time":details.date(datetime.fromtimestamp(r["time"],timezone.utc).isoformat())}
                          for r in history],hide_index=True,width="stretch")
        else:
            st.caption("No completed stages yet.")
    with st.expander("Folders & databases"):
        for source in sources:
            count=sum(any(PureWindowsPath(l["absolute_path"]).is_relative_to(source)
                          for l in a["locations"]) for a in assets)
            st.text(source)
            st.caption(f"{'Connected' if Path(source).is_dir() else 'Unavailable'} · {count} indexed items")
        with st.form("add_folder"):
            target=st.text_input("Additional footage folder",placeholder="Absolute local NTFS directory")
            st.caption("Registering a folder does not scan it. Queue it above when ready.")
            if st.form_submit_button("Register folder",disabled=active):
                management.register(work,target)
                st.rerun()
        extra=management.read(work,"sources",[])
        if extra:
            remove=st.selectbox("Disconnect a registered folder",extra)
            if st.button("Disconnect and keep index",disabled=active):
                management.put(work,"sources",[s for s in extra if s!=remove])
                st.rerun()
        st.caption("Register additional prepared databases in private config.toml using [[libraries]]. "
                   "Refresh index uses the first configured folder. Queue other folders above.")
    with st.expander("Database backups"):
        st.caption("Snapshots include both databases. Preview files and model weights stay in place. "
                   "Restore creates a separate copy without replacing the active library.")
        if st.button("Create verified backup",disabled=active):
            st.success(str(management.backup(work)))
        copies=management.backups(work)
        if copies:
            choice=st.selectbox("Snapshot · UTC",copies,format_func=lambda p:p.name)
            if st.button("Restore to separate workspace",disabled=active):
                restored=management.backup(work,choice)
                st.success(str(restored))
                st.caption("Register this path in config.toml to browse the restored database.")
    with st.expander("Local models & usage"):
        st.caption("Cloud processing disabled · External spending limit $0 · No media uploads")
        st.text("Visual search · SigLIP 2\nSpecies · BioCLIP 2\nFaces · YuNet\nSpeech · Whisper Tiny")
        stats=management.read(work,"usage",{})
        if stats:
            st.dataframe([dict(model=k,**v) for k,v in stats.items()],hide_index=True)
        st.caption("Ollama token totals since V3.8. Model weights are stored alongside the configured Ollama models.")
        config=management.read(work,"model",{})
        st.text("Tagging and shot notes · "+config.get("name",vision.MODEL))
        if st.button("Check installed vision models"):
            st.session_state["local_models"]=[m["name"] for m in vision.request("tags")["models"]
                if "vl" in m["name"].lower() and not m.get("remote_host") and not m.get("remote_model")]
        models=st.session_state.get("local_models",[])
        if models:
            current=config.get("name",vision.MODEL)
            model=st.selectbox("Local model",models,index=models.index(current) if current in models else 0)
            notes_model=config.get("notes",current)
            notes_model=st.selectbox("Shot note model",models,index=models.index(notes_model) if notes_model in models else 0)
            hint=st.text_area("Additional tagging instructions",value=config.get("hint",""),max_chars=400)
            sampled={a["sha256"]:a for a in assets if a.get("visual")}
            if sampled:
                example=st.selectbox("Comparison clip",list(sampled),format_func=lambda k:
                    PureWindowsPath(sampled[k]["locations"][0]["absolute_path"]).name)
                if st.button("Compare with current tags",disabled=active):
                    a=sampled[example]
                    left,right=st.columns(2)
                    left.json(catalog.current(a))
                    right.json(vision.regenerate(work,a,model,hint))
            st.caption("Changing model or instructions can trigger new local inference on the next refresh.")
            if st.button("Use settings for future runs",disabled=active):
                management.put(work,"model",dict(name=model,hint=hint.strip(),notes=notes_model))
                st.rerun()


def species_options(a,assets):
    def names(item):
        return [v.strip().capitalize() for v in item.get("personal",{}).get("species",[]) if v.strip()]

    confirmed=list(dict.fromkeys(names(a)))
    logged={name for item in assets for name in names(item)}
    suggested={v.capitalize() for item in assets if (v:=details.suggested_species(item))}
    current=details.suggested_species(a)
    first=[current.capitalize()] if current else []
    return list(dict.fromkeys(first+sorted(logged)+sorted(suggested))),confirmed


def personal(work,a,assets):
    info=a.get("personal",{})
    with st.expander("Ratings and collections"):
        st.caption("Stars save automatically. Select the same star again to clear your rating.")
        with st.form("notes_"+a["sha256"]):
            left,right=st.columns(2)
            favorite=left.checkbox("Favorite",info.get("favorite",False))
            rejected=right.checkbox("Reject from selections",info.get("rejected",False))
            options,confirmed=species_options(a,assets)
            selected=st.multiselect("Confirmed species",options,default=confirmed,
                accept_new_options=True,placeholder="Search species or type a new name",
                key="species_"+a["sha256"],
                help="Choose one or more names. Press Enter for a new name. Clear all names to restore the AI suggestion.")
            ids=list(dict.fromkeys(v.strip().lower() for v in selected if v.strip()))
            groups=st.text_input("Collections · comma separated",", ".join(info.get("collections",[])))
            tags=st.text_input("Personal tags",", ".join(info.get("tags",[])))
            if catalog.animals(a):
                loc=a["locations"][0]
                place=(loc["country"],loc["place"])
                hints=sorted({name for b in assets if b["id"]!=a["id"]
                    and (b["locations"][0]["country"],b["locations"][0]["place"])==place
                    and place!=("Unknown","Unknown")
                    and set(catalog.animals(a))&set(catalog.animals(b))
                    for name in b.get("personal",{}).get("species",[])})
                if hints:
                    st.caption("Your other sightings here · "+", ".join(hints)+". Verify independently.")
            notes=st.text_area("Personal notes",info.get("notes",""))
            if st.form_submit_button("Save changes"):
                management.save_note(work,a,dict(favorite=favorite,rejected=rejected,
                    collections=details.parse(groups),tags=details.parse(tags),notes=notes,species=ids))
                st.rerun()


def extras(work,a,tabs):
    speech=a.get("speech",{})
    if speech.get("talking_head"):
        with tabs["Transcript"]:
            st.caption("Large face and speech detected. The speaker may be off camera.")
            for s in speech["segments"]:
                st.text(f"{s['start']:.1f}–{s['end']:.1f}s   {s['text']}")
    if a.get("field"):
        with tabs["Wildlife"]:
            rows=a["field"]["samples"]
            st.caption("Estimated boxes at sample times. Track numbers associate nearby observations. "
                       "Age, gaze and counts need review. The location label can help you verify a sighting.")
            loc=a["locations"][0]
            st.text("Location hint · "+loc["country"]+" / "+loc["place"])
            selected=st.selectbox("Sample time",range(len(rows)),
                                  format_func=lambda i:selection.timecode(rows[i]["us"]))
            row=rows[selected]
            frame=next(f for f in library.sample_list(work,a["visual"]["sample_id"]) if f["timestamp_us"]==row["us"])
            with Image.open(BytesIO(frame["jpeg"])) as im:
                draw=ImageDraw.Draw(im)
                for obj in row["subjects"]:
                    x,y,r,b=obj["box"]
                    box=(x*im.width/1000,y*im.height/1000,r*im.width/1000,b*im.height/1000)
                    draw.rectangle(box,outline="#73dfbd",width=3)
                    draw.text(box[:2],str(obj["track"]),fill="white",stroke_width=2,stroke_fill="black")
                st.image(im,width="stretch")
            st.caption(f"{len(row['subjects'])} visible subjects suggested")
            for obj in row["subjects"]:
                st.text(f"#{obj['track']} · "+ " · ".join(obj[k] for k in ("animal","age","behavior","gaze","visibility")))
                st.caption(f"Crop anchor · {obj['x']:.0%} across, {obj['y']:.0%} down the sample")
    if a.get("motion"):
        with tabs["Motion"]:
            st.caption(f"Up to {a['motion']['slowdown']}× slower at 24 fps based on recorded frame rate. "
                       "Timing estimates use reduced frames. Soft texture can resemble lost focus.")
            if a["motion"].get("anchors"):
                st.caption("Approximate crop path · Largest subject · Padded preview, up to 30s. "
                           "Edge flags indicate possible framing issues. Check identity after gaps.")
                st.dataframe([{"Seconds":t,"Track":n,"Across":f"{x:.0%}","Down":f"{y:.0%}",
                               "Near edge":"Yes" if edge else ""} for t,n,x,y,edge in a["motion"]["anchors"]],
                             hide_index=True,height=180,width="stretch")
            for label,ranges in a["motion"]["intervals"].items():
                if ranges:
                    st.text(label+" · "+", ".join(f"{x:.2f}–{y:.2f}s" for x,y in ranges[:20]))
