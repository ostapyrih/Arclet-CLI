"""Signed package client upload preflight without credentials or network."""
import hashlib
import json
import os
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace

from arclet_cli.developer_upload import main, upload_report
from arclet_cli.service_sync import Project, flags


class LatestSDK(TestCase):
    def test_artifact_pin_only(self):
        for sdk in ((0, 1, 6), (0, 1, 12), (0, 2, 2)):
            parse = Mock(return_value=SimpleNamespace(info=lambda sdk=sdk: {"sdk": sdk}))
            compat = SimpleNamespace(parse=parse, INTERFACES={})
            # The stock release workflow tests the CLI without installed dependencies.
            with self.subTest(sdk=sdk), patch.dict(sys.modules, {"arclet_compat": compat}):
                with self.assertRaisesRegex(ValueError, "New uploads require game SDK 0.2.0"):
                    upload_report(b"artifact")
                parse.assert_called_once_with(b"artifact", signed=True)

    def test_upload_uses_parsed_abi_id_and_exact_signed_bytes(self):
        from io import StringIO
        blob = bytes(512)
        with TemporaryDirectory() as d:
            package = Path(d) / "demo.arc"
            package.write_bytes(blob)
            for version in ((0, 2, 0), (0, 2, 1)):
                info = {"id": "demo", "sdk": version, "kind": "game", "interfaces": {},
                        "min_os": (0, 2, 1), "os_floor": (0, 2, 0), "segments": [{"arch":"esp32", "abi": (1, 0)}]}
                compat = SimpleNamespace(parse=lambda *a, **k: SimpleNamespace(info=lambda: info), summary=str, INTERFACES={})
                manager = SimpleNamespace(Project=Mock(), metadata=Mock())
                receipt = {"sha512": hashlib.sha512(blob).hexdigest(), "architectures": "ESP32"}
                with patch.object(sys, "argv", ["arclet upload", str(package)]), \
                        patch.dict(sys.modules, {"arclet_sdk": manager, "arclet_compat": compat}), \
                        patch("arclet_cli.developer_upload.CredentialStore"), \
                        patch("arclet_cli.developer_upload.post", return_value=StringIO(json.dumps(receipt))) as send:
                    main()
                    self.assertEqual(send.call_args.args[1:3], ("/api/v1/developer/builds/demo", blob))

    def test_admission_checks_every_native_segment_and_required_floor(self):
        info = {"id": "demo", "sdk": (0, 2, 1), "kind": "game", "min_os": (0, 2, 1),
                "os_floor": (0, 2, 0), "interfaces": {"core": ((1, 0), True)},
                "segments": [{"arch": "esp32s3", "abi": (1, 0)}, {"arch": "esp32", "abi": (1, 1)}]}
        compat = SimpleNamespace(parse=lambda *a, **k: SimpleNamespace(info=lambda: info), INTERFACES={"core": 1})
        with patch.dict(sys.modules, {"arclet_compat": compat}):
            with self.assertRaisesRegex(ValueError, "ABI 1.1 is not 1.0"):
                upload_report(b"artifact")
            info["segments"].pop()
            info["interfaces"]["core"] = ((1, 1), True)
            with self.assertRaisesRegex(ValueError, "unsupported required Arclet interface"):
                upload_report(b"artifact")
            info["interfaces"]["core"] = ((1, 0), True)
            info["os_floor"] = (0, 1, 99)
            with self.assertRaisesRegex(ValueError, "compatibility floor"):
                upload_report(b"artifact")

    def test_old_local_project_refused_before_build_or_login(self):
        with TemporaryDirectory() as d:
            (Path(d)/"game.json").write_text('{"sdk":"0.1.3"}')
            build = Mock()
            manager = SimpleNamespace(Project=SimpleNamespace(open=build),
                                      metadata=lambda folder: json.loads((folder / "game.json").read_text()))
            compat = SimpleNamespace(summary=Mock())
            with patch.object(sys, "argv", ["arclet upload", d]), \
                    patch.dict(sys.modules, {"arclet_sdk": manager, "arclet_compat": compat}), \
                    patch("arclet_cli.developer_upload.CredentialStore.read") as login:
                with self.assertRaisesRegex(ValueError, "New uploads require game SDK 0.2.0"):
                    main()
                build.assert_not_called()
                login.assert_not_called()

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

    def test_exact_native_receipt(self):
        path = os.environ.get("ARCLET_STORE_SDK016_FIXTURE")
        if not path:
            self.skipTest("requires isolated CLI-built SDK 0.1.6 package")
        b = Path(path).read_bytes()
        self.assertEqual(hashlib.sha512(b).hexdigest(), os.environ["ARCLET_STORE_SDK016_FIXTURE_SHA512"])
        report = upload_report(b)
        self.assertEqual(report["sdk"], "0.1.6")
        self.assertEqual(report["os_floor"], "0.1.43")
        self.assertIn("cloud-database", report["requires"]["features"])
