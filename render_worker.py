"""Optional single-encode worker. Private Unix socket only, no shared project filesystem."""
import fcntl
import json
import logging
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import tempfile
import time

import audio_library
import captions
import engine
import image_library
import pip_video
import sandbox
import video_library
from render_queue import Cancelled

DEFAULT_SOCKET = "/run/c4pcut-worker/render.sock"
HEADER = struct.Struct("!cQ")  # JSON, file and MP4 sizes in bytes, progress in percent.
MAX_REQUEST = 1024 * 1024
CHUNK = 128 * 1024


def output_limit():
    return sandbox._megabytes("C4PCUT_RENDER_MAX_FILE_MB", 4096, 1, 65536) * 1024 * 1024


def assets(state):
    """Both ends derive this list. Filenames and directory paths never cross the socket."""
    yield Path("source.media"), engine.MAX_BYTES
    if state["use_music"]:
        yield Path("music.wav"), audio_library.MAX_TRACK_BYTES
    if state["logo"]["enabled"]:
        yield Path("logo.png"), image_library.MAX_IMAGE_BYTES
    if state["pip"]["enabled"]:
        yield Path("pip.mp4"), pip_video.MAX_BYTES
    for key, directory, suffix, count, limit in (
        ("audio_tracks", "audio-library", ".wav", audio_library.MAX_TRACKS, audio_library.MAX_TRACK_BYTES),
        ("video_tracks", "video-library", ".mp4", video_library.MAX_VIDEOS, pip_video.MAX_BYTES),
    ):
        items = state[key]
        if not isinstance(items, list) or len(items) > count:
            raise ValueError("Invalid asset count")
        seen = set()
        for item in items:
            ident = item["id"]
            if not isinstance(ident, str) or not image_library.ID.fullmatch(ident):
                raise ValueError("Invalid asset identifier")
            if ident in seen:
                raise ValueError("Duplicate library asset")
            seen.add(ident)
            yield Path(directory, ident + suffix), limit


def checked(size, maximum):
    if not 0 < size <= maximum:
        raise ValueError("Invalid worker frame size")
    return size


class Channel:
    """Bound streaming in both directions, including a deadline for partial frames."""
    def __init__(self, conn, cancel=None):
        self.conn = conn
        self.cancel = cancel
        self.deadline = time.monotonic() + 900
        conn.settimeout(10)

    def check(self):
        if self.cancel and self.cancel.is_set():
            raise Cancelled()
        if time.monotonic() > self.deadline:
            raise TimeoutError("Worker timeout")

    def read(self, size):
        data = bytearray()
        while len(data) < size:
            self.check()
            if self.cancel and not select.select([self.conn], [], [], .2)[0]:
                continue
            block = self.conn.recv(min(CHUNK, size - len(data)))
            if not block:
                raise ConnectionError("Incomplete worker response")
            data.extend(block)
        return bytes(data)

    def header(self, kind):
        tag, value = HEADER.unpack(self.read(HEADER.size))
        if tag != kind:
            raise ValueError("Unexpected worker frame")
        return value

    def send_file(self, kind, path, limit):
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise ValueError("Invalid render input")
        with path.open("rb") as source:
            left = checked(os.fstat(source.fileno()).st_size, limit)
            self.conn.sendall(HEADER.pack(kind, left))
            while left:
                self.check()
                data = source.read(min(CHUNK, left))
                if not data:
                    raise ValueError("Truncated render input")
                self.conn.sendall(data)
                left -= len(data)

    def receive_file(self, path, size):
        with path.open("xb") as dest:
            while size:
                chunk = self.read(min(CHUNK, size))
                dest.write(chunk)
                size -= len(chunk)


class Disconnected:
    """After the last upload the client only reads. EOF or new data stops FFmpeg."""
    def __init__(self, conn):
        self.conn = conn

    def wait(self, timeout):
        return bool(select.select([self.conn], [], [], timeout)[0])

    def is_set(self):
        return self.wait(0)


