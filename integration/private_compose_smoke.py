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


def verify_backup_on_separate_volume(scratch, project, edit, media, exported):
    """Copy a quiescent, synthetic CI volume; never restore into the source."""
    def output(*args):
        return subprocess.check_output(args, cwd=ROOT, text=True, timeout=30).strip()

    def run(*args, **kwargs):
        return subprocess.run(args, cwd=ROOT, check=True, timeout=90, **kwargs)

    require(os.environ.get("GITHUB_ACTIONS") == "true", "CI only")
    require(os.environ.get("COMPOSE_PROJECT_NAME") == "c4pcut-worker-ci",
            "Expected disposable CI project")
    api = output("docker", "compose", "ps", "-q", "c4pcut")
    require(api and "\n" not in api, "Expected one API container")
    full_id = output("docker", "inspect", "-f", "{{.Id}}", api)
    image = output("docker", "inspect", "-f", "{{.Image}}", api)
    require(image.startswith("sha256:"), "Expected running image identity")
    source = output("docker", "inspect", "-f",
                    '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}',
                    api)
    require(source == "c4pcut-worker-ci_c4pcut-data", "Unexpected source volume")
    require(output("docker", "volume", "inspect", "-f",
                   '{{index .Labels "com.docker.compose.project"}}', source)
            == "c4pcut-worker-ci", "Source volume is not owned by this CI stack")
    require(output("docker", "ps", "-q", "--no-trunc", "--filter", f"volume={source}")
            == full_id, "Unexpected live users of the source volume")
    archive = Path(scratch) / "private-ci-data.tar"
    safe = ("docker", "run", "--rm", "--network", "none", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges")
    started = time.monotonic()
    # Stop only the disposable API while taking a consistent volume snapshot.
    # The isolated worker has no data mount. Keep the source and always restart it.
    try:
        run("docker", "compose", "stop", "-t", "30", "c4pcut")
        require(not output("docker", "ps", "-q", "--filter", f"volume={source}"),
                "Source volume still in use")
        with archive.open("wb") as destination:
            run(*safe, "--mount", f"type=volume,src={source},dst=/data,readonly",
                "--entrypoint", "tar", image, "-C", "/data", "-cf", "-", ".",
                stdout=destination)
    finally:
        run("docker", "compose", "start", "c4pcut")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    require(archive.stat().st_size > 0, "Empty backup")

    copy = output("docker", "volume", "create", "--label", "c4pcut-ci-restore=true")
    require(copy and copy != source, "Restore must use a separate volume")
    require(output("docker", "volume", "inspect", "-f",
                   '{{index .Labels "c4pcut-ci-restore"}}', copy) == "true",
            "Unexpected restore target")
    mount = f"type=volume,src={copy},dst=/data"
    with archive.open("rb") as backup:
        run(*safe, "-i", "--mount", mount, "--entrypoint", "tar", image,
            "-C", "/data", "--no-same-owner", "-xf", "-", stdin=backup)
    with archive.open("rb") as backup:
        run(*safe, "-i", "--mount", mount + ",readonly", "--entrypoint", "tar",
            image, "-C", "/data", "-df", "-", stdin=backup)
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == digest,
            "Backup changed during restore")
    # Only the copied volume is writable below. The original is never mounted.
    expected = {
        "source.media": hashlib.sha256(media).hexdigest(),
        "export.mp4": hashlib.sha256(exported).hexdigest(),
        "export.srt": hashlib.sha256(CAPTIONS.encode()).hexdigest(),
    }
    verify = """import hashlib, json, sqlite3, sys
from pathlib import Path
import projects
root = Path('/data')
project, expected, edit = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
db = sqlite3.connect('file:/data/usage.sqlite3?mode=ro', uri=True)
try:
    assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'SQLite integrity'
    assert db.execute("SELECT count(*) FROM renders WHERE status='accepted'").fetchone()[0] == 0
    rows = db.execute('SELECT kind, status, seconds FROM renders WHERE project=?', (project,)).fetchall()
    assert rows == [('main', 'completed', 2)], 'Render ledger mismatch'
    assert db.execute('SELECT count(*) FROM renders').fetchone()[0] == 1, 'Unexpected ledger rows'
    assert db.execute('SELECT count(*) FROM main_exports WHERE project=? AND snapshot IS NULL',
                      (project,)).fetchone()[0] == 1, 'Export ledger mismatch'
finally:
    db.close()
items = projects.list_saved(root)
assert len(items) == 1 and items[0]['id'] == project and items[0]['saved'], 'Project listing'
folder = root / project
for name, digest in expected.items():
    with (folder / name).open('rb') as handle:
        assert hashlib.file_digest(handle, 'sha256').hexdigest() == digest, name
job, state = projects.restore(folder)
assert all(state[key] == value for key, value in edit.items()), 'Reopen state'
print('Restored volume: archive, SQLite ledger, project reopen and three file hashes verified')
"""
    run(*safe, "--tmpfs", "/tmp:size=2147483648,mode=1777", "--mount", mount,
        "--entrypoint", "python", image, "-c", verify, project["id"],
        json.dumps(expected), json.dumps(edit))
    print("Separate-volume CI backup SHA256:", digest)
    print("Separate-volume CI backup/restore elapsed seconds:", round(time.monotonic() - started, 2))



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
        verify_backup_on_separate_volume(scratch, project, edit, media, exported)
        # Confirm the original volume remains usable and unchanged after the copy.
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
                listing[0]["render_status"] == "completed", "Original project unavailable")
        reopened = json.loads(request("/api/projects/open", project))
        require(request(reopened["source_url"]) == media, "Original source changed")
        require(request(result["url"]) == exported, "Original export changed")
        require(request(result["captions_url"]).decode() == CAPTIONS, "Original SRT changed")
        require(json.loads(request("/api/usage"))["attempted_seconds"] == 2,
                "Original ledger changed")
        print("Original CI volume: project, media and quota intact after separate restore")


if __name__ == "__main__":
    main()
