"""Retired service flags leave the project instead of being synced."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from arclet_cli.service_sync import Project, flags


class RetiredFlags(TestCase):
    def test_retired_flag_never_syncs(self):
        for opts, expected in (({}, "remove services.storage"), ({"remote": True}, "has not retired")):
            with self.assertRaisesRegex(ValueError, expected):
                flags({"storage": False}, **opts)
        with TemporaryDirectory() as d:
            folder=Path(d)
            p=object.__new__(Project)
            p.path,p.state,p.game=folder/"game.json",folder/"checkpoint","demo"
            p.path.write_text('{"id":"demo","services":{"matches":false}}')
            p.state.write_text('{"services":{"matches":true,"storage":true}}')
            with patch.object(p,"exchange",return_value={
                    "services":{"matches":True},"manifest":{},"listing":{},"revision":3}) as request, \
                 patch("arclet_cli.service_sync.reconcile", side_effect=lambda *a:(a[1].copy(),{},{})):
                self.assertEqual(p.sync(),{"matches":False})
                self.assertEqual(request.call_args.args[0], {"revision":3,"services":{"matches":False}})
            self.assertNotIn("storage",p.path.read_text())
            self.assertNotIn("storage",p.state.read_text())
