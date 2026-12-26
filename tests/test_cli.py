import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from arclet_cli import NEW_PROJECT_SDK, dispatch, manage
from arclet_cli.project_sync import combine


class CommandTest(unittest.TestCase):
    def test_explicit_service_sync(self):
        with patch.object(sys, "argv", ["arclet", "services", ".", "--watch"]), \
                patch("subprocess.call", return_value=0) as launch:
            self.assertEqual(dispatch(), 0)
            self.assertEqual(launch.call_args.args[0][-3:], ["arclet_cli.service_sync", ".", "--watch"])

    def test_remove_names_one_version(self):
        manager = Mock()
        with patch.dict(sys.modules, {"arclet_sdk": manager}), patch("builtins.print"):
            manage(["remove", "0.2.1"])
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                manage(["remove"])
        manager.remove.assert_called_once_with("0.2.1")

    def test_conflicts_require_a_choice(self):
        with self.assertRaises(ValueError):
            combine("local", "remote", "old")

    def test_serve_delegates_to_core(self):
        core = Mock()
        with patch.dict(sys.modules, {"arclet_studio": core}), \
                patch.object(sys, "argv", ["arclet", "serve", "--stdio"]):
            dispatch()
        core.command.assert_called_once_with("serve", ["--stdio"])

    def test_sync_adapter_checks_merged_manifest_before_writing(self):
        import json
        from tempfile import TemporaryDirectory
        from arclet_cli.service_sync import sync_project

        with TemporaryDirectory() as work, patch.object(Path, "home", return_value=Path(work)), \
                patch("arclet_cli.service_sync.CredentialStore"), \
                patch("arclet_cli.service_sync.Project.exchange") as exchange:
            path = Path(work) / "game.json"
            original = '{"id":"demo","version":"0.1.0"}'
            path.write_text(original)
            exchange.return_value = dict(services={}, manifest={"display": ["invalid"]},
                                         listing={"assets": {}}, revision=1)
            validate = Mock(side_effect=ValueError("Invalid merged manifest"))
            with self.assertRaisesRegex(ValueError, "Invalid merged manifest"):
                sync_project(work, validate=validate)
            self.assertEqual(validate.call_args.args[0]["display"], ["invalid"])
            exchange.assert_called_once_with({})
            self.assertEqual(json.loads(path.read_text()), json.loads(original))

    def test_bundle_and_build_use_the_sdk(self):
        from io import StringIO
        manager = Mock()
        made = manager.bundle.export.return_value
        made.summary.return_value = dict(id="demo", version="1.0.0", sdk="0.2.11", files=2, bytes=9, source_digest="ab")
        with patch.dict(sys.modules, {"arclet_sdk": manager, "arclet_compat": Mock()}):
            with patch.object(sys, "argv", ["arclet", "bundle", "demo"]), patch("sys.stdout", StringIO()) as out:
                dispatch()
            self.assertIn("source_digest ab", out.getvalue())
            made.write.assert_called_once_with(Path("demo/build"))
            with patch.object(sys, "argv", ["arclet", "build", "x/demo.arcb", "--target", "esp32s3"]), \
                    patch("sys.stdout", StringIO()):
                dispatch()
            manager.bundle.load.return_value.build.assert_called_once_with(Path("x").resolve(), target="esp32s3")
            manager.Project.open.assert_not_called()

    def test_no_implicit_gui(self):
        with patch.dict(sys.modules, {"arclet_studio": None}), \
                patch.object(sys, "argv", ["arclet", "run", "--profiles"]):
            with self.assertRaisesRegex(ValueError, "arclet-studio-core"):
                dispatch()


class NewProjectPinTest(unittest.TestCase):
    def test_install_defaults_to_new_pin_only_outside_a_game(self):
        manager = Mock()
        manager.install_published.return_value = Path("/some/sdk")
        manager.metadata.return_value = {"sdk": "0.1.0"}
        for project_present, argv, expected in (
            (False, ["install"], "0.2.11"),
            (True, ["install"], "0.1.0"),
            (True, ["install", NEW_PROJECT_SDK], NEW_PROJECT_SDK),
        ):
            with self.subTest(project_present=project_present, argv=argv), \
                    patch.dict(sys.modules, {"arclet_sdk": manager}), \
                    patch.object(Path, "exists", return_value=project_present), \
                    patch.object(Path, "read_text", return_value="mock SHA"), patch("builtins.print"):
                manage(argv)
                self.assertEqual(manager.install_published.call_args.args, (expected,))

    def test_existing_game_missing_a_pin_gets_an_error_not_a_new_default(self):
        manager = Mock()
        manager.metadata.return_value = {}
        with patch.dict(sys.modules, {"arclet_sdk": manager}), patch.object(Path, "exists", return_value=True), \
                patch("sys.stderr"):
            with self.assertRaises(SystemExit):
                manage(["install"])
        manager.install_published.assert_not_called()

    def test_new_uses_its_cli_default_or_the_exact_explicit_pin(self):
        manager = Mock(DEFAULT_VERSION="0.1.0")
        for options, expected in (([], "0.2.11"), (["--sdk", "0.1.0"], "0.1.0")):
            with self.subTest(options=options), patch.dict(sys.modules, {"arclet_sdk": manager}), \
                    patch.object(sys, "argv", ["arclet", "new", "example", *options]), patch("builtins.print"):
                dispatch()
                self.assertEqual(manager.Project.create.call_args.kwargs["pin"], expected)
