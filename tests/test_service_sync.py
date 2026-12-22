"""Retired service flags leave the project instead of being synced."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from arclet_cli.developer_cli import USER_AGENT
from arclet_cli.project_sync import Images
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

    def test_requests_name_the_cli(self):
        # Cloudflare in front of Arclet Network answers 403 to Python-urllib.
        seen = []
        class Opener:
            def open(self, req, timeout):
                seen.append(req.get_header("User-agent"))
                raise OSError("stop")
        with patch("arclet_cli.project_sync.request.build_opener", return_value=Opener()):
            p = object.__new__(Project)
            p.url, p.token, p.on_exchange = "https://example.test/api/v1/developer/services/demo", "0", None
            p.path = Path("game.json")
            for call in (lambda: p.exchange({}), lambda: Images(p).transfer("icon", b"x")):
                with self.assertRaisesRegex(OSError, "stop"):
                    call()
        self.assertEqual(seen, [USER_AGENT] * 2)


class Differences(TestCase):
    """Names and services changed on both sides since the last sync."""
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = self.project = object.__new__(Project)
        root = Path(folder.name)
        p.path, p.state, p.game, p.token, p.on_exchange = root/"game.json", root/"state", "demo", "0", None
        p.url = "https://example.test/api/v1/developer/services/demo"
        p.path.write_text(json.dumps(dict(id="demo", name=dict(en="Here"), version="1.0.1", genre="arcade",
                                          services=dict(matches=True, awards=True))))
        p.state.write_text(json.dumps(dict(
            services=dict(matches=False), draft=dict(manifest=dict(version="1.0.0", genre="arcade"),
                                                     text=dict(name=dict(en="Old"), description={}), media={}))))
        self.server = dict(services=dict(matches=False), manifest=dict(version="1.0.0", genre="puzzle"), revision=3,
                           listing=dict(name=dict(en="There"), description={}, assets={}))
        self.sent = []
        def exchange(body):
            if body:
                self.sent.append(body)
            return json.loads(json.dumps(self.server))
        patcher = patch.object(p, "exchange", side_effect=exchange)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_compare_only_reads(self):
        before = self.project.path.read_bytes()
        rows = {r["field"]: (r["change"], r["local"], r["remote"]) for r in self.project.compare()}
        self.assertEqual(rows, {
            "manifest.version": ("send", "1.0.1", "1.0.0"), "manifest.genre": ("take", "arcade", "puzzle"),
            "text.name.en": ("conflict", "Here", "There"), "services.matches": ("send", True, False),
            "services.awards": ("send", True, None)})
        self.assertEqual((self.sent, self.project.path.read_bytes()), ([], before))

    def test_each_conflict_has_its_own_side(self):
        with self.assertRaisesRegex(ValueError, "conflict on text.name.en"):
            self.project.sync({"manifest.version": "local"})
        self.assertEqual(self.sent, [])
        self.project.sync({"text.name.en": "remote"})
        meta = json.loads(self.project.path.read_text())
        self.assertEqual((meta["name"]["en"], meta["genre"], meta["version"]), ("There", "puzzle", "1.0.1"))
        self.assertEqual(self.sent[0]["manifest"], dict(version="1.0.1", genre="puzzle"))
        self.assertNotIn("listing", self.sent[0])
