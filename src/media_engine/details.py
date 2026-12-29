"""Presentation and review of cached material only."""
from datetime import datetime
from calendar import month_abbr
from html import escape
import json
import streamlit as st
from . import catalog, library, management, vision


def date(value, utc=False):
    if not value:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(value[:10].replace(":","-")+value[10:])
    except ValueError:
        return value
    day = f"{month_abbr[dt.month].upper()} {dt.day}, {dt.year}"
    zone = dt.tzname() or ("UTC" if utc else "")
    return day if len(value)<=10 else f"{day} · {dt.hour%12 or 12}:{dt:%M %p} {zone}".rstrip()


def tag_chips(a):
    result=catalog.current(a)
    personal=a.get("personal",{})
    seen=set()
    chips=[]
    for color,values in [
        ("#dcb0ff",personal.get("tags",[])),
        ("#87deff",result.get("animals",[])+result.get("subjects",[])),
        ("#ffc887",result.get("actions",[])),
        ("#73dfbd",result.get("categories",[])+result.get("environment",[]))]:
        for value in values:
            key=value.strip().casefold()
            if key and key not in seen:
                seen.add(key)
                chips.append(f'<span style="background:{color}18;color:{color};padding:2px 8px;'
                             f'border-radius:6px;font-size:13px;overflow-wrap:anywhere">{escape(value)}</span>')
    return '<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:10px">'+"".join(chips)+'</div>' if chips else ""


def save_stars(work,a,key):
    value=st.session_state[key]
    management.save_note(work,a,{"rating":0 if value is None else value+1})


def parse(value):
    return list(dict.fromkeys(v.strip().lower() for v in value.split(",") if v.strip()))


def status(a):
    return a.get("review",{}).get("status","Unreviewed")


def species_candidate(info,kind):
    if info and info["frames"]:
        if kind=="Photo" and info["frames"]==1:
            return next((name for name,votes in info["votes"].items() if votes==1),None)
        return next((name for name,votes in info["votes"].items()
                     if votes>=2 and votes>info["frames"]/2),None)


def suggested_species(a):
    if catalog.animals(a):
        candidate=species_candidate(a.get("species"),a.get("kind"))
        if candidate:
            return candidate.split(" (",1)[0].strip()


def species_line(a):
    label=species_label(a)
    if label=="—":
        return ""
    return ('<div class="desc" style="overflow-wrap:anywhere;margin:2px 0 5px">'
            '<b style="color:#dcb0ff">Species</b> · '+escape(label)+'</div>')


def species_label(a):
    if a.get("personal",{}).get("species"):
        return ", ".join(v.capitalize() for v in a["personal"]["species"])+" · Confirmed"
    if not catalog.animals(a):
        return "—"
    info = a.get("species")
    if info is None:
        return "Pending"
    candidate = suggested_species(a)
    if not candidate:
        return "Inconclusive"
    return candidate+" · Suggested"


def review(work,a):
    source=a.get("photo") or a["visual"]
    original = source["result"]
    result = catalog.current(a)
    model = (source["profile"] if a.get("photo") else json.loads(source["profile"]))["model"]
    with st.expander("Review or correct tags"):
        st.caption(f"{status(a)} · {model}")
        if catalog.animals(a):
            info = a.get("species")
            if info is None:
                st.caption("Wildlife check pending · Rebuild the local visual index.")
            elif not info["frames"]:
                st.caption("Wildlife · No clear animal sample for identification")
            else:
                candidate = species_candidate(info,a.get("kind"))
                if candidate:
                    st.text("Possible species · "+candidate)
                    if a["kind"]=="Photo":
                        st.caption("BioCLIP 2 · Suggested from one photo preview. Verify before confirming.")
                    else:
                        st.caption(f"BioCLIP 2 · {info['votes'][candidate]} of {info['frames']} eligible frames agree. "
                                   "This is frame agreement, not subspecies confidence.")
                else:
                    st.caption("BioCLIP 2 · Inconclusive species identification")
        st.caption("Enter comma-separated tags. Only Animals triggers a wildlife check on the next index build.")
        with st.form("review_"+a["sha256"]+"_"+status(a)):
            data = {"description":st.text_area("Description",result["description"])}
            for field in vision.FIELDS:
                data[field] = parse(st.text_input(field.title(),", ".join(result[field])))
            if st.form_submit_button("Save & approve", type="primary"):
                if not data["description"].strip():
                    st.error("Enter a description first.")
                else:
                    catalog.save(work,[(a,"Approved" if data==original else "Corrected",data)])
                    st.rerun()
        st.caption("Both actions replace saved edits for this clip. The original suggestion is preserved.")
        left,right = st.columns(2)
        if left.button("Reset to original AI"):
            catalog.save(work,[(a,"Reset",None)])
            st.rerun()
        if right.button("Regenerate locally"):
            try:
                with st.spinner("Reviewing cached samples…"):
                    catalog.save(work,[(a,"Regenerated",vision.regenerate(work,a))])
            except (ValueError, OSError, RuntimeError, KeyError) as exc:
                st.error(f"Local tagging unavailable. {exc}")
            else:
                st.rerun()


