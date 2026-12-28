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
            app.multiselect[1].select("France").run()
            self.assertEqual(app.multiselect[2].label, "Place within country")
            app.multiselect[2].select("City").run()
            self.assertEqual(app.metric[0].value, "1")
            app.text_input[0].set_value("").run()
            app.checkbox[1].check().run()
            self.assertEqual(app.metric[0].value, "2")
            app.checkbox[0].uncheck().run()
            self.assertEqual(app.metric[0].value, "1")
            app.checkbox[0].check().run()
            app.multiselect[3].select("Horizontal").run()
            self.assertEqual(app.metric[0].value, "1")
            app.button(key="clip_1").click().run()
            self.assertFalse(app.exception)
            app.radio[0].set_value("Duplicates").run()
            self.assertEqual(app.metric[0].value, "1")
            app.radio[0].set_value("Scan history").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe), 1)
