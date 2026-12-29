from pathlib import Path
import os
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from media_engine import database, scanner, scenes, safety, library


class Shots(unittest.TestCase):
    def test_variable_frame_duration(self):
        times = [(0, 200000), (200000, 401000), (601000, 210000), (811000, 410000)]
        self.assertEqual(scenes.segments(times, {0:b"a", 2:b"b"}, None),
                         [(0,0,601000,b"a"),(2,601000,1221000,b"b")])
        with self.assertRaises(ValueError):
            scenes.segments([(0, 10), (0, 10)], {0:b"a"}, 20)

    @patch.object(safety, "require_readonly")
    def test_cuts_and_cache(self, _):
        config = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
        probe = Path(config["ffprobe"])
        ffmpeg = probe.with_name("ffmpeg.exe")
        tmp = tempfile.TemporaryDirectory(dir=config["workspace"])
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "fixtures"
        root.mkdir()
        work = Path(tmp.name) / "workspace"
        (work / "database").mkdir(parents=True)
        db = database.connect(work / "database" / "media.db")
        self.addCleanup(db.close)
        for name,colors in [("cuts", ["red","blue","white"]), ("steady", ["blue"])]:
            args = [str(ffmpeg), "-nostdin", "-v", "error"]
            for color in colors:
                args.extend(["-f","lavfi","-i",f"color={color}:s=320x180:r=30:d=1"])
            subprocess.run(args + ["-filter_complex",f"concat=n={len(colors)}:v=1:a=0",
                                   "-c:v","mpeg4",str(root / (name+".mp4"))],check=True)
        self.assertEqual(scanner.scan(db,root,probe)[0],"complete")
        result = scenes.run(db,root,work,ffmpeg,workers=2)
        self.assertEqual(result, {"analyzed":2,"scenes":4})
        self.assertEqual([tuple(r) for r in db.execute("""SELECT start_frame,start_us,end_us
            FROM scenes JOIN scene_runs ON scene_runs.id=run_id WHERE frame_count=90
            ORDER BY start_frame""")], [(0,0,1000000),(30,1000000,2000000),(60,2000000,3000000)])
        with patch.object(safety,"open_media",side_effect=AssertionError):
            self.assertEqual(scenes.run(db,root,work,ffmpeg), {"cached":2})
        # Photos never enter the queue. The browser reads previews from SQLite alone.
        from PIL import Image
        Image.new("RGB", (40, 30)).save(root / "photo.jpg")
        scanner.scan(db,root,probe)
        with patch.object(safety,"open_media",side_effect=AssertionError):
            self.assertEqual(scenes.run(db,root,work,ffmpeg), {"cached":2})
            items, _ = library.snapshot(work)
            triplet = next(a for a in items if a.get("detection",{}).get("shots")==3)
            shots = library.shot_list(work, triplet["detection"]["id"])
            self.assertEqual(len(shots),3)
            self.assertTrue(all(s["preview"].startswith(b"\xff\xd8") for s in shots))
        os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        from streamlit.testing.v1 import AppTest
        with patch.object(library, "workspace", return_value=work):
            app = AppTest.from_file(str(Path("src/media_engine/browser.py").resolve())).run()
            app.radio[0].set_value("Search").run()
            next(s for s in app.selectbox if s.label=="Search mode").set_value("Scenes").run()
            self.assertFalse(app.exception)
            self.assertEqual([m.value for m in app.metric], ["2 / 2", "4", "2"])
            app.checkbox[0].check().run()
            self.assertEqual(len(app.selectbox[1].options), 1)
            self.assertEqual(len(app.dataframe[0].value), 3)
        (root/"steady.mp4").write_bytes(b"changed fixture")
        self.assertEqual(scenes.run(db,root,work,ffmpeg,force=True)["failed"],1)
        self.assertEqual(scenes.run(db,root,work,ffmpeg), {"cached":1,"failed":1})
