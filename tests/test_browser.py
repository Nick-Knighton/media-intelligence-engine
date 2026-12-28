import os
import unittest
from unittest.mock import patch
from pathlib import Path

os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
from streamlit.testing.v1 import AppTest

from media_engine import library


class Browser(unittest.TestCase):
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
            app.radio[0].set_value("Duplicates").run()
            self.assertEqual(app.metric[0].value, "1")
            app.radio[0].set_value("Scan history").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe), 1)
