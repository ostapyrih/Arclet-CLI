import sys
import unittest
from unittest.mock import patch

from arclet_cli import dispatch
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
