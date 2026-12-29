from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from media_engine import creative, library, management, projects, refresh


class Projects(unittest.TestCase):
    def setUp(self):
        probe=management.settings()["ffprobe"]
        self.ffmpeg=Path(probe).with_name("ffmpeg.exe")
        tmp=tempfile.TemporaryDirectory(dir=library.workspace())
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.code=Path.cwd()
        for name in ("app","master","footage"):
            (self.base/name).mkdir()
        os.chdir(self.base/"app")
        self.addCleanup(os.chdir,self.code)
        Path("config.toml").write_text(
            f"workspace='{self.base/'master'}'\nffprobe='{probe}'\n"
            f"[refresh]\nsource='{self.base/'footage'}'\n[projects]\n"
            f"root='{self.base/'projects'}'\ncreative='{self.base/'creative'}'\n",encoding="utf8")
        self.data=projects.create("First","Short form","First brief",30,"9:16")
        self.pid=self.data["id"]
        self.folder=projects.folder_for(self.pid)

    def test_scope(self):
        second=projects.create("Other","Long form","Other brief",600,"16:9")
        item=dict(sha256="a"*64,kind="Video",locations=[dict(absolute_path="first.mp4")])
        with patch.object(projects,"style",return_value="New"):
            saved=projects.select(self.data,item)
            self.assertNotEqual(saved["style"],"New")
        self.assertFalse(projects.load(second["id"])["selections"])
        self.assertNotIn("## Long form",projects.context(self.pid,[])["style"])
        with self.assertRaises(ValueError):
            projects.save(self.data)
        with self.assertRaises(ValueError):
            projects.create("../escape","Short form","",30,"9:16")
        with self.assertRaises(ValueError):
            projects.separate(self.base/"footage"/"nested")
        with self.assertRaises(ValueError):
            management.source_folder(self.folder/"References")
        self.assertEqual(projects.context(self.pid,[item])["selections"][0]["current_name"],"first.mp4")

    def test_style_snapshot(self):
        guide=self.base/"guide.md"
        guide.write_text("Earlier",encoding="utf8")
        with patch.object(projects,"GUIDE",guide):
            item=projects.create("Snapshot","Short form","",12,"9:16")
            projects.save_style("Earlier","Changed")
            self.assertEqual(projects.load(item["id"])["style"],"Earlier")
            self.assertEqual(projects.style(),"Changed")
            with self.assertRaises(ValueError):
                projects.save_style("Earlier","Stale")

    def test_worker(self):
        src=self.folder/"References"
        photo=src/"Graphics"/"graphic.png"
        Image.new("RGBA",(240,240),(30,60,90,90)).save(photo)
        video=src/"Videos"/"sample.mp4"
        subprocess.run([str(self.ffmpeg),"-nostdin","-v","error","-f","lavfi","-i",
                        "color=red:s=320x180:r=30:d=1","-f","lavfi","-i",
                        "color=blue:s=320x180:r=30:d=1","-filter_complex","concat=n=2:v=1:a=0",
                        "-c:v","mpeg4",str(video)],check=True)
        before={p:p.read_bytes() for p in (photo,video)}
        job=refresh.Engine()
        job.ident="fixture"
        job.state=refresh.State(running=True)
        job.batch("project:"+self.pid,[0,1],"Reference index",0,False,None)
        self.assertFalse(job.state.error,job.state.error)
        rows=creative.records(self.pid)
        self.assertEqual(len(rows),2)
        self.assertTrue(next(r for r in rows if r["kind"]=="Graphic")["alpha_channel"])
        movie=next(r for r in rows if r["kind"]=="Video")
        self.assertEqual(movie["timing"]["shots"],2)
        work=self.folder/"Intelligence"
        creative.annotate(work,movie,0,500000,"fast opening","Hook")
        with self.assertRaises(ValueError):
            creative.annotate(work,movie,0,9000000,"bad","Hook")
        self.assertEqual(before,{p:p.read_bytes() for p in before})
        moved=self.folder.parent/"moved"
        self.folder.rename(moved)
        projects.reopen(moved)
        self.assertTrue(any(r["notes"] for r in creative.records(self.pid)))
        self.assertEqual(creative.records("shared"),[])
        creative.promote(self.pid,movie,True)
        second=projects.create("Second","Short form","",30,"9:16")
        self.assertFalse(projects.context(second["id"],[])["shared_assets"])
        second["shared"]=[movie["sha256"]]
        projects.save(second)
        result=projects.context(second["id"],[])["shared_assets"]
        self.assertEqual(result[0]["notes"],[])
        creative.promote(self.pid,movie,False)
        self.assertEqual(projects.context(second["id"],[])["missing_shared"],second["shared"])
