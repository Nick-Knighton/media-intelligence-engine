from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from media_engine import catalog, details, intelligence, library, vision


def clip(groups):
    result = {field:[] for field in vision.FIELDS}
    result.update(description="Swimming",animals=groups)
    return dict(sha256="b"*64,visual=dict(sample_id=1,result=result),kind="Video",
                format_name="mov",orientation="Horizontal",locations=[],streams=[])


class Catalog(unittest.TestCase):
    def test_card_species_uses_detail_threshold(self):
        item = clip(["gorilla"])
        self.assertEqual(details.species_label(item),"Pending")
        name = "Eastern gorilla (Gorilla beringei)"
        for frames,votes in [(0,0),(1,1),(4,2)]:
            item["species"] = dict(frames=frames,votes={name:votes})
            self.assertEqual(details.species_label(item),"Inconclusive")
        item["species"] = dict(frames=3,votes={name:2})
        self.assertEqual(details.species_label(item),"Eastern gorilla · Suggested")
        item["review"] = dict(data={"animals":[]})
        self.assertEqual(details.species_label(item),"—")

    def test_photo_species_single_image(self):
        item=dict(kind="Photo",photo={"result":{"animals":["fish"]}})
        self.assertEqual(details.species_label(item),"Pending")
        item["species"]=dict(frames=0,votes={})
        self.assertEqual(details.species_label(item),"Inconclusive")
        item["species"]=dict(frames=1,votes={"Pacific barracuda (Sphyraena argentea)":1})
        self.assertEqual(details.species_label(item),"Pacific barracuda · Suggested")
        item["personal"]={"species":["reef fish"]}
        self.assertEqual(details.species_label(item),"Reef fish · Confirmed")

    def test_dates(self):
        self.assertEqual(details.date("2025-02-04T00:09:23Z"),"FEB 4, 2025 · 12:09 AM UTC")
        self.assertEqual(details.date("2025:05:24 13:06:00"),"MAY 24, 2025 · 1:06 PM")
        self.assertTrue(details.date("2025-12-02T12:45:00-05:00").endswith("12:45 PM UTC-05:00"))

    @patch.object(intelligence,"identify")
    @patch.object(intelligence,"encode")
    def test_gate(self,encode,identify):
        for groups in ([],["person"],["people"],["no animals"],["landscape"]):
            self.assertIsNone(intelligence.analyze(clip(groups),[1],None))
        encode.assert_not_called()
        encode.return_value = np.array([[1,0],[0,1],[0,1],[0,1],[0,1],[0,1]])
        intelligence.analyze(clip(["fish"]),[1],np.array([[0,1]]))
        identify.assert_not_called()
        intelligence.analyze(clip(["fish"]),[1,2],np.eye(2))
        identify.assert_called_once_with([1],["fish"])

    def test_group(self):
        gorilla = ["Animalia","","Mammalia","","","Gorilla","beringei"]
        self.assertTrue(intelligence.compatible(["gorilla"],gorilla))
        self.assertFalse(intelligence.compatible(["fish"],gorilla))
        goby = ["Animalia","Chordata","","Perciformes","Gobiidae","Elacatinus","chancei"]
        self.assertTrue(intelligence.compatible(["fish"],goby))

    def test_review_and_rank(self):
        with tempfile.TemporaryDirectory(dir=library.workspace()) as folder:
            work = Path(folder)
            a = clip(["fish"])
            data = dict(catalog.current(a),animals=[],subjects=["swimmer"])
            catalog.save(work,[(a,"Corrected",data)])
            new = clip(["fish"])
            new["visual"]["sample_id"] = 2
            catalog.attach(work,[new])
            self.assertFalse(catalog.animals(new))
            self.assertTrue(library.matches(new,"swimmer"))
            self.assertFalse(library.matches(new,"fish"))
            catalog.save(work,[(new,"Reset",None)])
            b = dict(clip([]),sha256="a"*64)
            catalog.attach(work,[a,b])
            self.assertEqual(catalog.animals(a),["fish"])
            with catalog.connect(work,True) as db:
                for item, features in [(a,[[0,1]]),(b,[[0,1],[1,0]])]:
                    intelligence_profile = intelligence.key(item)
                    catalog.store(db,item,intelligence_profile,np.array(features,np.float32).tobytes())
            with patch.object(intelligence,"encode",return_value=np.array([[1,0]])):
                self.assertEqual(intelligence.rank(work,[a,b],"animal"),[b,a])
