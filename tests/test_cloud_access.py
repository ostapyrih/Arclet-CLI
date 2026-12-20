from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from arclet_cli import cloud_access


class CloudAccessCLI(unittest.TestCase):
    def test_database_players(self):
        with patch.object(cloud_access, "CredentialStore"), patch.object(cloud_access, "rpc") as rpc:
            for action in ("grant-player", "revoke-player"):
                args = [action, "--project", "sample-game", "--player", "GardenTester", "--env"]
                for flags in (["testers"], ["production"], ["development", "--kind", "files"]):
                    self.assertEqual(cloud_access.main(args + flags), 1)
                rpc.assert_not_called()
                self.assertEqual(cloud_access.main(args + ["development"]), 0)
                self.assertEqual(rpc.call_args.args[3], dict(action=action, name="GardenTester",
                                                            kind="database", environment="development"))
                rpc.reset_mock()

    def setUp(self):
        self.target = ["--project", "sample-game", "--env", "testers"]
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "access.json"
        status = patch.object(cloud_access, "CredentialStore")
        self.addCleanup(status.stop)
        status.start().return_value.read.return_value = "fixture"
        rpc = patch.object(cloud_access, "rpc", return_value={"enabled": True})
        self.addCleanup(rpc.stop)
        self.rpc = rpc.start()

    def run_cli(self, args):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            code = cloud_access.main(args)
        return code, output.getvalue()

    def test_enable_database(self):
        code, output = self.run_cli(["enable", *self.target])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output)["enabled"])
        self.assertEqual(self.rpc.call_args.args[3],
                         {"environment": "testers", "kind": "database", "action": "enable"})

    def test_json_applies_one_explicit_target_and_state(self):
        self.file.write_text('{"version":1,"project":"sample-game","environment":"development","kind":"files","enabled":false}')
        self.rpc.return_value = {"enabled": False}
        self.assertEqual(self.run_cli(["apply", "--file", str(self.file)])[0], 0)
        self.assertEqual(self.rpc.call_args.args[2:], ("sample-game",
                         {"environment": "development", "kind": "files", "action": "disable"}))

    def test_rejects_ambiguous_json_and_wrong_reply(self):
        self.file.write_text('{"version":1,"project":"sample-game","environment":"testers","kind":"files","enabled":true,"enabled":false}')
        self.assertEqual(self.run_cli(["apply", "--file", str(self.file)])[0], 1)
        self.rpc.assert_not_called()
        self.rpc.return_value = {"enabled": False}
        self.assertEqual(self.run_cli(["enable", *self.target])[0], 1)