def handle(conn):
    from main_render import MainRender

    channel = Channel(conn)
    raw = channel.read(checked(channel.header(b"J"), MAX_REQUEST))
    record = json.loads(raw)
    if record["version"] != 1 or record["plan"] is not None:
        raise ValueError("Unexpected worker request")
    with tempfile.TemporaryDirectory(prefix="c4pcut-encode-") as work:
        root = Path(work)
        remaining = {"audio-library": audio_library.MAX_TOTAL_BYTES,
                     "video-library": video_library.MAX_TOTAL_BYTES}
        for name, limit in assets(record["state"]):
            size = checked(channel.header(b"F"), limit)
            library = name.parent.name
            if library in remaining:
                remaining[library] -= size
                if remaining[library] < 0:
                    raise ValueError("Library exceeds render limit")
            (root / name).parent.mkdir(exist_ok=True)
            channel.receive_file(root / name, size)
        cancel = Disconnected(conn)
        if cancel.is_set():
            raise Cancelled()
        render = MainRender.from_snapshot(root, record, None)
        if render.mapped and render.state["caption_mode"] == "soft":
            (root / "rendering.srt").write_text(captions.to_srt(render.mapped), encoding="utf-8")

        def progress(value):
            conn.sendall(HEADER.pack(b"P", max(0, min(99, int(value)))))

        progress(0)
        output = root / "rendering.mp4"
        render.encode(cancel, progress, output, root / "rendering.srt")
        channel.send_file(b"M", output, output_limit())


def exchange(conn, render, temp, cancel, progress):
    channel = Channel(conn, cancel)
    channel.check()
    # The API enforces entitlements. Neither the workspace nor the plan is needed here.
    raw = render.snapshot(None).encode()
    conn.sendall(HEADER.pack(b"J", checked(len(raw), MAX_REQUEST)) + raw)
    for name, limit in assets(render.state):
        channel.send_file(b"F", render.folder / name, limit)
    while True:
        tag, value = HEADER.unpack(channel.read(HEADER.size))
        if tag == b"P" and value < 100:
            progress(value)
        elif tag == b"M":
            channel.receive_file(temp, checked(value, min(output_limit(), getattr(render, "max_output_bytes", None) or output_limit())))
            channel.check()
            actual = engine.probe(temp)
            expected = engine.EXPORT_FORMATS[render.state["preset"]]
            if expected and (actual["width"], actual["height"]) != expected:
                raise ValueError("Incorrect output dimensions")
            if abs(actual["duration"] - render.duration) > .5:
                raise ValueError("Incorrect output duration")
            return
        else:
            raise ValueError("Invalid worker response")


def dispatch(address, render, temp, cancel, progress):
    if not address or not os.path.isabs(address):
        raise ValueError("Expected absolute worker socket path")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(5)
        conn.connect(address)
        exchange(conn, render, temp, cancel, progress)


def serve(path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("Install FFmpeg and ffprobe first")
    sandbox.limits(1)
    sandbox.network_isolated()
    # Serialize startup before cleaning a stale socket after an unclean stop.
    if not path.is_absolute() or path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Invalid worker socket")
    if path.parent.stat().st_mode & 0o077:
        raise ValueError("Expected a private worker socket directory")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        lock = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if path.is_socket():
                path.unlink()
            listener.bind(str(path))
            try:
                path.chmod(0o600)
                listener.listen(1)
                while True:
                    conn, _ = listener.accept()
                    with conn:
                        try:
                            handle(conn)
                        except Exception as exc:
                            # Never send paths, customer content or FFmpeg diagnostics.
                            logging.warning("Encode stopped (%s)", type(exc).__name__)
            finally:
                path.unlink(missing_ok=True)
        finally:
            os.close(lock)


if __name__ == "__main__":
    serve(Path(os.environ.get("C4PCUT_WORKER_SOCKET", DEFAULT_SOCKET)))
