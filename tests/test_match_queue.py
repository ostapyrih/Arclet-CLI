import contextlib
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from arclet_cli import match_queue

DIGEST = "ab" * 64


class MatchQueue(TestCase):
    def run_cli(self, *args, get=None, post=None, token="local-test-token"):
        sent = []

        def answer(base, path, data, **headers):
            sent.append((path, json.loads(data), headers))
            return (post or (lambda: io.BytesIO()))()
        held = get or (lambda base, path, **headers: io.BytesIO(json.dumps({"source_digest": DIGEST}).encode()))
        with tempfile.TemporaryDirectory() as folder, patch.object(match_queue, "CredentialStore") as store, \
                patch.object(match_queue, "get", side_effect=held) as read, patch.object(match_queue, "post", side_effect=answer), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            Path(folder, "game.json").write_text(json.dumps(dict(id="duel", version="0.1.2", name={"en": "Duel"})), "utf-8")
            store.return_value.read.return_value = token
            code = match_queue.main([args[0], folder, *args[1:]])
        return code, sent, out.getvalue() + err.getvalue(), read

    def test_switches_the_exact_uploaded_build(self):
        for action, enabled in (("enable", True), ("disable", False)):
            code, sent, text, read = self.run_cli(action, "--env", "development")
            self.assertEqual(code, 0, text)
            self.assertEqual(read.call_args.args[1], "/api/v1/developer/releases/duel/0.1.2")
            self.assertEqual(sent, [("/api/v1/developer/matchmaking/duel", {
                "version": 258, "buildSHA512": DIGEST, "enabled": enabled, "environment": "development"},
                {"Authorization": "Bearer local-test-token"})])
            self.assertIn("matchmaking is " + ("on" if enabled else "off"), text)

    def test_says_why_not(self):
        def missing(base, path, **headers):
            raise HTTPError(path, 404, "", {}, io.BytesIO())

        def refused():
            raise HTTPError("", 409, "", {}, io.BytesIO(b"no compatible build for this project\n"))
        code, sent, text, _ = self.run_cli("enable", "--env", "testers", get=missing)
        self.assertEqual((code, sent), (1, []))
        self.assertIn("upload version 0.1.2 first", text)
        code, _, text, _ = self.run_cli("enable", "--env", "production", post=refused)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 409: no compatible build", text)
        code, sent, text, _ = self.run_cli("enable", "--env", "development", token=None)
        self.assertEqual((code, sent), (1, []))
        self.assertIn("arclet login", text)
