import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from media_engine import explore, follow, library, reframe


def clip(i=1):
    return dict(sha256=f"{i:064x}",kind="Video",video=dict(width=3840,height=2160),
                duration_us=8000000,orientation="Horizontal",
                locations=[dict(absolute_path=r"C:\private\sample.mp4",country="Country",
                                place="Place",camera="Camera")])


class ProjectTests(unittest.TestCase):
    def test_complete_catalog(self):
        items=explore.ordered([clip(i) for i in reversed(range(103))])
        book=explore.inventory(items[::-1],"Test")
        self.assertNotIn("private",json.dumps(book))
        pages=[explore.page(items,i,50) for i in (0,50,100)]
        self.assertEqual([p["next_offset"] for p in pages],[50,100,None])
        self.assertEqual(sum([p["items"] for p in pages],[]),book["items"])
        self.assertNotEqual(explore.revision(items[:-1]),book["revision"])
        found,missing=explore.batch(items,[items[-1]["sha256"],"missing",items[0]["sha256"]])
        self.assertEqual(found,[items[-1],items[0]])
        self.assertEqual(missing,["missing"])

    def test_geometry(self):
        a=clip()
        self.assertEqual(reframe.geometry(a),(1215/3840,1))
        self.assertAlmostEqual(sum(reframe.rect(a,1)[::2]),1)
        a["orientation"]="Vertical"
        self.assertEqual(reframe.report(a)["source"],"Native")
        import base64
        im=reframe.unpad(a,base64.b64decode(reframe.jpeg(Image.new("RGB",(768,432)))))
        self.assertEqual(im.size,(243,432))
        self.assertEqual(reframe.preview(a,im,.5)[1].size,im.size)

    def test_partial_window(self):
        a=clip()
        m=dict(start_us=0,end_us=7000000,observed_us=2000000,score=.8)
        a["edit"]=dict(moments=[m])
        self.assertFalse(reframe.suitable(a,m))
        rows=[dict(us=2000000,grade="Strong",focus="Face",position=.2),
              dict(us=6000000,grade="Poor",focus="Scene",position=.8)]
        a["portrait"]=info=reframe.report(a,dict(samples=rows))
        self.assertEqual(info["rating"],"Partial")
        self.assertEqual(info["ranges"][0]["end_us"],4000000)
        self.assertFalse(reframe.suitable(a,m))
        self.assertTrue(reframe.suitable(a,info["ranges"][0]))
        self.assertEqual(reframe.classify([rows[0],dict(rows[1],grade="Strong")]),"Trackable")
        self.assertEqual(reframe.classify([rows[0],rows[0]]),"Excellent")

    def test_manual_by_content(self):
        with tempfile.TemporaryDirectory(dir=library.workspace()) as tmp:
            work=Path(tmp)
            a=clip()
            reframe.decide(work,a,"Approved",.7)
            a["locations"][0]["absolute_path"]="elsewhere.mp4"
            reframe.attach(work,[a])
            self.assertEqual(reframe.position(a,234),.7)
            self.assertTrue(reframe.suitable(a,{}))
            reframe.decide(work,a,"Rejected",.7)
            reframe.attach(work,[a])
            self.assertFalse(reframe.suitable(a,{}))
            reframe.decide(work,a,"Reset",.7)
            reframe.attach(work,[a])
            self.assertEqual(a["portrait"]["rating"],"Unknown")

    def test_moving_texture_and_loss(self):
        base=np.random.default_rng(7).integers(0,256,(120,200),dtype=np.uint8)
        frames=np.stack([np.roll(base,i,axis=1) for i in range(16)])
        path=follow.follow(frames,8,.5,.32,0)
        self.assertEqual(len(path),16)
        self.assertLess(path[0][1],path[-1][1])
        self.assertEqual(follow.follow(frames*0,8,.5,.32,0),[(8,.5)])
