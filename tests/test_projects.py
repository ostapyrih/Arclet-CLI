"""arclet projects against a loopback Developer API."""
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

from arclet_cli import projects

TOKEN = "a" * 64


class Projects(TestCase):
    def setUp(self):
        self.mine, self.taken = {}, {"taken"}
        test = self

        class API(BaseHTTPRequestHandler):
            def reply(self, code, body):
                data = json.dumps(body).encode() if isinstance(body, dict) else body.encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def allowed(self):
                if self.headers["Authorization"] == "Bearer " + TOKEN:
                    return True
                self.reply(401, "sign in with arclet login")

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if not self.allowed():
                    return
                if body["game"] in test.taken:
                    return self.reply(409, "This Game ID is already taken. Choose another id in game.json.")
                new = body["game"] not in test.mine
                test.mine.setdefault(body["game"], body)
                self.reply(201 if new else 200, dict(nick="Dev", project=test.project(body["game"])))

            def do_GET(self):
                if not self.allowed():
                    return
                game = self.path.removeprefix(projects.PATH).strip("/")
                if not game:
                    return self.reply(200, dict(nick="Dev", projects=[
                        dict(game=g, title=g.title(), owned=True, review_status="review") for g in test.mine],
                        consoles=[dict(number=7, name="Mono", online=False, allowed=False)]))
                if game not in test.mine:
                    return self.reply(404, "404 page not found")
                self.reply(200, dict(nick="Dev", project=test.project(game)))

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), API)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def project(self, game):
        return dict(game=game, owned=True, title="", title_en=game.title(), uploads=[
            dict(version=65538, targets=[dict(target="esp32", status="built")])],
            submissions=[dict(listing_only=False, status="changes", comment="Add a screenshot")])

    def run_cli(self, *argv, token=TOKEN, game="garden"):
        (self.root / "game.json").write_text(json.dumps(dict(
            id=game, name={"en": "Garden", "uk": "Сад"}, version="1.0.2", type="native")), encoding="utf-8")
        out = io.StringIO()
        with patch.object(projects, "CredentialStore", lambda base: SimpleNamespace(read=lambda: token)), \
                patch.object(sys, "argv", ["arclet projects", *argv, "--network", self.base]), \
                contextlib.redirect_stdout(out):
            projects.main()
        return out.getvalue()

    def test_create_list_show(self):
        self.assertIn("0 projects", self.run_cli())
        self.assertIn("console #7 Mono: developer mode, offline, Development access revoked", self.run_cli())
        with self.assertRaisesRegex(SystemExit, "arclet projects create"):
            self.run_cli("show", str(self.root))
        self.assertIn("Created garden", self.run_cli("create", str(self.root)))
        self.assertEqual(self.mine["garden"]["name"], {"en": "Garden", "uk": "Сад"})
        self.assertIn("Already yours: garden", self.run_cli("create", str(self.root)))
        self.assertIn("garden  Garden  in review", self.run_cli("list"))
        shown = self.run_cli("show", str(self.root))
        self.assertIn("1.0.2: esp32 built", shown)
        self.assertIn("changes requested: Add a screenshot", shown)

    def test_link(self):
        self.mine["orchard"] = {}
        self.assertIn("Linked to orchard", self.run_cli("link", str(self.root), "--to", "orchard"))
        meta = json.loads((self.root / "game.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["id"], meta["name"]["uk"], meta["version"]), ("orchard", "Сад", "1.0.2"))
        with self.assertRaisesRegex(SystemExit, "404"):
            self.run_cli("link", str(self.root), "--to", "nobody")
        self.assertEqual(json.loads((self.root / "game.json").read_text(encoding="utf-8"))["id"], "garden")

    def test_refusals(self):
        with self.assertRaisesRegex(SystemExit, "409: This Game ID is already taken"):
            self.run_cli("create", str(self.root), game="taken")
        with self.assertRaisesRegex(SystemExit, "401"):
            self.run_cli("list", token="b" * 64)
        with self.assertRaisesRegex(ValueError, "arclet login"):
            self.run_cli("list", token=None)


if __name__ == "__main__":
    main()
