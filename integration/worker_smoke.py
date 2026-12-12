"""Run inside a disposable CI API container, with only the private socket shared."""
import os
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

import engine
from main_render import MainRender

socket_path = Path(os.environ["C4PCUT_WORKER_SOCKET"])
deadline = time.monotonic() + 30
while not socket_path.is_socket() and time.monotonic() < deadline:
    time.sleep(.1)
if not socket_path.is_socket() or os.getuid() != 10001 or os.access(socket_path.parent, os.W_OK):
    raise RuntimeError("Expected a private socket in a read-only API mount")

with tempfile.TemporaryDirectory() as scratch:
    folder = Path(scratch)
    source = folder / "source.media"
    engine.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=160x120:r=30:d=1",
                "-threads", "2", "-c:v", "libx264", "-f", "mp4", str(source)])
    job = {"folder": folder, "metadata": engine.probe(source), "clips": engine.segments(1, [])}
    render = MainRender(job, {"clips": [0], "edits": {"0": {"end": .5}},
                              "cues": [{"start": 0, "end": .4, "text": "Privé"}]}, None)
    with patch.object(engine, "render", side_effect=AssertionError("Local fallback")):
        render.render(threading.Event(), lambda value: None)
    exported = folder / "export.mp4"
    if abs(engine.probe(exported)["duration"] - .5) > .06:
        raise RuntimeError("Unexpected duration")
    subtitle = engine.run(["ffmpeg", "-v", "error", "-i", exported, "-map", "0:s", "-f", "srt", "-"])
    if "Privé" not in subtitle.stdout:
        raise RuntimeError("Missing subtitle")
    print("Worker smoke passed: rendered 0.5 seconds with embedded captions over a private socket")
