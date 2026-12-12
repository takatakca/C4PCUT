"""Real encodes across process boundaries without production storage or credentials."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import audio_library
import clipper
import engine
from main_render import MainRender
from render_queue import Cancelled
import render_worker as worker
import video_library


ROOT = Path(__file__).resolve().parents[1]


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / ("a" * 32)
        self.folder.mkdir()
        self.source = self.folder / "source.media"
        self.job = {"folder": self.folder, "clips": engine.segments(1, []),
                    "metadata": {"duration": 1, "audio": False, "width": 160, "height": 120}}
        self.payload = {"clips": [0], "edits": {"0": {"end": .8}},
                        "cues": [{"start": .1, "end": .6, "text": "Montage privé"}]}
        self.cancel = threading.Event()
        self.output = self.folder / "export.mp4"
        self.env = {"PATH": os.environ["PATH"], "TMPDIR": str(self.root)}

    def make_source(self):
        engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=160x120:r=30:d=1",
                    "-threads", "2", "-c:v", "libx264", "-f", "mp4", str(self.source)])

    def stop(self, child):
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=10)

    def run_worker(self, render):
        # socketpair works even on hosts where creating a named Unix socket is restricted.
        client, server = socket.socketpair()
        with server, client:
            child = subprocess.Popen([sys.executable, "-c",
                "import socket,sys,render_worker; render_worker.handle(socket.socket(fileno=int(sys.argv[1])))",
                str(server.fileno())], pass_fds=(server.fileno(),), env=self.env, cwd=ROOT)
            self.addCleanup(self.stop, child)
            server.close()
            events = []
            worker.exchange(client, render, self.output, self.cancel, events.append)
            self.assertEqual(child.wait(timeout=12), 0)
        self.assertTrue(events)
        self.assertFalse(list(self.root.glob("c4pcut-encode-*")))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_clipper_uses_only_suggested_window_and_its_caption_timing(self):
        self.make_source()
        self.job["audio_tracks"] = [{"id": "must not be inherited"}]
        ranges = clipper.ranges({"start": .2, "end": .8, "effect": "warm"}, engine.segments(1, [.5]))
        render = MainRender.for_clip(self.job, ranges, {
            "clips": [0], "edits": {"0": {"start": 0}}, "logo": {"enabled": True},
            "cues": [{"start": .3, "end": .65, "text": "Extrait"}]}, None)
        self.assertEqual(len(render.selected), 2)
        self.assertAlmostEqual(render.selected[0]["start"], .2)
        self.assertAlmostEqual(render.selected[-1]["end"], .8)
        self.assertFalse(render.state["logo"]["enabled"])
        self.assertFalse(render.audio_tracks)
        self.run_worker(render)
        self.assertAlmostEqual(engine.probe(self.output)["duration"], .6, delta=.06)
        embedded = engine.run(["ffmpeg", "-v", "error", "-i", self.output,
                               "-map", "0:s", "-f", "srt", "-"]).stdout
        self.assertIn("00:00:00,100", embedded)
        self.assertIn("Extrait", embedded)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_worker_subprocess_multitrack(self):
        self.make_source()
        engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", "-ac", "2",
                    "-ar", "48000", str(self.folder / "music.wav")])
        shutil.copyfile(self.source, self.folder / "pip.mp4")
        audio = audio_library.archive(self.job)[0]["id"]
        video = video_library.archive(self.job)[0]["id"]
        engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=48x48",
                    "-frames:v", "1", "-threads", "1", str(self.folder / "logo.png")])
        self.job["pip_meta"] = self.job["metadata"]
        render = MainRender(self.job, {**self.payload, "use_music": True,
            "logo": {"enabled": True, "position": "bottom_left"},
            "pip": {"enabled": True, "position": "top_right", "length": .5},
            "audio_tracks": [{"id": audio, "start": 0, "source_in": 0, "duration": .7,
                              "gain": .5, "muted": False}],
            "video_tracks": [{"id": video, "start": 0, "source_in": 0, "duration": .6,
                              "size": 25, "position": "top_left", "hidden": False}]}, None)
        self.run_worker(render)
        meta = engine.probe(self.output)
        self.assertTrue(meta["audio"])
        self.assertAlmostEqual(meta["duration"], .8, delta=.06)
        embedded = engine.run(["ffmpeg", "-v", "error", "-i", self.output,
                               "-map", "0:s", "-f", "srt", "-"]).stdout
        self.assertIn("Montage privé", embedded)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_private_listener_survives_malformed_request(self):
        try:
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()
        except PermissionError:
            self.skipTest("Host forbids named Unix sockets")
        self.make_source()
        address = self.root / "render.sock"
        config = {"C4PCUT_WORKER_SOCKET": str(address)}
        proc = subprocess.Popen([sys.executable, "render_worker.py"], cwd=ROOT, env={**self.env, **config})
        self.addCleanup(self.stop, proc)
        deadline = time.monotonic() + 10
        while not address.is_socket() and time.monotonic() < deadline:
            self.assertIsNone(proc.poll())
            time.sleep(.05)
        self.assertEqual(address.stat().st_mode & 0o777, 0o600)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as bad:
            bad.settimeout(3)
            bad.connect(str(address))
            bad.sendall(worker.HEADER.pack(b"J", worker.MAX_REQUEST + 1))
            self.assertEqual(bad.recv(1), b"")
        with patch.dict(os.environ, config), patch.object(engine, "render", side_effect=AssertionError):
            render = MainRender(self.job, self.payload, None)
            render.render(self.cancel, lambda p: None)
        self.assertAlmostEqual(engine.probe(self.output)["duration"], .8, delta=.06)
        self.assertIn("Montage privé", (self.folder / "export.srt").read_text())

    def test_missing_worker_never_falls_back_or_replaces_export(self):
        self.output.write_bytes(b"previous")
        render = MainRender(self.job, self.payload, None)
        for address in ("", str(self.root / "missing.sock")):
            with patch.dict(os.environ, C4PCUT_WORKER_SOCKET=address), patch.object(engine, "render") as local:
                with self.assertRaises((ValueError, OSError)):
                    render.render(self.cancel, lambda p: None)
                local.assert_not_called()
            self.assertFalse((self.folder / "rendering.srt").exists())
            self.assertEqual(self.output.read_bytes(), b"previous")

    def test_unexpected_input_or_asset_ids_are_rejected(self):
        record = json.loads(MainRender(self.job, self.payload, None).snapshot(None))
        for path in ("../test", "a" * 63 + "/", "b" * 65):
            state = {**record["state"], "audio_tracks": [{"id": path}]}
            with self.assertRaises(ValueError):
                list(worker.assets(state))
        raw = json.dumps(record).encode()
        for data in (worker.HEADER.pack(b"J", worker.MAX_REQUEST + 1),
                     worker.HEADER.pack(b"J", len(raw)) + raw + worker.HEADER.pack(b"F", engine.MAX_BYTES + 1)):
            sender, receiver = socket.socketpair()
            with sender, receiver, self.assertRaises(ValueError):
                sender.sendall(data)
                worker.handle(receiver)

    def test_abort_when_client_cancels_or_disconnects(self):
        client, peer = socket.socketpair()
        with client, peer:
            self.source.write_bytes(b"input")
            render = MainRender(self.job, self.payload, None)
            peer.sendall(worker.HEADER.pack(b"P", 10))
            with self.assertRaises(Cancelled):
                worker.exchange(client, render, self.output, self.cancel, lambda p: self.cancel.set())
            incoming = worker.Channel(peer)
            incoming.read(incoming.header(b"J"))
            self.assertEqual(incoming.read(incoming.header(b"F")), b"input")
            gone = worker.Disconnected(peer)
            self.assertFalse(gone.is_set())
            client.close()
            self.assertTrue(gone.wait(1))
        self.assertFalse(self.output.exists())

    def test_bad_or_short_result_leaves_prior_export(self):
        self.source.write_bytes(b"video")
        self.output.write_bytes(b"previous")
        render = MainRender(self.job, self.payload, None)
        for frame in (worker.HEADER.pack(b"M", worker.output_limit() + 1),
                      worker.HEADER.pack(b"P", 101), worker.HEADER.pack(b"M", 6) + b"123"):
            client, peer = socket.socketpair()
            with client, peer, patch.dict(os.environ, C4PCUT_WORKER_SOCKET="/unused"):
                peer.sendall(frame)
                peer.shutdown(socket.SHUT_WR)
                def dispatch(address, *args):
                    worker.exchange(client, *args)
                with patch.object(worker, "dispatch", dispatch), self.assertRaises((ValueError, ConnectionError)):
                    render.render(self.cancel, lambda value: None)
            self.assertEqual(self.output.read_bytes(), b"previous")
            self.assertFalse((self.folder / "rendering.mp4").exists())
