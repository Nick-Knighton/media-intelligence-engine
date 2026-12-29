import json
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from media_engine import database, library, safety, sampling, scanner, vision


class Pilot(unittest.TestCase):
    def test_intervals_and_motion(self):
        self.assertEqual(len(sampling.select([0]*20, 10_000_000)), 3)
        self.assertEqual(len(sampling.select([0]*80, 40_000_000)), 5)
        scores = [0]*20
        scores[6] = 40
        self.assertIn((6, "motion"), sampling.select(scores, 10_000_000))

    def test_no_cloud_or_invalid_data(self):
        with patch.object(vision, "request", return_value={
                "models":[{"name":vision.MODEL, "remote_host":"example.invalid"}]}) as call:
            with self.assertRaises(RuntimeError):
                vision.run(None)
            call.assert_called_once_with("tags")
        with self.assertRaises(ValueError):
            vision.validate({"description":"missing tags"})

    @patch.object(safety, "require_readonly")
    def test_local_pipeline(self, _):
        cfg = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
        probe = Path(cfg["ffprobe"])
        exe = probe.with_name("ffmpeg.exe")
        temp = tempfile.TemporaryDirectory(dir=cfg["workspace"])
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)/"private"
        root.mkdir()
        work = root.parent/"separate"
        (work/"database").mkdir(parents=True)
        db = database.connect(work/"database"/"media.db")
        self.addCleanup(db.close)
        path = root/"private_name.mp4"
        subprocess.run([str(exe), "-nostdin","-v","error","-f","lavfi","-i",
                        "color=green:s=128x72:r=25:d=6","-c:v","mpeg4",str(path)],check=True)
        initial = path.read_bytes()
        self.assertEqual(scanner.scan(db,root,probe)[0],"complete")
        self.assertEqual(sampling.run(db,root,work,exe),{"sampled":1,"frames":3})
        self.assertEqual(sampling.run(db,root,work,exe,metrics=True),{"measured":1})
        self.assertEqual(path.read_bytes(),initial)
        reply = {key:[] for key in vision.FIELDS}
        reply.update(description="A test pattern.",subjects=["Pattern","pattern"])
        def mock_server(route, data=None):
            if route=="tags":
                return {"models":[{"name":vision.MODEL,"digest":"test"}]}
            if route=="version":
                return {"version":"local"}
            self.assertEqual(route,"chat")
            self.assertNotIn("private_name",json.dumps(data))
            self.assertEqual(len(data["messages"][0]["images"]),3)
            return {"message":{"content":json.dumps(reply)}}
        with patch.object(safety,"open_media",side_effect=AssertionError), \
             patch.object(vision,"request",side_effect=mock_server) as call:
            self.assertEqual(sampling.run(db,root,work,exe),{"cached":1})
            self.assertEqual(sampling.run(db,root,work,exe,metrics=True),{"cached":1})
            vision.run(db)
            vision.run(db)
            self.assertEqual(sum(c.args[0]=="chat" for c in call.call_args_list),1)
            item = library.snapshot(work)[0][0]
            self.assertEqual(item["visual"]["result"]["subjects"],["pattern"])
            self.assertTrue(library.matches(item,"pattern"))
            self.assertEqual(len(library.sample_list(work,item["visual"]["sample_id"])),3)
