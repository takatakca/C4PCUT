import io
from pathlib import Path
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import engine
import main_render
from render_queue import Cancelled, RenderQueue
import server
import usage


class RenderRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ledger = usage.Ledger(self.root, 2)
        self.queue = RenderQueue()
        self.addCleanup(self.queue.shutdown)

    def job(self, key, root=None):
        folder = (root or self.root) / (key * 32)
        folder.mkdir()
        return {"folder": folder, "clips": engine.segments(1, []),
                "metadata": {"duration": 1, "audio": False, "width": 160, "height": 120}}

    def start_blocker(self):
        started = threading.Event()

        def block(cancel, progress):
            started.set()
            if cancel.wait(30):
                raise Cancelled()
            raise AssertionError("Missing cancellation")

        self.queue.submit("blocker", block)
        self.assertTrue(started.wait(3))

    def test_cancelled_and_rejected_requests_never_replay(self):
        self.start_blocker()
        job = self.job("a")
        render = main_render.MainRender(job, {"clips": [0]}, None)
        ident = render.submit(self.queue, self.ledger, None)
        with self.assertRaises(ValueError):
            render.submit(self.queue, self.ledger, None)
        self.assertEqual(len(self.ledger.waiting()), 1)
        self.assertEqual(self.ledger.summary()["attempted_seconds"], 1)
        with patch.object(self.ledger, "finish", side_effect=OSError("disk busy")):
            with self.assertRaises(OSError):
                self.queue.cancel(ident)
        self.assertEqual(self.queue.status(ident)["status"], "queued")
        self.assertEqual(self.queue.cancel(ident), "cancelled")
        again = usage.Ledger(self.root, 2)
        self.assertEqual(again.waiting(), [])
        self.assertEqual(main_render.previous_status(again, self.root, ident)["status"], "cancelled")
        self.assertEqual(again.summary()["attempted_seconds"], 1)

    def test_worker_start_failure_does_not_charge_or_poison_queue(self):
        render = main_render.MainRender(self.job("a"), {"clips": [0]}, None)
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("busy")):
            with self.assertRaises(RuntimeError):
                render.submit(self.queue, self.ledger, None)
        self.assertEqual(self.ledger.summary()["attempted_seconds"], 0)
        self.assertFalse(self.queue.busy())
        self.start_blocker()

    def test_claim_storage_failure_keeps_snapshot_and_working_media_locked(self):
        render = main_render.MainRender(self.job("a"), {"clips": [0]}, None)
        attempted = threading.Event()

        def unavailable(ident):
            attempted.set()
            raise OSError("temporarily unavailable")

        with patch.object(self.ledger, "claim", unavailable):
            ident = render.submit(self.queue, self.ledger, None)
            self.assertTrue(attempted.wait(3))
            self.assertTrue(self.queue.busy())
            self.assertEqual(self.queue.status(ident)["status"], "queued")
            self.assertEqual(self.ledger.waiting()[0][1], ident)
            self.queue.cancel(ident)
        self.assertEqual(self.ledger.waiting(), [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_restart_preserves_unsaved_edit_and_attempt_quota(self):
        job = self.job("b")
        folder = job["folder"]
        engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=160x120:r=30:d=1",
                    "-threads", "2", "-c:v", "libx264", "-f", "mp4", str(folder / "source.media")])
        first = self.job("a")
        previous = first["folder"] / "export.mp4"
        previous.write_bytes(b"previous")
        entered = threading.Event()

        def block(*args, **kwargs):
            entered.set()
            if kwargs["cancel"].wait(30):
                raise Cancelled()
            raise AssertionError("Did not stop worker")

        with patch.object(engine, "render", side_effect=block):
            running = main_render.MainRender(first, {"clips": [0]}, None)
            first_id = running.submit(self.queue, self.ledger, None)
            self.assertTrue(entered.wait(3))
            render = main_render.MainRender(job, {"clips": [0], "edits": {"0": {"end": .5}},
                                                 "cues": [{"start": 0, "end": .5, "text": "Reprise"}]}, None)
            second_id = render.submit(self.queue, self.ledger, None)
            # Simulate a stopped process. Its final callback cannot reach the ledger.
            with patch.object(self.ledger, "finish"):
                self.queue.shutdown(preserve_pending=True)
        again = usage.Ledger(self.root, 2)
        self.assertEqual(again.summary()["remaining_seconds"], 0)
        self.assertEqual(main_render.previous_status(again, self.root, first_id)["reason"], "interrupted")
        self.assertEqual(previous.read_bytes(), b"previous")
        self.assertEqual([row[1] for row in again.waiting()], [second_id])
        new_queue = RenderQueue()
        self.addCleanup(new_queue.shutdown)
        host = SimpleNamespace(storage=self.root, ledger=again, workspaces=None, studio_gateway=None)
        main_render.recover(host, new_queue)
        deadline = time.monotonic() + 45
        while new_queue.busy() and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertEqual(new_queue.status(second_id)["status"], "completed")
        self.assertAlmostEqual(engine.probe(folder / "export.mp4")["duration"], .5, delta=.06)
        self.assertIn("Reprise", (folder / "export.srt").read_text())
        self.assertEqual(again.summary()["attempted_seconds"], 2)
        final = usage.Ledger(self.root, 2)
        self.assertEqual(final.waiting(), [])
        self.assertEqual(main_render.previous_status(final, self.root, second_id)["status"], "completed")
        self.assertEqual(final.summary()["outcomes"]["completed"]["attempts"], 1)
        final.forget_export(folder.name)
        self.assertIsNone(final.last_export(second_id))
        self.assertEqual(final.summary()["attempted_seconds"], 2)

    def test_workspace_recovery_is_scoped_and_missing_media_fails_closed(self):
        spaces = {}
        for slug in ("alpha", "beta"):
            root = self.root / slug
            root.mkdir()
            spaces[slug] = SimpleNamespace(storage=root, slug=slug, ledger=usage.Ledger(root), policy=None)
            self.job("a", root)
        alpha, beta = spaces.values()
        ident = alpha.ledger.reserve("a" * 32, "main", 1, snapshot='{"version":1,"plan":null}')
        host = SimpleNamespace(storage=self.root, ledger=None, workspaces=spaces, studio_gateway=None)
        with self.assertLogs(level="WARNING"):
            main_render.recover(host, self.queue)
        self.assertEqual(main_render.previous_status(alpha.ledger, alpha.storage, ident)["status"], "failed")
        with self.assertRaises(KeyError):
            main_render.previous_status(beta.ledger, beta.storage, ident)
        self.assertEqual(beta.ledger.summary()["attempted_seconds"], 0)
        self.assertFalse(self.queue.busy())

    def test_previous_pair_survives_partial_publication(self):
        folder = self.job("c")["folder"]
        (folder / "export.mp4").write_bytes(b"old movie")
        (folder / "export.srt").write_bytes(b"new subtitles")
        (folder / "previous.srt").write_bytes(b"old subtitles")
        (folder / "rendering.mp4").write_bytes(b"new movie")
        (folder / "publishing").touch()
        with patch.object(Path, "unlink", side_effect=OSError("interrupted rollback")):
            with self.assertRaises(OSError):
                main_render.reconcile_output(folder)
        self.assertEqual((folder / "export.srt").read_bytes(), b"old subtitles")
        main_render.reconcile_output(folder)
        self.assertEqual((folder / "export.mp4").read_bytes(), b"old movie")
        self.assertEqual((folder / "export.srt").read_bytes(), b"old subtitles")
        self.assertFalse((folder / "rendering.mp4").exists())

    def test_storage_is_exclusive_until_released(self):
        with server.exclusive_storage(self.root):
            with self.assertRaises(SystemExit):
                with server.exclusive_storage(self.root):
                    self.fail("A second server acquired the same storage")
        with server.exclusive_storage(self.root):
            self.assertEqual(self.ledger.waiting(), [])

    def test_stream_is_pinned_before_sending_headers(self):
        movie = self.root / "export.mp4"
        movie.write_bytes(b"old")
        replacement = self.root / "rendering.mp4"
        replacement.write_bytes(b"a longer movie")
        headers = {}
        handler = SimpleNamespace(wfile=io.BytesIO(), security_headers=lambda: None,
                                  send_response=lambda code: self.assertEqual(code, 200),
                                  send_header=headers.__setitem__,
                                  end_headers=lambda: replacement.replace(movie))
        server.Handler.file(handler, movie, "video/mp4", True)
        self.assertEqual(headers["Content-Length"], "3")
        self.assertEqual(handler.wfile.getvalue(), b"old")

    def test_missing_artifact_invalidates_historical_success(self):
        folder = self.job("b")["folder"]
        ident = self.ledger.reserve(folder.name, "main", 1, snapshot="{}", captions=True)
        self.ledger.claim(ident)
        self.ledger.finish(ident, "completed")
        (folder / "export.mp4").write_bytes(b"video")
        state = main_render.previous_status(self.ledger, self.root, ident)
        self.assertEqual(state["reason"], "missing_output")
        self.assertIsNone(state["result"])

    def test_failed_rollback_is_retried_before_next_encode(self):
        job = self.job("c")
        folder = job["folder"]
        (folder / "export.mp4").write_bytes(b"original")
        (folder / "export.srt").write_bytes(b"new")
        (folder / "previous.srt").write_bytes(b"original")
        (folder / "rendering.mp4").write_bytes(b"partial")
        (folder / "publishing").touch()
        render = main_render.MainRender(job, {"clips": [0]}, None)
        with patch.object(render, "encode", side_effect=ValueError("invalid media")):
            with self.assertRaises(ValueError):
                render.render(threading.Event(), lambda p: None)
        self.assertEqual((folder / "export.srt").read_bytes(), b"original")
        self.assertEqual((folder / "export.mp4").read_bytes(), b"original")
        self.assertFalse((folder / "publishing").exists())
