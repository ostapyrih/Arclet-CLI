"""Turn matchmaking on or off for the uploaded build of a game. It is off until the author turns it on."""
import argparse
import json
from pathlib import Path
import sys
from urllib import error

from .developer_cli import CredentialStore, DEFAULT_NETWORK, get, origin, post
from .projects import explain

ENVIRONMENTS = ("development", "testers", "production")


def switch(base, token, game, version, environment, enabled):
    """The queue belongs to the exact build the server holds for this version."""
    auth = dict(Authorization="Bearer " + token)
    try:
        with get(base, f"/api/v1/developer/releases/{game}/{version}", **auth) as response:
            digest = json.loads(response.read(1 << 20))["source_digest"]
    except error.HTTPError as exc:
        if exc.code != 404:
            raise
        exc.close()
        raise ValueError(f"upload version {version} first with arclet upload") from None
    major, minor, patch = map(int, version.split("."))
    body = dict(version=major << 16 | minor << 8 | patch, buildSHA512=digest, enabled=enabled, environment=environment)
    post(base, f"/api/v1/developer/matchmaking/{game}", json.dumps(body).encode(), **auth).close()


def main(argv=None):
    import arclet_sdk as sdk
    parser = argparse.ArgumentParser(prog="arclet queue", description=__doc__)
    parser.add_argument("action", choices=("enable", "disable"))
    parser.add_argument("directory", nargs="?", type=Path, default=".", help="project directory (default: this one)")
    parser.add_argument("--env", choices=ENVIRONMENTS, required=True)
    parser.add_argument("--version", help="uploaded version (default: the one in game.json)")
    parser.add_argument("--network", default=DEFAULT_NETWORK, help="Arclet Network base URL")
    args = parser.parse_args(argv)
    try:
        meta = sdk.metadata(args.directory)
        game, version = sdk.game_id(meta.get("id")), args.version or str(meta.get("version"))
        base = origin(args.network)
        token = CredentialStore(base).read()
        if not token:
            raise ValueError("sign in first with arclet login")
        switch(base, token, game, version, args.env, args.action == "enable")
    except error.HTTPError as exc:
        print(f"arclet queue: HTTP {exc.code}: {explain(exc)}", file=sys.stderr)
        return 1
    except (OSError, KeyError, ValueError) as exc:
        print(f"arclet queue: {exc}", file=sys.stderr)
        return 1
    print(f"{game} {version}, {args.env}: matchmaking is {'on' if args.action == 'enable' else 'off'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
