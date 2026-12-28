import hashlib
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from media_engine import database, safety, scanner, library, thumbnails, corrections


class Inventory(unittest.TestCase):
    def setUp(self):
        config = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
        self.exe = Path(config["ffprobe"])
        tmp = tempfile.TemporaryDirectory(dir=config["workspace"])
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = database.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_country_and_camera_group(self):
        from media_engine.labels import enrich
        for hint, expected in [
                ("Footage/France - Nov 2026/GoPro", ("France", "", "GoPro")),
                ("Footage/France - Nov 2026/Lyon/A7V/Videos", ("France", "Lyon", "A7V")),
                ("Footage/France - Nov 2026/Air 3/Photos", ("France", "", "Air 3")),
                ("Footage/Spain - May 2025/Madrid/GoPro", ("Spain", "Madrid", "GoPro"))]:
            loc = dict(folder_hint=hint, absolute_path=hint + "/test.jpg")
            tags = {"make":"GoPro", "model":"HERO13 Black"} if hint.endswith("GoPro") else {}
            enrich({"locations":[loc]}, {}, tags)
            self.assertEqual((loc["country"], loc["subplace"], loc["camera"]), expected)
            if tags:
                self.assertEqual(loc["embedded_camera"], "GoPro HERO13 Black")

    def test_camera_aliases(self):
        from media_engine.labels import camera_group, enrich
        for expected, aliases in {
            "A7V":["Sony ILCE-7M5","ILCE-7m5","a7V","Sony A7 V","Sony α7 V"],
            "GoPro":["Go-Pro","GoPro HERO13 Black","HERO 13 Black"],
            "Air 3":["DJI Air 3","Air3"],
            "DJI Mini 4 Pro":["DJI MINI 4 PRO","Mini4Pro"],
            "Insta360 X4":["Insta 360 x4","INSTA360_X4"],
            "iPhone 16 Pro Max":["Apple iPhone 16 Pro Max","iphone16promax"],
        }.items():
            for alias in aliases:
                self.assertEqual(camera_group(alias),expected)
                self.assertEqual(camera_group(expected),expected)
        for distinct in ["Sony ILCE-7RM5","Sony ILCE-7M4","DJI Air 3S","Insta360 X5","iPhone 16 Pro"]:
            self.assertNotIn(camera_group(distinct),["A7V","Air 3","Insta360 X4","iPhone 16 Pro Max"])
        loc = dict(folder_hint="Archive/A7V/Photos",absolute_path="Archive/A7V/Photos/test.jpg")
        enrich({"locations":[loc]}, {}, {"make":"SONY","model":"ILCE-7M5"})
        self.assertEqual(loc["camera"],"A7V")
        self.assertEqual(loc["embedded_camera"],"SONY ILCE-7M5")

    def test_labels(self):
        from media_engine.labels import orientation, folders, camera
        self.assertEqual(camera({"make":"Brand\x00", "model":"One\x00"}, {}), "Brand One")
        self.assertEqual(folders("Archive/Portland/GoPro/Video"), ("GoPro", "Portland"))
        self.assertEqual(folders("Harbor/Action Cam/Photos"), ("Action Cam", "Harbor"))
        self.assertEqual(folders("Footage/Island - Test Footage"), ("", "Island"))
        self.assertEqual(orientation(dict(width=1920, height=1080,
                                         side_data_list=[dict(rotation=-90)])), "Vertical")
        self.assertEqual(orientation(dict(width=720, height=720)), "Square")

    @patch.object(safety, "require_readonly")
    def test_photo(self, _):
        from PIL import Image
        folder = self.root / "Harbor" / "Action Cam" / "Photos"
        folder.mkdir(parents=True)
        path = folder / "test.JPG"
        exif = Image.Exif()
        exif[272], exif[274] = "Model X", 6
        Image.new("RGB", (200, 100)).save(path, exif=exif)
        original = path.read_bytes()
        out = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(out.cleanup)
        work = Path(out.name)
        (work / "database").mkdir()
        db = database.connect(work / "database" / "media.db")
        try:
            self.assertEqual(scanner.scan(db, self.root, self.exe)[1], {"indexed": 1})
        finally:
            db.close()
        item = library.snapshot(work)[0][0]
        self.assertEqual((item["kind"], item["orientation"]), ("Photo", "Vertical"))
        loc = item["locations"][0]
        self.assertEqual((loc["camera"], loc["place"]), ("Model X", "Harbor"))
        self.assertEqual(thumbnails.generate(self.root, work, self.exe.with_name("ffmpeg.exe"))["created"], 1)
        with Image.open(work / "thumbnails" / (item["sha256"] + ".jpg")) as image:
            self.assertGreater(image.height, image.width)
        self.assertEqual(original, path.read_bytes())

    @patch.object(safety, "require_readonly")
    def test_offline_labels_and_moves(self, _):
        from PIL import Image
        from media_engine.labels import folders
        self.assertEqual(folders("Footage/Island - Nov 2026/A7V/Videos"), ("A7V", "Island"))
        source = self.root / "Harbor"
        source.mkdir()
        a = source / "first.jpg"
        Image.new("RGB", (20, 40)).save(a)
        out = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(out.cleanup)
        work = Path(out.name)
        (work / "database").mkdir()
        db = database.connect(work / "database" / "media.db")
        self.addCleanup(db.close)

        def scan(verify=False):
            return scanner.scan(db, self.root, self.exe, verify)[1]

        self.assertEqual(scan()["indexed"], 1)
        original = library.snapshot(work)[0][0]
        b = self.root / "New place" / "renamed.jpg"
        b.parent.mkdir()
        a.rename(b)
        with patch.object(scanner, "sha256", side_effect=AssertionError), \
             patch.object(scanner.metadata, "execute", side_effect=AssertionError), \
             patch.object(safety, "open_media", side_effect=AssertionError):
            corrections.update(db, str(source), folder=True, camera="Alternate")
            corrections.update(db, original["sha256"], place="Lake")
            changed = library.snapshot(work)[0][0]
            self.assertEqual(changed["locations"][0]["camera"], "Alternate")
            self.assertEqual(changed["locations"][0]["place"], "Lake")
            self.assertEqual(changed["locations"][0]["last_seen_at"],
                             original["locations"][0]["last_seen_at"])
            self.assertEqual(len(library.snapshot(work)[1]), 1)
        with patch.object(scanner, "sha256", side_effect=AssertionError):
            scan()
        item = library.snapshot(work)[0][0]
        self.assertEqual(item["sha256"], original["sha256"])
        self.assertEqual(len(item["history"]), 2)
        self.assertEqual(len(item["locations"]), 1)
        self.assertEqual(item["locations"][0]["absolute_path"], str(b))
        self.assertEqual(item["locations"][0]["place"], "Lake")
        # Keep observations intact if a directory cannot be enumerated.
        with patch.object(Path, "iterdir", side_effect=PermissionError("offline")):
            self.assertEqual(scan()["inaccessible"], 1)
        self.assertEqual(library.snapshot(work)[0][0]["locations"][0]["status"], "available")
        corrections.update(db, str(b), place="")
        refreshed = library.snapshot(work)[0][0]["locations"][0]
        self.assertEqual(refreshed["place"], "New place")
        self.assertEqual(refreshed["camera"], "Alternate")
        # Simulate an unrecognized volume. A new identity always requires a digest.
        db.execute("UPDATE file_locations SET volume_id='99999999999999'")
        db.commit()
        with patch.object(scanner, "sha256", wraps=scanner.sha256) as hashing:
            scan()
            hashing.assert_called_once()
        self.assertEqual(len(library.snapshot(work)[0]), 1)

    def test_embedded_raw_preview(self):
        from io import BytesIO
        from struct import pack
        from PIL import Image
        from media_engine.photos import arw

        jpeg = BytesIO()
        Image.new("RGB", (40, 20)).save(jpeg, "JPEG")
        def directory(entries):
            return (pack("<H", len(entries)) +
                    b"".join(pack("<HHII", tag, 4, 1, value) for tag, value in entries) +
                    pack("<I", 0))
        header = b"II*\x00" + pack("<I", 8)
        main = directory([(274, 6), (330, 62), (513, 92), (514, len(jpeg.getvalue()))])
        raw = directory([(256, 400), (257, 200)])
        handle = BytesIO(header + main + raw + jpeg.getvalue())
        _, info = arw(handle)
        self.assertEqual(info["streams"][0]["width"], 400)
        with Image.open(BytesIO(arw(handle, preview=True))) as preview:
            self.assertEqual(preview.size, (20, 40))

    def test_overlap(self):
        sub = self.root / "child"
        sub.mkdir()
        for pair in [(sub, self.root), (self.root, sub), (sub, sub)]:
            with self.assertRaises(ValueError):
                safety.validate(*pair)

    def test_writable_rejected(self):
        with self.assertRaises(PermissionError):
            safety.require_readonly(self.root)
        with patch.object(safety, "permissions", side_effect=[0x120089, 0x40]):
            with self.assertRaises(PermissionError):
                safety.require_readonly(self.root)

    def test_share_lock(self):
        file = self.root / "disposable.mp4"
        file.write_bytes(b"fixture")
        with safety.open_media(file):
            with self.assertRaises(PermissionError):
                file.open("ab").close()
            with self.assertRaises(PermissionError):
                file.rename(self.root / "renamed")
            with self.assertRaises(PermissionError):
                file.unlink()

    @patch.object(safety, "require_readonly")
    def test_inventory(self, _):
        # Only disposable generated fixtures use a mocked ACL gate.
        import subprocess
        folder = self.root / "Example City"
        folder.mkdir()
        a = folder / "one.MP4"
        b = folder / "two.mov"
        subprocess.run([str(self.exe.with_name("ffmpeg.exe")), "-nostdin", "-v", "error",
                        "-f", "lavfi", "-i", "color=size=64x48:rate=30", "-t", "1",
                        "-c:v", "mpeg4", str(a)], check=True)
        original = a.read_bytes()
        b.write_bytes(original)
        (folder / "note.txt").touch()
        def scan(verify=False):
            return scanner.scan(self.db, self.root, self.exe, verify)[1]
        self.assertEqual(scan(), dict(indexed=1, duplicate=1, unsupported=1))
        # Snapshot and preview a separate, disposable on-disk copy of the test DB.
        out = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(out.cleanup)
        work = Path(out.name)
        (work / "database").mkdir(parents=True)
        db = database.connect(work / "database" / "media.db")
        self.db.backup(db)
        db.close()
        items, runs = library.snapshot(work)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0]["locations"]), 2)
        self.assertEqual(len(runs), 1)
        def render():
            return thumbnails.generate(folder, work, self.exe.with_name("ffmpeg.exe"))
        with patch.object(thumbnails, "sha256", return_value="0"*64):
            self.assertEqual(render()["failed"], 1)
        self.assertEqual(render()["created"], 1)
        self.assertTrue(library.thumbnail(work, items[0]["sha256"]))
        with patch.object(thumbnails, "extract", side_effect=AssertionError):
            self.assertEqual(render()["cached"], 1)
        row = self.db.execute("SELECT * FROM media_assets").fetchone()
        self.assertEqual(row["sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(row["duration_us"], 1000000)
        self.assertEqual(self.db.execute("SELECT width FROM media_streams").fetchone()[0], 64)
        with patch.object(scanner, "sha256", side_effect=AssertionError):
            self.assertEqual(scan()["unchanged"], 2)
        self.assertEqual(scan(True)["unchanged"], 2)
        self.assertEqual(original, a.read_bytes())
        b.write_bytes(original + b"padding")
        self.assertEqual(scan(True)["changed"], 1)
        a.write_bytes(b"bad media")
        self.assertEqual(scan()["probe_failed"], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM media_assets").fetchone()[0], 2)
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
