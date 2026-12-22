"""arclet upload against a loopback Developer API: sources in, one result per target out."""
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

from arclet_cli import developer_upload as upload

TOKEN = "a" * 64


class Upload(TestCase):
    def setUp(self):
        self.releases, self.requests, self.polls = {}, [], 0
        self.submitted = 200, "{}"
        self.done = [dict(target="esp32", status="built", sha512="b" * 128, bytes=5800),
                     dict(target="esp32s3", status="built", sha512="c" * 128, bytes=5868)]
        test = self

        class API(BaseHTTPRequestHandler):
            def reply(self, code, body):
                data = json.dumps(body).encode() if isinstance(body, dict) else body.encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def release(self, targets):
                return dict(game="demo", version=65536, source_digest="d" * 128, targets=targets)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                test.requests.append((self.path, self.headers["Content-Type"], self.headers["Authorization"], body))
                if self.path.endswith("/submit"):
                    return self.reply(*test.submitted)
                if self.path.endswith("/rebuild"):
                    return self.reply(202, self.release(waiting))
                old = test.releases.setdefault("demo", body)
                if old != body:
                    return self.reply(409, "This version already has other sources. Raise the version in game.json.")
                first = len([r for r in test.requests if not r[0].endswith(("/rebuild", "/submit"))]) == 1
                self.reply(201 if first else 200, self.release(waiting if first else test.done))

            def do_GET(self):
                test.polls += 1
                self.reply(200, self.release(waiting if test.polls == 1 else test.done))

            def log_message(self, *_):
                pass

        waiting = [dict(target=t, status="queued") for t in ("esp32", "esp32s3")]
        server = HTTPServer(("127.0.0.1", 0), API)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_upload(self, *args, source=None, blob=b"sources", published=True):
        made = SimpleNamespace(blob=blob, digest="d" * 128, summary=lambda: dict(id="demo", version="1.0.0"))
        bundle = SimpleNamespace(export=lambda path: made, load=lambda path: made, published=lambda p: published)
        out = io.StringIO()
        with patch.dict(sys.modules, {"arclet_sdk": SimpleNamespace(bundle=bundle)}), \
                patch.object(sys, "argv", ["arclet upload", str(source or self.folder), "--network", self.base, *args]), \
                patch.object(upload, "CredentialStore", lambda base: SimpleNamespace(read=lambda: TOKEN)), \
                patch.object(upload, "POLL_SECONDS", 0), contextlib.redirect_stdout(out):
            code = upload.main()
        return code, out.getvalue()

    def test_every_target_is_followed(self):
        code, text = self.run_upload()
        self.assertEqual(code, 0)
        self.assertIn("Uploaded demo 1.0.0", text)
        self.assertEqual((text.count("esp32: built, 5800 bytes"), text.count("esp32s3: built")), (1, 1))
        self.assertEqual(self.requests, [("/api/v1/developer/releases/demo", "application/vnd.arclet.source",
                                          "Bearer " + TOKEN, b"sources")])
        self.assertEqual(self.polls, 2)

    def test_same_sources_show_the_state(self):
        self.run_upload("--no-wait")
        self.assertEqual(self.polls, 0)
        self.assertIn("Already uploaded: demo", self.run_upload()[1])
        with self.assertRaisesRegex(SystemExit, "409: This version already has other sources"):
            self.run_upload(blob=b"other")

    def test_a_failed_target_shows_the_compiler_error(self):
        self.done[1] = dict(target="esp32s3", status="failed", error="main.cpp:3: error: no\n  detail")
        code, text = self.run_upload()
        self.assertEqual(code, 1)
        self.assertIn("    main.cpp:3: error: no\n", text)
        self.assertIn("esp32: built", text)
        self.run_upload("--rebuild")
        self.assertEqual(self.requests[-1][0], "/api/v1/developer/releases/demo/1.0.0/rebuild")

    def test_submit_only_what_was_built(self):
        code, text = self.run_upload("--submit")
        self.assertEqual((code, self.requests[-1][0]), (0, "/api/v1/developer/releases/demo/1.0.0/submit"))
        self.assertIn("In review or already approved: demo 1.0.0", text)
        self.submitted = 409, "The Store listing is not ready: choose a category."
        with self.assertRaisesRegex(SystemExit, "409: The Store listing is not ready"):
            self.run_upload("--submit")
        self.done[1] = dict(target="esp32s3", status="failed", error="no")
        count = len(self.requests)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.run_upload("--submit")[0], 1)
            with self.assertRaises(SystemExit):
                self.run_upload("--submit", "--no-wait")
        self.assertIn("Not submitted", err.getvalue())
        self.assertEqual(len(self.requests), count + 1)

    def test_refused_before_network(self):
        arc = self.folder / "demo.arc"
        arc.write_bytes(b"ACL0")
        with self.assertRaisesRegex(ValueError, "finished .arc files are not accepted"):
            self.run_upload(source=arc)
        with self.assertRaisesRegex(ValueError, "not a published release"):
            self.run_upload(published=False)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    main()
