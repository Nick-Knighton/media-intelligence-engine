"""Exploration and composition controls. No rendering or source access in the UI."""
import json
import streamlit as st
from . import catalog,explore,follow,library,reframe,refresh,selection


def badge(a):
    info=a.get("portrait")
    if not info:
        return ""
    rating=info["rating"]
    color={"Excellent":"#73dfbd","Good":"#87deff","Partial":"#ffc887","Trackable":"#dcb0ff",
           "Poor":"#f49b94","Unknown":"#adb8c7"}[rating]
    suffix=" · "+info["decision"] if info["source"]=="Manual" else ""
    return (f'<div class="desc" style="color:{color}"><b>9:16</b> · {rating}{suffix}</div>')


def framing(work,index,a,frames,chosen):
    info=a["portrait"]
    with st.expander("Vertical reframing · "+info["rating"]):
        st.markdown(f"**{info['source']}** · {info['reason']}")
        if info["source"]=="Basic estimate":
            st.caption("For a closer check run Vertical composition in Scan history → Processing and settings.")
        if not frames:
            st.caption("Refresh the samples before comparing crops.")
            return
        seed=chosen["observed_us"] if chosen else info["best_us"]
        ratings={r["us"]:r for r in info["samples"]}
        times=[f["timestamp_us"] for f in frames]
        def label(i):
            us=times[i]
            status=ratings.get(us,{}).get("grade","")
            return selection.timecode(us)+(" · "+status if status and info["source"]!="Native" else "")
        current=st.selectbox("Compare samples",range(len(times)),format_func=label,
            index=min(range(len(times)),key=lambda i:abs(times[i]-seed)),key="time_"+a["sha256"])
        us=times[current]
        rec=reframe.position(a,us)
        w,h=reframe.geometry(a)
        if min(w,h)<.999:
            percent=st.slider("Crop position · "+("left to right" if w<1 else "top to bottom"),
                0,100,round(rec*100),key=f"frame_{a['sha256']}_{us}_{info['decision']}")
            p=percent/100
        else:
            p=.5
        image=reframe.unpad(a,frames[current]["jpeg"])
        original,crop=reframe.preview(a,image,p)
        left,right=st.columns([3,1])
        left.image(original,width="stretch",caption="Original framing · "+selection.timecode(us))
        right.image(crop,width="stretch",caption="9:16")
        if us in ratings and info["source"]!="Native":
            row=ratings[us]
            st.caption(f"AI suggestion · {row['focus']} · {row['reason']}")
        if info["ranges"]:
            st.caption("Suggested windows · Check the action between samples")
            st.dataframe([{"Range":selection.span(r),"Focus":r["focus"],
                          "Position":f"{r['position']:.0%}"} for r in info["ranges"]],
                         hide_index=True,width="stretch",height="auto")
        st.caption("Approve saves this fixed position for the clip. Reject excludes it from vertical picks only. Changing the decision clears the saved motion path.")
        first,second,third=st.columns(3)
        for col,title,choice in [(first,"Approve crop","Approved"),(second,"Reject for 9:16","Rejected"),
                                 (third,"Reset","Reset")]:
            if col.button(title,key="crop_"+choice+"_"+a["sha256"],width="stretch"):
                reframe.decide(work,a,choice,p)
                st.rerun()
        if min(w,h)<.999 and a["duration_us"]:
            length=min(4000000,a["duration_us"])
            lo=max(0,min(us-length//2,a["duration_us"]-length))
            hi=lo+length
            if chosen and chosen["end_us"]-chosen["start_us"]<=10000000 and chosen["start_us"]<=us<chosen["end_us"]:
                lo,hi=chosen["start_us"],chosen["end_us"]
            st.markdown("**Optional moving crop**")
            st.caption("Uses the read-only worker to verify the original and follow texture around this crop. "
                       "Motion estimates may drift. Only the latest coordinate path is saved.")
            if st.button("Track "+selection.timecode(lo)+" – "+selection.timecode(hi),
                         disabled=refresh.engine.state.running):
                try:
                    with st.spinner("Checking source and tracking the selected range…"):
                        data=follow.request_path(index,a,lo,hi,us,p)
                    with catalog.connect(work,True) as db:
                        catalog.store(db,a,"portrait-path",json.dumps(data))
                    info["tracking"]=data
                except (ValueError,OSError) as exc:
                    st.warning(str(exc))
            if path:=info.get("tracking"):
                st.caption(f"Saved path · {selection.span(path)} · {len(path['points'])} samples · "+
                           ("Complete" if path["complete"] else "Partial · Tracking lost"))
                st.line_chart({"Crop position %":[p[1]*100 for p in path["points"]]},height=130)
                st.download_button("Save crop coordinates",json.dumps(dict(path,sha256=a["sha256"],
                    rect=reframe.rect(a,path["seed_position"]),position_units="0–1 fraction of available crop travel")),
                    "crop-path.json","application/json")


def projects(work,items,inspect,filename):
    st.title("Project catalog")
    st.caption("Explore every matching item before selecting shots. Exports stay local.")
    include=st.checkbox("Include photos",value=False)
    if not include:
        items=[a for a in items if a["kind"]=="Video"]
    items=explore.ordered(items)
    if not items:
        st.info("No matching items. Check the filters.")
        return
    summary=explore.overview(items)
    left,mid,right=st.columns(3)
    left.metric("Items",summary["count"])
    mid.metric("Video duration",selection.timecode(summary["duration_us"]).split(".")[0])
    right.metric("9:16 candidates",sum(summary["portrait"].get(k,0) for k in reframe.USABLE))
    with st.expander("Inventory & overview"):
        title=st.text_input("Project name",value="Project inventory")
        st.download_button("Save complete inventory",json.dumps(explore.inventory(items,title),indent=2),
                           "inventory.json","application/json")
        for key in ("locations","cameras","animals","portrait"):
            st.text(key.title()+" · "+", ".join(f"{k} ({v})" for k,v in summary[key].items()))
        st.caption("Snapshot includes filenames, content IDs, descriptions and timestamps. No video files.")
    left,mid,right=st.columns(3)
    count=left.selectbox("Items per sheet",[10,15,25],index=0)
    page=mid.selectbox("Sheet",range(1,(len(items)+count-1)//count+1))
    portrait=right.selectbox("Framing",["Original","9:16"])=="9:16"
    start=(page-1)*count
    rows=items[start:start+count]
    sheet=explore.sheet(work,rows,start,portrait)
    st.image(sheet,width="stretch")
    st.download_button("Save contact sheet",sheet,f"sheet-{page}.jpg","image/jpeg")
    st.caption("Numbers follow the complete inventory. Each label includes a short content ID.")
    by_id={a["sha256"]:a for a in rows}
    names={a["sha256"]:f"{i+1:03} · {filename(a)}" for i,a in enumerate(rows,start)}
    selected=st.multiselect("Compare details",list(by_id),format_func=names.get)
    if selected:
        records=[explore.detail(by_id[k]) for k in selected]
        st.download_button("Save detailed selection",json.dumps(records,indent=2),"details.json","application/json")
        for k in selected:
            a=by_id[k]
            st.text(names[k]+" · "+catalog.current(a).get("description",""))
            if st.button("Inspect details",key="catalog_"+k):
                inspect(a)
    with st.expander("Find similar footage"):
        seed=st.selectbox("Reference item",list(by_id),format_func=names.get)
        if st.checkbox("Show alternatives"):
            matches=explore.similar(work,by_id[seed],items,6)
            if not matches:
                st.info("No other indexed visual matches.")
            for score,a in matches:
                left,right=st.columns([3,1])
                left.text(f"{filename(a)} · {score:.3f} visual similarity")
                if right.button("Inspect",key="alternative_"+a["sha256"]):
                    inspect(a)
