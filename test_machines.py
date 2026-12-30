import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import machines
import tracker


def sample(env, offset):
    groups = {k: [] for k in tracker.GROUPS}
    groups["input"] = [
        dict(title=f"Question {i}", detail="Atlas", reason="reply",
             link=f"t3code://threads/{env}/mcp%3A{i}", at=i * 2 + offset)
        for i in range(20)]
    return dict(environment=env, icon="laptop", groups=groups,
                totals=dict(input=25, pending=0, working=0, done=0, failed=0))


class MachinesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "peers.json"
        self.config.write_text(json.dumps({"studio": {"node": "N", "environment": "remote"},
                                           "alias": {"node": "N", "environment": "remote"}}))
        self.enterContext(patch.object(machines, "CONFIG", self.config))
        self.enterContext(patch.object(machines, "local", return_value=sample("local", 2)))
        self.enterContext(patch.object(machines, "network", return_value=({}, [
            {"ID": "N", "Online": True, "TailscaleIPs": ["100.64.0.1"]}])))
        self.fetch = self.enterContext(patch.object(machines, "fetch", return_value=sample("remote", 1)))

    def test_global_limit_and_machine_identity(self):
        result = machines.combined(True)
        self.fetch.assert_called_once()
        self.assertEqual(result["totals"]["input"], 50)
        rows = result["groups"]["input"]
        self.assertEqual([r["at"] for r in rows], list(range(40, 20, -1)))
        self.assertEqual(rows[1]["machine"], "studio")
        self.assertEqual(rows[1]["icon"], "laptop")
        self.assertEqual(rows[1]["link"], "t3code://threads/remote/mcp%3A19")
        self.assertIsNone(machines.combined(False)["groups"])

    def test_alerts_keep_both_hosts_before_global_limit(self):
        result = machines.combined(True, alerts=True)
        self.assertEqual(len(result["groups"]["input"]), 20)
        self.assertEqual([(host["id"], len(host["rows"])) for host in result["hosts"]],
                         [("local", 20), ("remote", 20)])

    def test_offline_and_wrong_environment(self):
        self.fetch.side_effect = TimeoutError
        result = machines.combined(True)
        self.assertEqual(result["unavailable"], ["studio"])
        self.assertEqual(result["totals"]["input"], 25)
        self.fetch.side_effect = None
        self.fetch.return_value = sample("wrong", 1)
        self.assertEqual(machines.combined(True)["unavailable"], ["studio"])

    def test_untrusted_links_and_large_counts(self):
        data = sample("remote", 1)
        data["groups"]["input"][0]["link"] = "https://example.org/"
        with self.assertRaises(ValueError):
            machines.validated(data, "remote", "studio", True)
        data["totals"]["working"] = -1
        with self.assertRaises(ValueError):
            machines.validated(data, "remote", "studio", False)
