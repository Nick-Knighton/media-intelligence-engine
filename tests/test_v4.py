from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from media_engine import catalog, library, management, photo_ai, refresh, vision


class VersionFour(unittest.TestCase):
    def test_photo(self):
        data=dict.fromkeys(vision.FIELDS,[])
        data.update(description="Mountain ridge",stars=5,use="Opening still",reason="Clear layers")
        model=dict(model="test",options={})
        with patch.object(vision,"request",return_value=dict(message=dict(content=json.dumps(data)))):
            record=photo_ai.analyze(b"preview",model)
        a=dict(photo=record)
        self.assertEqual(catalog.current(a)["description"],"Mountain ridge")
        self.assertEqual(catalog.rating(a),5)
        a["personal"]=dict(rating=1)
        self.assertEqual(catalog.rating(a),1)
        self.assertEqual(catalog.rating_source(a),"Personal")
        a["personal"]["rating"]=0
        self.assertEqual(catalog.rating(a),0)
        data["stars"]=6
        with patch.object(vision,"request",return_value=dict(message=dict(content=json.dumps(data)))):
            with self.assertRaises(ValueError):
                photo_ai.analyze(b"preview",model)

    def test_new_library(self):
        with tempfile.TemporaryDirectory(dir=library.workspace()) as tmp:
            base=Path(tmp)/"workspace"
            source=Path(tmp)/"footage"
            base.mkdir()
            source.mkdir()
            with patch.object(management,"settings",return_value=dict(workspace=str(base))):
                with self.assertRaises(ValueError):
                    management.create_library("bad",str(base))
                index=management.create_library("Example",str(source))
                self.assertEqual(index,1)
                self.assertEqual(management.roots(index),[str(source)])
                self.assertEqual(management.roots(0),[])
                work=management.folder(index)
                self.assertTrue(work.is_relative_to(base))
                self.assertEqual(library.snapshot(work),([],[]))
                self.assertEqual(list(source.iterdir()),[])
                with self.assertRaises(ValueError):
                    management.create_library("example",str(source))

    def test_best(self):
        self.assertEqual(next(iter(refresh.PRESETS)),"Best")
        steps=[row[1] for row in refresh.BEST]
        self.assertLess(steps.index("photo_ai"),steps.index("intelligence"))
        self.assertLess(steps.index("field"),steps.index("reframe"))
        self.assertNotIn("follow",steps)
        self.assertEqual([row[1:] for row in refresh.PRESETS["Photos only"]],
                         [("photo_ai",),("intelligence","--photos-only")])
