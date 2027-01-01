"""What doctor and the warnings of metrics say when Docker gives no list, and about containers that are stopped."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import NODE_ROOT, nodectl

nc = nodectl()


def container(name: str, state: str) -> dict:
    return {"name": name, "app": name, "state": state, "health": "unhealthy", "cpu_percent": 0.0, "memory_bytes": None,
            "memory_percent_of_limit": None, "oom_killed": False, "restart_count": 0, "restart_policy": "no", "exit_code": 0}


class NodeTest(unittest.TestCase):
    """A node of its own with two apps that were started once."""

    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="doctor-", dir=NODE_ROOT))
        self.addCleanup(shutil.rmtree, root, True)
        self.patch("ROOT", root)
        for d in ("apps", "state", "env"):
            (root / d).mkdir()
        for app in ("one", "two"):
            (root / "apps" / f"{app}.toml").write_text(f'name = "{app}"\ntype = "image"\nimage = "nginx"\n')
            nc.save_state(app, applied_at="2027-01-01T00:00:00Z")
        self.patch("docker", lambda args, **kw: subprocess.CompletedProcess(
            args, 0, "running 2027-01-01T00:00:00Z []" if args[:2] == ["inspect", "traefik"] else "", ""))
        which = mock.patch.object(nc.shutil, "which", lambda name: f"/usr/bin/{name}")
        which.start()
        self.addCleanup(which.stop)

    def patch(self, name, value):
        p = mock.patch.object(nc, name, value)
        p.start()
        self.addCleanup(p.stop)


class Doctor(NodeTest):
    def doctor(self, containers, error=None) -> dict:
        self.patch("_docker_containers", lambda: (containers, error))
        self.patch("collect_metrics", mock.Mock(side_effect=OSError("not measured here")))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            nc.cmd_doctor([], {})
        return {f["check"]: f for f in json.loads(out.getvalue())["data"]["findings"]}

    def test_no_list_from_docker_is_one_finding(self):
        """A busy Docker once made doctor call the containers of thirteen running apps missing."""
        f = self.doctor(None, "docker is not responding")
        self.assertEqual(f["docker.containers"]["status"], "fail")
        self.assertIn("docker is not responding", f["docker.containers"]["message"])
        self.assertFalse({"app.one", "app.two"} & set(f))

    def test_a_missing_container_is_still_reported(self):
        f = self.doctor([{"name": "nc-one", "app": "one", "state": "running", "status": "Up 2 hours"}])
        self.assertEqual((f["app.one"]["status"], f["app.two"]["message"]), ("ok", "Container missing"))
        self.assertNotIn("docker.containers", f)


class Metrics(NodeTest):
    def test_a_stopped_container_is_not_unhealthy(self):
        """Docker sets `unhealthy` when a container with a health check stops, and keeps it."""
        self.patch("container_metrics", lambda: ([container("one", "running"), container("two", "exited")], None))
        self.patch("host_cpu", lambda interval: {"percent": 1.0, "steal_percent": 0.0})
        self.patch("host_memory", lambda: {"percent": 1.0, "swap_percent": 0.0, "total_bytes": 1})
        self.patch("host_disks", lambda paths: [])
        self.patch("host_network", lambda: {})
        self.patch("node_config", lambda: {})
        with mock.patch.object(nc.Path, "read_text", lambda path, *a, **kw: "1.0 1.0"):
            _, warnings = nc.collect_metrics(0)
        self.assertEqual([(w["code"], w["container"]) for w in warnings], [("CONTAINER_UNHEALTHY", "one")])


if __name__ == "__main__":
    unittest.main()
