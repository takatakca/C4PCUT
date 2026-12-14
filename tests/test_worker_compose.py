"""Check the effective private worker configuration without starting containers."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]


class WorkerComposeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("docker"), "Docker CLI required")
    def test_owner_and_worker_isolation(self):
        env = {key: os.environ[key] for key in ("PATH", "HOME") if key in os.environ}
        env.update(COMPOSE_DISABLE_ENV_FILE="1", C4PCUT_OWNER_PASSWORD="synthetic-owner-password-for-config")
        version = subprocess.run(
            ["docker", "compose", "version"], cwd=ROOT, env=env, capture_output=True, timeout=15,
        )
        if version.returncode:
            self.skipTest("Docker Compose plugin required")

        result = subprocess.run(
            ["docker", "compose", "-f", "compose.yaml", "-f", "compose.persist.yaml",
             "-f", "compose.owner.yaml", "-f", "compose.worker.yaml", "config", "--format", "json"],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        services = json.loads(result.stdout)["services"]
        api = services["c4pcut"]
        worker = services["render-worker"]
        self.assertEqual(api["environment"]["C4PCUT_OWNER_PASSWORD"], env["C4PCUT_OWNER_PASSWORD"])
        self.assertNotIn(env["C4PCUT_OWNER_PASSWORD"], json.dumps(worker))
        # Verify the exact four-overlay private release, not a reduced test stack.
        self.assertEqual(set(services), {"c4pcut", "render-worker"})
        self.assertEqual(api["environment"]["C4PCUT_DATA_DIR"], "/data")
        self.assertTrue(api["read_only"])
        self.assertIn("ALL", api["cap_drop"])
        self.assertFalse(api.get("privileged", False))
        self.assertEqual(len(api["ports"]), 1)
        port = api["ports"][0]
        self.assertEqual(port["host_ip"], "127.0.0.1")
        self.assertEqual(str(port["published"]), "8765")
        self.assertEqual(port["target"], 8765)
        self.assertEqual(port["protocol"], "tcp")
        self.assertEqual(len(api["volumes"]), 2)
        data = next(v for v in api["volumes"] if v["target"] == "/data")
        self.assertEqual(data["type"], "volume")
        self.assertEqual(data["source"], "c4pcut-data")
        self.assertFalse(data.get("read_only", False))
        self.assertNotIn("C4PCUT_DATA_DIR", worker["environment"])
        self.assertEqual(api["depends_on"]["render-worker"]["condition"], "service_healthy")
        self.assertEqual(worker["network_mode"], "none")
        self.assertEqual(worker["user"], "10001:10001")
        self.assertEqual(worker["command"], ["python", "render_worker.py"])
        self.assertTrue(worker["read_only"])
        self.assertIn("ALL", worker["cap_drop"])
        self.assertEqual(worker["environment"], {"C4PCUT_RENDER_MAX_FILE_MB": "1024"})
        for key in ("ports", "expose", "networks", "secrets", "volumes_from", "privileged"):
            self.assertFalse(worker.get(key), key)
        for key in ("mem_limit", "cpus", "pids_limit", "tmpfs", "security_opt"):
            self.assertEqual(worker[key], api[key], key)

        socket = "/run/c4pcut-worker/render.sock"
        self.assertEqual(api["environment"]["C4PCUT_WORKER_SOCKET"], socket)
        self.assertEqual(worker["healthcheck"]["test"], ["CMD", "test", "-S", socket])
        self.assertEqual(len(worker["volumes"]), 1)
        for service, read_only in ((api, True), (worker, False)):
            mount = next(v for v in service["volumes"] if v["target"] == str(PurePosixPath(socket).parent))
            self.assertEqual(mount["type"], "volume")
            self.assertEqual(mount["source"], "c4pcut-worker-socket")
            self.assertEqual(mount.get("read_only", False), read_only)
