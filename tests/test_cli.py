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

    def test_conflicts_require_a_choice(self):
        with self.assertRaises(ValueError):
            combine("local", "remote", "old")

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
            (False, ["install"], NEW_PROJECT_SDK),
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
        for options, expected in (([], NEW_PROJECT_SDK), (["--sdk", "0.1.0"], "0.1.0")):
            with self.subTest(options=options), patch.dict(sys.modules, {"arclet_sdk": manager}), \
                    patch.object(sys, "argv", ["arclet", "new", "example", *options]), patch("builtins.print"):
                dispatch()
                self.assertEqual(manager.Project.create.call_args.kwargs["pin"], expected)
