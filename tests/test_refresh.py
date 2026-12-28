import unittest
from unittest.mock import patch
from pathlib import Path
from streamlit.testing.v1 import AppTest
from media_engine import refresh, library


class Refresh(unittest.TestCase):
    def test_stages_and_duplicate_click(self):
        job = refresh.Engine()
        seen = []

        def command(*args):
            seen.append(args)
            yield 1,2
            self.assertFalse(job.start())
            self.assertAlmostEqual(job.state.progress,(len(seen)-0.5)/len(refresh.STAGES))

        with patch.object(refresh,"command",command):
            job.run()
        self.assertEqual(seen,[tuple(s[1:]) for s in refresh.STAGES])
        self.assertFalse(job.state.running)
        self.assertEqual(job.state.progress,1)

    def test_failure(self):
        job = refresh.Engine()
        with patch.object(refresh,"command",side_effect=RuntimeError("Scan failed")) as call:
            job.run()
        call.assert_called_once_with("restricted","scan")
        self.assertFalse(job.state.running)
        self.assertEqual(job.state.error,"Scan failed")

    def test_sidebar(self):
        job = refresh.Engine()
        runs = [dict(started_at="2025-02-04 00:03:00",completed_at="2025-02-04 00:06:00",status="complete")]
        with patch.object(refresh,"engine",job), patch.object(refresh,"configured",return_value=True), \
             patch.object(library,"workspace",return_value=Path.cwd()), \
             patch.object(library,"snapshot",return_value=([],runs)), patch.object(refresh,"Thread"):
            app = AppTest.from_file(str(Path("src/media_engine/browser.py").resolve()),default_timeout=20).run()
            self.assertTrue(any("media.db" in t.value for t in app.sidebar.text))
            self.assertTrue(any("FEB 4, 2025 · 12:06 AM UTC" in t.value for t in app.sidebar.text))
            app.sidebar.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.sidebar.button[0].disabled)
            self.assertTrue(app.get("progress"))
            job.state = refresh.State(False,1,"Refresh complete",generation=1)
            app.run()
            self.assertFalse(app.sidebar.button[0].disabled)