def bulk(work,items,filename):
    choices = {a["sha256"]:a for a in items if catalog.current(a)}
    if not choices:
        return
    with st.expander("Add shared tags"):
        selected = st.multiselect("Select clips", list(choices),
            format_func=lambda k:f"{filename(choices[k])} · #{choices[k]['id']}")
        field = st.selectbox("Tag group",vision.FIELDS,format_func=str.title)
        values = parse(st.text_input("New tags, separated by commas"))
        if st.button(f"Apply to {len(selected)} clips",disabled=not(selected and values)):
            updates = []
            for k in selected:
                a = choices[k]
                data = catalog.current(a).copy()
                data[field] = list(dict.fromkeys(data[field]+values))
                updates.append((a,"Corrected",data))
            catalog.save(work,updates)
            st.rerun()


def summary(a,name,spec,timing,size,place,image,work,chosen=None,assets=None):
    loc = a["locations"][0]
    left,right = st.columns([1.45,1],gap="medium")
    movie = library.movie(work,a["sha256"]) if a["kind"]=="Video" else None
    if movie:
        start = chosen["start_us"]//1000000 if chosen and chosen["end_us"]<=30000000 else 0
        left.video(movie,start_time=start)
        left.caption("Silent preview · First 30 seconds" if (a["duration_us"] or 0)>30000000 else "Silent preview")
    elif image:
        left.image(image,width="stretch")
    else:
        left.info("No cached preview")
    right.html(f"""<div style="overflow-wrap:anywhere;line-height:1.85">
        <div class="eyebrow">{a['kind'].upper()}</div>
        <div style="font-weight:750;font-size:clamp(24px,2vw,34px);line-height:1.2;margin:8px 0 5px">{escape(name)}</div>
        </div>""")
    if assets is not None:
        from . import panel
        with right.popover("Species · "+(species_label(a) if species_label(a)!="—" else "Add species")):
            options,confirmed=panel.species_options(a,assets)
            names=st.multiselect("Species names",options,default=confirmed,accept_new_options=True,
                                 key="inline_species_"+a["sha256"])
            if st.button("Save species"):
                management.save_note(work,a,{"species":list(dict.fromkeys(v.strip().lower() for v in names if v.strip()))})
                st.rerun()
    right.html(f"""<div style="overflow-wrap:anywhere;line-height:1.85">
        <b style="color:#87deff">{escape(spec)} · {escape(a['orientation'])}</b><br>
        {escape(timing)}<br>{size}<br>
        <b style="color:#73dfbd">{escape(place)} · {escape(loc['camera'])}</b><br>
        <small style="color:#bfcbda">{escape(date(a['creation_time']))}</small></div>
        {tag_chips(a)}""")
    key="stars_"+a["sha256"]
    rating=catalog.rating(a)
    with right.container(horizontal=True,vertical_alignment="center",gap="small"):
        stars=st.feedback("stars",default=rating-1 if rating else None,key=key,
                          on_change=save_stars,args=(work,a,key))
        st.caption("Unrated" if stars is None else f"{stars+1} / 5 · {catalog.rating_source(a)}")
    if a.get("photo"):
        photo=a["photo"]
        right.caption(f"AI suggestion · {photo['stars']}/5 · {photo['reason']}")
        left.caption("Suggested use · "+photo["use"])
    if catalog.current(a):
        left.text(catalog.current(a)["description"])


def metadata(a,geography,show_shots):
    loc = a["locations"][0]
    st.markdown("**Last known file location**")
    st.code(loc["absolute_path"],language=None)
    st.caption("Last seen · "+date(loc["last_seen_at"],True))
    if loc.get("status")=="not_seen":
        st.warning("Missing during the last complete scan.")
    with st.expander("File details and folder history"):
        technical,history=st.tabs(["Technical details","Folder history"])
    with history:
        for h in a.get("history",[]):
            st.text(h["observed_path"])
            st.caption(f"First seen · {date(h['first_seen'],True)}    /    Last seen · {date(h['last_seen'],True)}")
        for l in a["locations"][1:]:
            st.text(l["absolute_path"])
    with technical:
        st.caption(f"Indexed · {date(a['indexed_at'],True)} · {a['format_name']}")
        for l in a["locations"]:
            st.text(f"{geography(l)} ({l.get('place_source','Folder')}) · {l['camera']} ({l['camera_source']})")
            st.caption(f"Folder · {l['folder_hint']} · Embedded camera · {l.get('embedded_camera') or 'Unknown'}")
        if a.get("correction"):
            st.caption("Labels updated · "+date(a["correction"]["updated_at"],True))
        if a.get("review"):
            st.caption("Review updated · "+date(a["review"]["updated"],True))
        if a.get("visual",{}).get("result"):
            st.caption(f"Original analysis · {date(a['visual']['created_at'],True)} · {a['visual']['elapsed_ms']/1000:.1f}s")
            st.json(a["visual"]["result"],expanded=False)
        if a.get("species"):
            st.caption("BioCLIP 2 · Unverified top matches by frame count")
            st.json(a["species"],expanded=False)
        st.dataframe(a["streams"],hide_index=True,width="stretch")
        st.caption("SHA-256 · To correct camera or location use python -B edit_labels.py")
        st.code(a["sha256"],language=None)
        st.text(a["ffprobe_version"])
        if a.get("detection"):
            show_shots(a)
