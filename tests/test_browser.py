import os
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path

os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
from streamlit.testing.v1 import AppTest

from media_engine import library, management, details


class Browser(unittest.TestCase):
    def test_star_rating(self):
        with tempfile.TemporaryDirectory(dir=library.workspace()) as tmp:
            clip=dict(sha256="f"*64)
            management.save_note(Path(tmp),clip,dict(rating=2,collections=["Best"],notes="Keep"))
            app=AppTest.from_string("""
from pathlib import Path
import streamlit as st
from media_engine import catalog,details
work=Path(st.session_state["folder"])
a=dict(sha256="f"*64,kind="Photo",orientation="Horizontal",creation_time=None,
       locations=[dict(camera="Camera")])
catalog.attach(work,[a])
details.summary(a,"Test","HD","Photo","1 MB","Place",None,work)
st.session_state["saved"]=a["personal"]
""")
            app.session_state["folder"]=tmp
            app.run()
            self.assertEqual(app.get("feedback")[0].value,1)
            for star,rating in [(4,5),(0,1),(None,0)]:
                app.get("feedback")[0].set_value(star).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state["saved"],dict(rating=rating,collections=["Best"],notes="Keep"))

    def test_species_picker(self):
        with tempfile.TemporaryDirectory(dir=library.workspace()) as tmp:
            app=AppTest.from_string("""
from pathlib import Path
import streamlit as st
from media_engine import catalog, panel, details
work=Path(st.session_state["folder"])
a=dict(id=1,sha256="a"*64,kind="Photo")
catalog.attach(work,[a])
panel.personal(work,a,[a,dict(id=2,personal={"species":["reef shark","Reef Shark"]})])
st.caption(details.species_label(a))
""")
            app.session_state["folder"]=tmp
            app.run()
            self.assertEqual(app.multiselect[0].options,["Reef shark"])
            app.multiselect[0].select("Reef shark")
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.caption[-1].value,"Reef shark · Confirmed")
            app.multiselect[0].unselect("Reef shark")
            app.button[0].click().run()
            self.assertEqual(app.caption[-1].value,"—")

    def test_visible_tags(self):
        chips=details.tag_chips(dict(personal=dict(tags=["Forest"]),
            review=dict(data=dict(environment=["forest"],actions=["<walking>"]))))
        self.assertEqual(chips.casefold().count("forest"),1)
        self.assertIn("&lt;walking&gt;",chips)

    def test_invalid_thumbnail_key(self):
        with self.assertRaises(ValueError):
            library.thumbnail(Path.cwd(), "../test")

    def test_locations_across_countries(self):
        clips = []
        for i, (country, place) in enumerate([("France", "City"), ("France", "Lyon"),
                                                ("Spain", "City"), ("Italy", "")]):
            loc = dict(camera="GoPro", embedded_camera="", country=country, subplace=place,
                       place=place or country, last_seen_at="2025", absolute_path=f"{i}.mp4")
            clips.append(dict(id=i, kind="Video", orientation="Horizontal", sha256=str(i)*64,
                              locations=[loc], streams=[], format_name="mov",
                              duration_us=1000000, size_bytes=100))
        with patch.object(library, "workspace", return_value=Path.cwd()), \
             patch.object(library, "snapshot", return_value=(clips, [])), \
             patch.object(library, "thumbnail", return_value=None):
            app = AppTest.from_file(str(Path("src/media_engine/browser.py").resolve())).run()
            self.assertEqual([c.label for c in app.checkbox[:6]],
                             ["France", "City", "Lyon", "Italy", "Spain", "City"])
            app.checkbox[1].uncheck().run()
            self.assertFalse(app.checkbox[0].value)
            self.assertTrue(app.checkbox[5].value)
            app.checkbox[3].uncheck().run()
            self.assertEqual(app.metric[0].value, "2")
            app.checkbox[0].check().run()
            self.assertEqual(app.metric[0].value, "3")
            self.assertFalse(app.checkbox[3].value)

    def test_browse(self):
        video = dict(codec_name="hevc", width=640, height=480, avg_frame_rate="30/1")
        location = dict(camera="GoPro", camera_source="Metadata", country="France", subplace="City", embedded_camera="GoPro", place="City", folder_hint="City", last_seen_at="2025", absolute_path="City/One.mp4")
        clip = dict(id=1, kind="Video", orientation="Horizontal", sha256="a"*64, locations=[location,dict(location,absolute_path="Two.mp4")],
                    video=video, streams=[video], format_name="mov", duration_us=2000000,
                    size_bytes=1000, indexed_at="2025", creation_time=None, ffprobe_version="test")
        run = dict(id=1, started_at="2025", scan_mode="verify", status="complete",
                   source_root="City", results=[dict(result="unchanged")])
        with patch.object(library, "workspace", return_value=Path.cwd()), \
             patch.object(library, "snapshot", return_value=([clip, dict(clip, id=2, kind="Photo", orientation="Vertical", locations=[location])], [run])), \
             patch.object(library, "thumbnail", return_value=None):
            app = AppTest.from_file(str(Path("src/media_engine/browser.py").resolve()), default_timeout=20).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[3].value, "2")
            app.radio[0].set_value("Search").run()
            app.text_input[0].set_value("absent").run()
            self.assertTrue(app.info)
            app.text_input[0].set_value("two hevc").run()
            app.multiselect[0].select("GoPro").run()
            self.assertEqual([c.label for c in app.checkbox[:2]], ["France", "City"])
            app.checkbox[0].uncheck().run()
            self.assertFalse(app.checkbox[1].value)
            self.assertEqual(app.metric[0].value, "0")
            app.checkbox[1].check().run()
            self.assertTrue(app.checkbox[0].value)
            self.assertEqual(app.metric[0].value, "1")
            app.text_input[0].set_value("").run()
            app.checkbox(key="photos").check().run()
            self.assertEqual(app.metric[0].value, "2")
            app.checkbox(key="videos").uncheck().run()
            self.assertEqual(app.metric[0].value, "1")
            app.checkbox(key="videos").check().run()
            app.multiselect[1].select("Horizontal").run()
            self.assertEqual(app.metric[0].value, "1")
            app.button(key="clip_1").click().run()
            self.assertFalse(app.exception)
            next(s for s in app.selectbox if s.label=="Search mode").set_value("Duplicates").run()
            self.assertEqual(app.metric[0].value, "1")
            app.radio[0].set_value("Scan history").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe), 1)
