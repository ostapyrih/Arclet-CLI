"""Browser sign-in and the credential kept by the system."""
import io
import json
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from arclet_cli import developer_cli as cli

BASE = "https://example.test"
OLD, NEW = "a" * 64, "b" * 64


class Memory:
    def __init__(self, token=None):
        self.token = token
    def read(self): return self.token
    def save(self, token): self.token = token
    def delete(self): self.token = None


class Reply(io.BytesIO):
    def __init__(self, value, status=200):
        super().__init__(json.dumps(value).encode())
        self.status = status


class Login(unittest.TestCase):
    def test_code_then_account(self):
        replies = [Reply(dict(ticket=NEW, code="12ab34cd", expires_in=300, interval=5)),
                   Reply({}, 202), Reply(dict(nick="Author")), Reply({})]
        calls, shown, store = [], [], Memory(OLD)

        def post(base, path, body, **headers):
            calls.append((path.rsplit("/", 1)[1], headers.get("Authorization")))
            return replies.pop(0)
        with patch.object(cli, "post", post):
            self.assertEqual(cli.login(BASE, store, lambda *a: shown.append(a), lambda s: None), "Author")
        self.assertEqual(shown, [(BASE + "/developer/cli/", "12AB34CD")])
        self.assertEqual(store.token, NEW)
        self.assertEqual(calls, [("start", None), ("poll", None), ("poll", None), ("revoke", "Bearer " + OLD)])

    def test_giving_up_keeps_the_previous_login(self):
        store = Memory(OLD)

        def pause(seconds):
            raise InterruptedError("cancelled")
        with patch.object(cli, "post", return_value=Reply(dict(ticket=NEW, code="12ab34cd", expires_in=300, interval=5))):
            with self.assertRaises(InterruptedError):
                cli.login(BASE, store, lambda *a: None, pause)
        self.assertEqual(store.token, OLD)

    def test_logout_forgets_a_login_the_server_already_ended(self):
        for code, left in ((401, None), (503, OLD)):
            store = Memory(OLD)
            with patch.object(cli, "post", side_effect=HTTPError(BASE, code, "", {}, None)):
                try:
                    cli.logout(BASE, store)
                except HTTPError:
                    self.assertEqual(code, 503)
            self.assertEqual(store.token, left)

    @unittest.skipUnless(sys.platform == "win32", "Windows Credential Manager")
    def test_windows_credential_manager(self):
        store = cli.CredentialStore("https://arclet-cli-test.invalid")
        self.addCleanup(store.delete)
        self.assertIsNone(store.read())
        for token in (OLD, NEW):
            store.save(token)
            self.assertEqual(cli.CredentialStore("https://arclet-cli-test.invalid").read(), token)
        self.assertIsNone(cli.CredentialStore("https://other.invalid").read())
        store.delete()
        store.delete()
        self.assertIsNone(store.read())
