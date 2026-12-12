"""Exercise a fresh private owner server twice with synthetic media and temporary storage."""
import base64
import http.client
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing, contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1:8765"
CAPTIONS = "1\n00:00:00,250 --> 00:00:01,750\nMontage privé\n"


@contextmanager
def owner_server(root, password):
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    env.update(C4PCUT_OWNER_PASSWORD=password, C4PCUT_DATA_DIR=str(root / "data"),
               TMPDIR=str(root))
    log = root / "server.log"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [sys.executable, "server.py"], cwd=ROOT, env=env, stdout=output,
            stderr=subprocess.STDOUT, start_new_session=True,
        )
        try:
            # Only this child can write the post-bind marker. Never probe an occupied port.
            deadline = time.monotonic() + 20
            while f"C4PCUT: http://{HOST}" not in log.read_text():
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Private server failed to start on {HOST}: {log.read_text()}")
                time.sleep(.05)
            yield process
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    raise


def media_tool(tool, *args):
    return subprocess.run(
        [tool, "-v", "error", *args], stdout=subprocess.PIPE,
        stdin=subprocess.DEVNULL, timeout=45, check=True,
    ).stdout


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PrivateReleaseSmoke(unittest.TestCase):
    def request(self, path, payload=None, *, anonymous=False, expected=200):
        self.assertIsNone(self.process.poll(), "Private server exited")
        headers = {} if anonymous else {"Authorization": self.authorization}
        if payload is not None:
            headers["X-C4PCUT-Token"] = self.token
            if isinstance(payload, bytes):
                headers["Content-Type"] = "video/mp4"
            else:
                headers["Content-Type"] = "application/json"
                payload = json.dumps(payload)
        with closing(http.client.HTTPConnection(HOST, timeout=30)) as conn:
            conn.request("GET" if payload is None else "POST", path, payload, headers)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, expected, path)
            if response.getheader("Content-Type") == "application/json":
                return json.loads(data)
            return data

    def login(self):
        self.assertEqual(self.request("/healthz", anonymous=True)["status"], "ok")
        self.request("/api/session", anonymous=True, expected=401)
        self.token = self.request("/api/session")["token"]

    def render(self, project, selected, cues, preset):
        task = self.request("/api/render", {
            **project, "clips": selected, "cues": cues, "preset": preset,
        }, expected=202)
        self.last_task = task
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            state = self.request("/api/render/status", {"render_id": task["render_id"]})
            if state["status"] == "completed":
                return state["result"]
            self.assertIn(state["status"], ("queued", "running"))
            time.sleep(.1)
        self.fail(f"{preset} export timed out")

    def check_export(self, path, dimensions, frames):
        probe = json.loads(media_tool(
            "ffprobe", "-count_frames", "-show_entries",
            "stream=codec_type,width,height,nb_read_frames:format=duration",
            "-of", "json", str(path),
        ))
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), dimensions)
        self.assertEqual(int(video["nb_read_frames"]), frames)
        self.assertAlmostEqual(float(probe["format"]["duration"]), 2, delta=.1)
        # Decode every stream. Check both audible samples and the embedded subtitle timing.
        audio = media_tool(
            "ffmpeg", "-xerror", "-i", str(path), "-map", "0:v", "-f", "null", "-",
            "-map", "0:a", "-ac", "1", "-ar", "8000", "-f", "u8", "-",
        )
        self.assertGreater(len(audio), 15000)
        self.assertGreater(max(audio) - min(audio), 8)
        embedded = media_tool("ffmpeg", "-i", str(path), "-map", "0:s", "-f", "srt", "-")
        self.assertEqual(embedded.decode().strip(), CAPTIONS.strip())

    def test_private_release(self):
        password = secrets.token_urlsafe(32)
        self.authorization = "Basic " + base64.b64encode(f"owner:{password}".encode()).decode()
        with tempfile.TemporaryDirectory(prefix="c4pcut-release-") as directory:
            root = Path(directory)
            source = root / "source.mp4"
            media_tool(
                "ffmpeg", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=2",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-threads", "2", "-c:a", "aac", str(source),
            )
            with owner_server(root, password) as self.process:
                self.login()
                project = {"id": self.request("/api/import", source.read_bytes())["id"]}
                clips = self.request("/api/analyze", project)["clips"]
                selected = [clip["id"] for clip in clips]
                cues = self.request("/api/captions/import", {**project, "srt": CAPTIONS})["cues"]
                edit = {"name": "Private smoke", "selected": selected, "cues": cues, "preset": "vertical"}
                self.assertTrue(self.request("/api/projects/save", {**project, **edit})["saved"])
                # Original retains 24 fps. The vertical preset normalizes to 30 fps.
                for preset, dimensions, frames in (("original", (320, 180), 48),
                                                   ("vertical", (720, 1280), 60)):
                    result = self.render(project, selected, cues, preset)
                    exported = self.request(result["url"])
                    path = root / f"{preset}.mp4"
                    path.write_bytes(exported)
                    self.check_export(path, dimensions, frames)
                    self.assertEqual(self.request(result["captions_url"]).decode(), CAPTIONS)

                batch = self.request("/api/clipper/suggest", {
                    **project, "cues": cues, "style": "clean", "target": 15, "count": 1})
                clipped = self.request("/api/clipper/render", {
                    **project, "batch": batch["batch"], "index": 0, "cues": cues})
                clip = root / "clip.mp4"
                clip.write_bytes(self.request(clipped["url"]))
                self.check_export(clip, (320, 180), 48)
                self.request(clipped["url"], anonymous=True, expected=401)
                self.assertEqual(self.request(result["url"]), exported)

            with owner_server(root, password) as self.process:
                self.login()
                listing = self.request("/api/projects/list", {})
                self.assertTrue(listing["persistent"])
                self.assertEqual([item["id"] for item in listing["projects"]], [project["id"]])
                self.assertTrue(listing["projects"][0]["has_export"])
                self.assertEqual(listing["projects"][0]["render_status"], "completed")
                state = self.request("/api/render/status", self.last_task)
                self.assertEqual(state, {"status": "completed", "progress": 100, "result": result})
                self.assertEqual(self.request(result["url"]), exported)
                self.assertEqual(self.request("/api/usage")["attempted_seconds"], 6)
                opened = self.request("/api/projects/open", project)
                self.assertEqual(opened["clips"], clips)
                for key, value in edit.items():
                    self.assertEqual(opened["state"][key], value)
                for url in (opened["source_url"], result["url"], result["captions_url"]):
                    self.request(url, anonymous=True, expected=401)
                self.assertEqual(self.request(opened["source_url"]), source.read_bytes())
                self.assertEqual(self.request(result["url"]), exported)
                self.assertEqual(self.request(result["captions_url"]).decode(), CAPTIONS)


if __name__ == "__main__":
    unittest.main()
