import json
from pathlib import Path
import subprocess
import tempfile
import unittest


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"HOME": tmp.name, "PATH": tmp.name}

    def probe(self):
        output = subprocess.check_output(
            ["/bin/bash", str(Path(__file__).with_name("check.sh"))], env=self.env
        )
        return json.loads(output)

    def stub(self, name, status=0):
        command = self.home / name
        command.write_text(f"#!/bin/bash\nexit {status}\n")
        command.chmod(0o755)

    def test_no_tools_or_database(self):
        self.assertEqual(self.probe(), dict(paired=False, python=False, data=False, live="node",
                                            notify=False, links=False, launcher=""))

    def test_live_dependencies_are_optional(self):
        self.stub("python3")
        self.stub("node", 1)
        self.env["T3CODE_HOME"] = str(self.home / "custom home")
        data = Path(self.env["T3CODE_HOME"]) / "userdata"
        data.mkdir(parents=True)
        for name in ("statev2.sqlite", "environment-id"):
            (data / name).touch()
        result = self.probe()
        self.assertTrue(result["python"] and result["data"])
        self.assertEqual(result["live"], "node")
        self.stub("node")
        self.assertEqual(self.probe()["live"], "cli")
        self.stub("t3")
        self.assertEqual(self.probe()["live"], "ok")
