from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch,Mock

import numpy as np

from media_engine import (api,catalog,database,field,geo,jobs,library,
                          management,motion,refresh,retrieval,speech,tracking)


class Project(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(dir=library.workspace())
        self.addCleanup(folder.cleanup)
        self.work=Path(folder.name)
        (self.work/"database").mkdir()
        with closing(database.connect(self.work/"database"/"media.db")):
            pass

    def test_backup_restore_isolated(self):
        management.put(self.work,"queries",["sunset"])
        copy=management.backup(self.work)
        management.put(self.work,"queries",["lake"])
        restored=management.backup(self.work,copy)
        self.assertEqual(management.read(restored,"queries"),["sunset"])
        self.assertEqual(management.read(self.work,"queries"),["lake"])
        self.assertEqual(library.snapshot(restored),([],[]))
        with self.assertRaises(FileExistsError):
            management.snapshot_pair(self.work,restored)

    def test_sources(self):
        with patch.object(management,"registry",return_value=[dict(workspace=str(self.work))]):
            with self.assertRaises(ValueError):
                management.register(self.work,self.work/"database")

    def test_speech_gate(self):
        decode=Mock(return_value=[])
        clip=dict(streams=[dict(stream_type="audio")])
        frames=[dict(jpeg=b"fake")]*3
        with patch.object(speech,"large_face",side_effect=[True,False,False]):
            self.assertFalse(speech.analyze(clip,frames,decode)["opened"])
        with patch.object(speech,"large_face",return_value=True):
            self.assertFalse(speech.analyze(dict(streams=[]),frames,decode)["opened"])
            decode.assert_not_called()
            self.assertFalse(speech.analyze(clip,frames,decode)["talking_head"])
            decode.return_value=[dict(start=0,end=1,text="Testing")]
            self.assertTrue(speech.analyze(clip,frames,decode)["talking_head"])

    def test_geometry(self):
        row=dict(animal="bird",box=[100,100,400,400])
        data=field.track([[row],[dict(row,box=[120,100,420,400])],[],[row]],[0,1000000,2000000,3000000])
        self.assertEqual([r["subjects"][0]["track"] for r in data if r["subjects"]],[1,1,2])
        points=tracking.follow([np.zeros((144,256),np.uint8)]*5,data)
        self.assertEqual(points[0][2:4],[.25,.25])
        self.assertFalse(field.track([[dict(row,box=[2,2,1,1])]],[0])[0]["subjects"])

    def test_motion(self):
        rows=[[100,0,0]]*12+[[2,.5,8]]*6+[[100,0,0]]*12
        result=motion.analyze(dict(hz=6,rows=rows),"120/1",5000000)
        self.assertEqual(result["slowdown"],5)
        self.assertEqual(result["intervals"]["Possible focus dips"],[[2,3]])
        self.assertEqual(result["intervals"]["Clear stretches"],[[0,2],[3,5]])

    def test_combined_search(self):
        a=dict(id=1,sha256="a"*64,locations=[dict(camera="Camera",country="France",place="City",
            embedded_camera="",absolute_path="photo.jpg")],orientation="Horizontal",kind="Video",
            format_name="",streams=[],duration_us=5000000,personal=dict(notes="Otter"))
        b=dict(a,id=2,sha256="b"*64,personal={})
        c=dict(b,id=3,sha256="c"*64)
        with catalog.connect(self.work,True) as db:
            for item,vector in [(b,[1,0]),(c,[0,1])]:
                catalog.store(db,item,"siglip2-75de2d55-v1:thumbnail",np.array(vector,np.float32).tobytes())
        with patch("media_engine.intelligence.encode",return_value=np.array([[1,0]])):
            hits=retrieval.search(self.work,[a,b,c],"horizontal otter in France at least 3 seconds")
            self.assertEqual([x["id"] for x in hits],[1,2])
        self.assertFalse(retrieval.filters([a],minimum_seconds=6))
        self.assertFalse(retrieval.filters([dict(a,personal=dict(rejected=True))]))
        self.assertTrue(library.matches(dict(a,speech=dict(talking_head=True,segments=[dict(text="hello")])),
                                        "talking head hello"))

    def test_gps(self):
        self.assertEqual(geo.gps({"location":"+41.5-071.25/"}),(41.5,-71.25))
        self.assertIsNone(geo.gps({"location":"-98.5+190.25/"}))
        self.assertEqual(geo.gps({"location":geo.exif_gps({1:"S",2:(1,30,0),3:"E",4:(15,0,0)})}),(-1.5,15))

    def test_recovery(self):
        plan=[["source","Scanning files","restricted","scan"]]
        engine=refresh.Engine()
        with patch.object(management,"folder",return_value=self.work),patch.object(management,"roots",return_value=["source"]):
            with patch.object(refresh,"command",side_effect=RuntimeError("Interrupted")):
                engine.batch(0,[0],"Standard",0,False,plan)
            self.assertEqual(management.read(self.work,"pending"),plan)
            with patch.object(refresh,"command",return_value=[]):
                engine.batch(0,[0],"Standard",0,False,plan)
            self.assertFalse(management.read(self.work,"pending"))
        refresh.job_env.set({})

    def test_api_defaults(self):
        with self.assertRaises(ValueError):
            api.create(self.work,"")
        with self.assertRaises(ValueError):
            api.Query(limit=9999)
        with self.assertRaises(ValueError):
            api.Query(path="arbitrary")
        self.assertNotIn(("Wildlife tracks","field"),refresh.STAGES)
        self.assertIn(("Wildlife tracks","field"),refresh.PRESETS["Deep"])
