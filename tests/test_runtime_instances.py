import contextlib
import io
import json
from unittest import TestCase
from unittest.mock import patch
from arclet_cli.runtime_instances import main

class RuntimeCLI(TestCase):
    def test_scoped_configure_command(self):
        def post(base,path,data,**headers):
            self.assertEqual(path,"/api/v1/developer/runtime/garden")
            self.assertEqual(headers,{"Authorization":"Bearer local-test-token"})
            payload=json.loads(data)
            self.assertEqual(payload["action"],"configure")
            self.assertEqual(payload["spec"],{
                "template":"sector","version":256,"seats":3,"limit":2,
                "allowPlayers":False,"autostart":True,"alwaysOn":False,"idleSeconds":120
            })
            return io.BytesIO(b'{"ok":true}')
        with patch("arclet_cli.runtime_instances.CredentialStore") as store, patch("arclet_cli.runtime_instances.post",side_effect=post):
            store.return_value.read.return_value="local-test-token"
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["--project","garden","configure","sector","--version","0.1.0","--seats","3","--on-demand"]),0)
            self.assertEqual(json.loads(out.getvalue()),{"ok":True})
