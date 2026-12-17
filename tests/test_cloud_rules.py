import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from arclet_cli import cloud_rules


class RulesCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.rules = Path(folder.name) / "rules.json"
        self.rules.write_text('{"version":1,"read":"signedIn","update":"isServer"}')
        self.args = ["--project","test-game","--env","testers","--collection","shared-score",
                     "--file",str(self.rules),"--scope","shared"]
        self.initial = {"game":"test-game","environment":"testers","collections":[]}

    def test_preview_uses_validate_only(self):
        with patch.object(cloud_rules,"CredentialStore") as store, patch.object(cloud_rules,"rpc",return_value=self.initial) as rpc:
            store.return_value.read.return_value="fixture"
            self.assertEqual(cloud_rules.main(["preview",*self.args]),0)
        self.assertEqual([x.args[3]["action"] for x in rpc.call_args_list],["status","validate-rules"])
        self.assertEqual(rpc.call_args.args[3]["rulesRevision"],0)
        self.assertEqual(json.loads(rpc.call_args.args[4])["update"],"isServer")

    def test_files_kind_sent_for_preview_and_lookup(self):
        with patch.object(cloud_rules,"CredentialStore") as store, patch.object(cloud_rules,"rpc",return_value=dict(self.initial,kind="files")) as rpc:
            store.return_value.read.return_value="fixture"
            self.assertEqual(cloud_rules.main(["preview",*self.args,"--kind","files"]),0)
        self.assertEqual([x.args[3]["kind"] for x in rpc.call_args_list],["files","files"])

    def test_files_rpc_does_not_accept_database_reply(self):
        from io import StringIO
        with patch.object(cloud_rules,"post",return_value=StringIO(json.dumps(self.initial))):
            with self.assertRaisesRegex(ValueError,"different Cloud Data kind"):
                cloud_rules.rpc("https://arclet.test","fixture","test-game",{"environment":"testers","kind":"files"})

    def test_stale_apply_never_writes(self):
        prior = dict(self.initial,collections=[{"name":"shared-score","rulesRevision":3}])
        with patch.object(cloud_rules,"CredentialStore") as store, patch.object(cloud_rules,"rpc",return_value=prior) as rpc:
            store.return_value.read.return_value="fixture"
            self.assertEqual(cloud_rules.main(["apply",*self.args,"--revision","2"]),1)
        self.assertEqual(rpc.call_count,1)

    def test_duplicate_rejected(self):
        self.rules.write_text('{"version":1,"read":true,"read":false}')
        with self.assertRaises(ValueError):
            cloud_rules.load_rules(self.rules)
