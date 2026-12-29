import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from media_engine import catalog,cinema,editing,intelligence,library,quality,vision


class Editing(unittest.TestCase):
    def test_sharpness_and_clipping(self):
        flat = np.zeros((96,96),np.uint8)
        pattern = ((np.indices(flat.shape).sum(0)%2)*100+50).astype(np.uint8)
        black,_ = quality.measure(flat,None,None)
        textured,_ = quality.measure(pattern,None,None)
        self.assertGreater(textured[0],black[0])
        self.assertEqual(black[1],1)
        self.assertEqual(textured[1],0)

    def test_windows(self):
        series = {"hz":1,"rows":[[50,.6,None]]*3+[[350,0,0]]*4+[[60,0,22]]*3}
        notes = {"observations":[dict(action="blink",interest=5,us=4000000)]}
        m = editing.plan(series,notes,10000000)[0]
        self.assertEqual((m["start_us"],m["end_us"]),(3000000,7000000))
        self.assertEqual(m["warnings"],[])
        notes["observations"][0]["us"] = 0
        tiny = editing.plan(dict(hz=6,rows=[[0,.5,None]]),notes,100000)[0]
        self.assertEqual(tiny["end_us"],100000)
        self.assertIn("Motion uncertain",tiny["warnings"])

    def test_incorrect_observation_count(self):
        content = dict.fromkeys(cinema.FIELDS,"unknown")
        content["observations"] = []
        with patch.object(vision,"request",return_value={"message":{"content":json.dumps(content)}}):
            with self.assertRaises(ValueError):
                cinema.describe([dict(jpeg=b"jpg")],dict(model="test",options={}))

    def test_groups_and_manifest(self):
        notes = dict(shot="Medium",vertical_crop="Good",edit_use="Introduction")
        def item(i,score,vector):
            moment = dict(start_us=0,end_us=4000000,frame=0,observed_us=2000000,
                          action="rest",score=score,quality=score,warnings=[])
            return dict(id=i,sha256=str(i)*64,orientation="Horizontal",duration_us=5000000,
                        locations=[dict(camera="test",absolute_path="private/test.mp4")],
                        visual=dict(sample_id=i),center=np.array(vector,np.float32).tobytes(),
                        edit=dict(notes=notes,moments=[moment]))
        items = [item(1,.6,[1,0]),item(2,.8,[1,0]),item(3,.7,[0,1])]
        self.assertEqual([[x["id"] for x in g] for g in editing.groups(items)],[[2,1],[3]])
        with tempfile.TemporaryDirectory(dir=library.workspace()) as tmp:
            work = Path(tmp)
            (work/"database").mkdir()
            (work/"database"/"media.db").touch()
            with catalog.connect(work,True) as db:
                for a in items:
                    catalog.store(db,a,intelligence.key(a),a["center"])
            with patch.object(intelligence,"encode",return_value=np.array([[1,0]])):
                picks = editing.shortlist(work,items,"rest")
                self.assertEqual([a["id"] for a,m in picks],[2])
                self.assertEqual(len(editing.shortlist(work,items,"rest",variety=False)),2)
                self.assertFalse(editing.shortlist(work,items,seconds=6))
            data = editing.manifest(picks)
            self.assertNotIn("private",json.dumps(data))
            self.assertEqual(data["shots"][0]["filename"],"test.mp4")
