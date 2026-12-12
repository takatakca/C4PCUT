"""Bounded simultaneous private exports across independent workspaces."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import engine
from main_render import MainRender
from render_queue import RenderQueue
from usage import Ledger
from workspaces import MAX_WORKSPACES


class PrivateLoadTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_concurrent_workspace_exports_charge_only_admitted_jobs(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        fixture = root / "fixture.mp4"
        engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=blue:s=160x120:r=30:d=1", "-threads", "2", "-c:v", "libx264", str(fixture)])
        metadata = engine.probe(fixture)
        queue = RenderQueue(capacity=3)
        self.addCleanup(queue.shutdown)
        release = threading.Event()
        self.addCleanup(release.set)
        start = threading.Barrier(MAX_WORKSPACES, timeout=15)

        class GatedRender(MainRender):
            def render(self, cancel, progress):
                # Keep all admitted jobs active until every submitter has returned.
                if not release.wait(30):
                    raise TimeoutError("Submission burst did not finish")
                return super().render(cancel, progress)

        # Use the same project ID in every workspace to exercise scoped admission.
        project = "a" * 32
        ledgers = {}
        for index in range(MAX_WORKSPACES):
            scope = f"studio-{index}"
            folder = root / scope / project
            folder.mkdir(parents=True)
            shutil.copyfile(fixture, folder / "source.media")
            ledgers[scope] = Ledger(folder.parent, limit=1)

        def submit(scope):
            job = {"folder": root / scope / project, "metadata": metadata, "clips": engine.segments(1, [])}
            render = GatedRender(job, {"clips": [0], "cues": [{"start": 0, "end": .5, "text": scope}]}, None)
            ledger = ledgers[scope]
            with patch.object(ledger, "reserve", wraps=ledger.reserve) as reserve:
                start.wait()
                try:
                    ident = render.submit(queue, ledger, scope)
                except ValueError as error:
                    self.assertIn("queue full", str(error))
                    reserve.assert_not_called()
                    return None
                reserve.assert_called_once()
                return ident

        with ThreadPoolExecutor(max_workers=MAX_WORKSPACES) as pool:
            results = dict(zip(ledgers, pool.map(submit, ledgers)))
        admitted = {scope: ident for scope, ident in results.items() if ident}
        self.assertEqual(len(admitted), 3)
        for scope, ident in admitted.items():
            foreign = next(other for other in admitted if other != scope)
            with self.assertRaises(KeyError):
                queue.status(ident, foreign)
            with self.assertRaises(KeyError):
                queue.cancel(ident, foreign)
            self.assertIsNone(ledgers[foreign].last_export(ident))

        release.set()
        deadline = time.monotonic() + 45
        while queue.busy() and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertFalse(queue.busy())
        for scope, ledger in ledgers.items():
            folder = root / scope / project
            accepted = scope in admitted
            self.assertEqual(ledger.waiting(), [])
            self.assertEqual(ledger.summary()["attempted_seconds"], int(accepted))
            self.assertEqual((folder / "export.mp4").exists(), accepted)
            self.assertEqual((folder / "export.srt").exists(), accepted)
            if accepted:
                self.assertEqual(queue.status(admitted[scope], scope)["status"], "completed")
                self.assertEqual(ledger.summary()["outcomes"], {"completed": {"attempts": 1, "seconds": 1}})
                self.assertIn(scope, (folder / "export.srt").read_text(encoding="utf-8"))
                self.assertAlmostEqual(engine.probe(folder / "export.mp4")["duration"], 1, delta=.06)
