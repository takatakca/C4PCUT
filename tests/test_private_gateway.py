"""Exercise the reference Node issuer and Python HTTP receiver on loopback only."""
import http.client
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import capabilities
import engine
import server
import studio_gateway
import workspaces
from render_queue import RenderQueue


ROOT = Path(__file__).resolve().parents[1]
ALPHA = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
BETA = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

# Only the V1 identity guard and rollout flags are fixtures. The registry,
# assertion, forwarded bytes, replay database and media operations are real.
ISSUE = """
import {readFileSync} from "node:fs";
import {createIssuer, AccessDenied} from "./integration/studio-issuer.mjs";
import {lookupPrivateGrant} from "./integration/grant-registry.mjs";
const [registry, key, activeClientId, method, target] = process.argv.slice(1);
const profileId = "cccccccc-cccc-cccc-cccc-cccccccccccc";
const issue = createIssuer({
  env: {TAKATAK_C4PCUT_GATEWAY_ENABLED:"true", TAKATAK_STUDIO_ENABLED:"true"},
  studioEnabled: env => env.TAKATAK_STUDIO_ENABLED === "true",
  requireWorkspaceApiPermission: async permission => ({
    ok: permission === "create_content", access: {mode:"client_scoped", activeClientId, profileId}
  }),
  lookupEntitlement: client => lookupPrivateGrant(registry, client),
  readKey: async () => readFileSync(key, "ascii")
});
try {
  const signed = await issue({method, target, body:readFileSync(0)});
  process.stdout.write(signed.header + "\\n");
  process.stdout.write(signed.body);
} catch (error) {
  if (!(error instanceof AccessDenied)) throw error;
  process.exitCode = 3;
}
"""


@unittest.skipUnless(all(shutil.which(cmd) for cmd in ("node", "ffmpeg", "ffprobe")),
                     "Node and FFmpeg required")
class PrivateGatewayTest(unittest.TestCase):
    def grant(self, client, plan):
        args = ["grant", "--plan", plan, "--until", str(int(time.time()) + 600)] if plan else ["revoke"]
        subprocess.run([sys.executable, "integration/manage-grants.py", "--registry", self.registry,
                        "--client", client, *args], cwd=ROOT, check=True, capture_output=True, timeout=10)

    def sign(self, client, method, path, body):
        result = subprocess.run(
            ["node", "--input-type=module", "-e", ISSUE, self.registry, self.key, client, method, path],
            cwd=ROOT, input=body, capture_output=True, timeout=10)
        if result.returncode == 3:
            raise PermissionError("Issuer denied request")
        result.check_returncode()
        header, forwarded = result.stdout.split(b"\n", 1)
        self.assertEqual(forwarded, body)
        return header.decode("ascii"), forwarded

    def request(self, path, payload=None, *, client=ALPHA, expected=200, replay=False, tamper=False):
        method = "GET" if payload is None else "POST"
        headers = {"Host": server.HOST}
        body = b""
        if payload is not None:
            headers["X-C4PCUT-Token"] = self.tokens[client]
            binary = isinstance(payload, bytes)
            headers["Content-Type"] = "video/mp4" if binary else "application/json"
            body = payload if binary else json.dumps(payload).encode()
        if not replay:
            self.signed = self.sign(client, method, path, body)
        headers["X-C4PCUT-Gateway"], body = self.signed
        if tamper:
            body = body[:-1] + bytes([body[-1] ^ 1])
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)) as conn:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, expected, path)
            return json.loads(data) if response.getheader("Content-Type") == "application/json" else data

    def test_private_gateway_render_isolation_and_revocation(self):
        directory = tempfile.TemporaryDirectory(prefix="c4pcut-gateway-")
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.registry = root / "grants.json"
        self.key = root / "key"
        self.key.write_text(secrets.token_hex(32))
        mapping = root / "mapping.json"
        mapping.write_text(json.dumps({ALPHA: "alpha", BETA: "beta"}))
        self.grant(ALPHA, "pro")
        self.grant(BETA, "free")
        policy = {"max_output_edge": 1280, "max_render_seconds": 30, "max_projects": 2,
                  "qualities": ["compact"], "features": []}
        config = root / "workspaces.json"
        config.write_text(json.dumps({slug: {"password_sha256": secrets.token_hex(32),
                                             "monthly_render_seconds": 1, "capabilities": policy}
                                      for slug in ("alpha", "beta")}))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.addCleanup(httpd.server_close)
        httpd.persistent = True
        httpd.storage = root
        httpd.workspaces = workspaces.load(config, root)
        httpd.plan_profiles = capabilities.parse_profiles({
            plan: {"capabilities": {**policy, "qualities": ["compact", "standard"]},
                   "monthly_render_seconds": 0 if plan == "free" else 60} for plan in capabilities.PLANS})
        httpd.studio_gateway = studio_gateway.load(mapping, self.key, httpd.workspaces, root)
        self.port = httpd.server_port
        queue = RenderQueue()
        self.addCleanup(queue.shutdown)
        self.enterContext(patch.object(server, "RENDERS", queue))
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(httpd.shutdown)

        alpha = self.request("/api/session")
        self.request("/api/session", replay=True, expected=401)
        beta = self.request("/api/session", client=BETA)
        self.assertEqual((alpha["workspace"], alpha["plan"]), ("alpha", "pro"))
        self.assertEqual((beta["workspace"], beta["plan"]), ("beta", "free"))
        self.assertEqual(alpha["capabilities"]["qualities"], ["compact"])
        self.tokens = {ALPHA: alpha["token"], BETA: beta["token"]}

        source = root / "source.mp4"
        engine.run(["ffmpeg", "-nostdin", "-f", "lavfi", "-i", "color=blue:s=160x120:r=25:d=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)])
        video = source.read_bytes()
        self.request("/api/import", video, tamper=True, expected=403)
        self.assertFalse(httpd.workspaces["alpha"].jobs)
        project = {"id": self.request("/api/import", video)["id"]}
        clips = self.request("/api/analyze", project)["clips"]
        selected = [item["id"] for item in clips]
        self.request("/api/projects/save", {**project, "name": "Private", "selected": selected})
        opened = self.request("/api/projects/open", project)
        self.assertEqual(self.request(opened["source_url"]), video)
        self.request(opened["source_url"], client=BETA, expected=404)
        self.assertEqual(self.request("/api/projects/list", {}, client=BETA)["projects"], [])

        render = {**project, "clips": selected, "quality": "compact"}
        self.request("/api/render", {**render, "quality": "standard"}, expected=403)
        task = self.request("/api/render", render, expected=202)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            state = self.request("/api/render/status", task)
            if state["status"] == "completed":
                break
            self.assertIn(state["status"], ("queued", "running"))
            time.sleep(.1)
        else:
            self.fail("Gateway render timed out")
        self.request("/api/render/status", task, client=BETA, expected=400)
        url = state["result"]["url"]
        output = root / "output.mp4"
        output.write_bytes(self.request(url))
        self.assertAlmostEqual(engine.probe(output)["duration"], 1, delta=.1)
        self.request(url, client=BETA, expected=404)
        usage = self.request("/api/usage")
        self.assertEqual((usage["limit_seconds"], usage["attempted_seconds"]), (1, 1))
        self.request("/api/render", render, expected=429)
        self.grant(ALPHA, "free")
        usage = self.request("/api/usage")
        self.assertEqual((usage["limit_seconds"], usage["attempted_seconds"]), (0, 1))
        self.grant(ALPHA, None)
        with self.assertRaises(PermissionError):
            self.sign(ALPHA, "GET", url, b"")
