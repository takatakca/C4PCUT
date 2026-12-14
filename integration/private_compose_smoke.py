"""Exercise the full disposable private CI stack, never a production host."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 8765
NAME = "CI synthetic private compose project"
CAPTIONS = "1\n00:00:00,250 --> 00:00:01,750\nMontage privé\n"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    require(os.environ.get("GITHUB_ACTIONS") == "true", "CI only")
    require(os.environ.get("COMPOSE_PROJECT_NAME") == "c4pcut-worker-ci",
            "Expected disposable CI project")
    require(os.environ.get("COMPOSE_FILE") ==
            "compose.yaml:compose.persist.yaml:compose.owner.yaml:compose.worker.yaml",
            "Expected the four private overlays")
    password = os.environ["C4PCUT_OWNER_PASSWORD"]
    require(password == "ci-synthetic-password-not-for-production", "Synthetic CI fixture only")
    auth = "Basic " + base64.b64encode(("owner:" + password).encode()).decode()
    token = None

    def request(path, body=None, *, anonymous=False, csrf=True, expected=200):
        headers = {} if anonymous else {"Authorization": auth}
        if body is not None:
            if csrf and token is not None:
                headers["X-C4PCUT-Token"] = token
            if isinstance(body, bytes):
                headers["Content-Type"] = "video/mp4"
            else:
                headers["Content-Type"] = "application/json"
                body = json.dumps(body)
        conn = http.client.HTTPConnection(HOST, PORT, timeout=30)
        try:
            conn.request("GET" if body is None else "POST", path, body, headers)
            response = conn.getresponse()
            data = response.read()
            require(response.status == expected,
                    f"{path}: expected HTTP {expected}, got {response.status}")
            return data
        finally:
            conn.close()

    def login():
        nonlocal token
        require(json.loads(request("/healthz", anonymous=True)) ==
                {"status": "ok", "mode": "private-local"}, "Unexpected health response")
        for path in ("/", "/api/session", "/api/usage"):
            request(path, anonymous=True, expected=401)
        require(b"<title>C4PCUT | AUTO CUT</title>" in request("/"), "Unexpected editor")
        token = json.loads(request("/api/session"))["token"]
        request("/api/projects/list", {}, csrf=False, expected=403)
        listing = json.loads(request("/api/projects/list", {}))
        require(listing["persistent"] is True, "Persistent storage is not active")
        return listing["projects"]

    require(login() == [], "Refuse to modify a non-empty CI stack")
    with tempfile.TemporaryDirectory(prefix="c4pcut-compose-smoke-") as scratch:
        source = Path(scratch) / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=24:duration=2", "-f", "lavfi",
                        "-i", "sine=frequency=440:duration=2", "-c:v", "libx264",
                        "-threads", "2", "-c:a", "aac", str(source)],
                       stdin=subprocess.DEVNULL, check=True, timeout=45)
        media = source.read_bytes()
        project = {"id": json.loads(request("/api/import", media))["id"]}
        clips = json.loads(request("/api/analyze", project))["clips"]
        selected = [clip["id"] for clip in clips]
        cues = json.loads(request("/api/captions/import", {**project, "srt": CAPTIONS}))["cues"]
        edit = {"name": NAME, "selected": selected, "cues": cues, "preset": "vertical"}
        require(json.loads(request("/api/projects/save", {**project, **edit}))["saved"],
                "Project save failed")
        task = json.loads(request("/api/render", {**project, "clips": selected,
                                                  "cues": cues, "preset": "vertical"},
                                  expected=202))
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            state = json.loads(request("/api/render/status", {"render_id": task["render_id"]}))
            if state["status"] == "completed":
                break
            require(state["status"] in ("queued", "running"), "Render did not complete")
            time.sleep(.2)
        else:
            raise RuntimeError("Render timed out")
        result = state["result"]
        exported = request(result["url"])
        require(request(result["captions_url"]).decode() == CAPTIONS, "SRT mismatch")
        output = Path(scratch) / "export.mp4"
        output.write_bytes(exported)
        probe = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
             "stream=codec_type,width,height,nb_read_frames:format=duration",
             "-of", "json", str(output)], timeout=30))
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        require((video["width"], video["height"], int(video["nb_read_frames"])) ==
                (720, 1280, 60), "Unexpected vertical output")
        require(abs(float(probe["format"]["duration"]) - 2) < .1, "Unexpected duration")
        audio = subprocess.check_output(
            ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(output),
             "-map", "0:v", "-f", "null", "-", "-map", "0:a", "-ac", "1",
             "-ar", "8000", "-f", "u8", "-"], timeout=45)
        require(len(audio) > 15000 and max(audio) - min(audio) > 8, "Missing audio")
        embedded = subprocess.check_output(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(output),
             "-map", "0:s", "-f", "srt", "-"], timeout=30)
        require(embedded.decode().strip() == CAPTIONS.strip(), "Missing embedded captions")
        print("Full private CI: auth/CSRF, persistent save and vertical export verified")

        # Restart only the disposable CI API. Do not reset or remove its data.
        subprocess.run(["docker", "compose", "restart", "c4pcut"], cwd=ROOT,
                       check=True, timeout=60)
        deadline = time.monotonic() + 60
        while True:
            try:
                request("/healthz", anonymous=True)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.5)
        listing = login()
        require(len(listing) == 1 and listing[0]["id"] == project["id"] and
                listing[0]["has_export"] and listing[0]["render_status"] == "completed",
                "Persisted project or export missing after CI restart")
        opened = json.loads(request("/api/projects/open", project))
        for key, value in edit.items():
            require(opened["state"][key] == value, f"Restored {key} mismatch")
        require(request(opened["source_url"]) == media, "Source changed")
        require(request(result["url"]) == exported, "Export changed")
        require(request(result["captions_url"]).decode() == CAPTIONS, "SRT changed")
        for path in (opened["source_url"], result["url"], result["captions_url"]):
            request(path, anonymous=True, expected=401)
        print("Full private CI: reopen and byte-identical source/export/SRT after restart verified")
        print("Synthetic export SHA256:", hashlib.sha256(exported).hexdigest())


if __name__ == "__main__":
    main()
