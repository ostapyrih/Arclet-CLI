"""Read or explicitly change Cloud Data access for one owned project and environment."""
import argparse
import json
from pathlib import Path
import sys
from urllib import error

from .cloud_rules import GAME, rpc, unique
from .developer_cli import CredentialStore, DEFAULT_NETWORK, origin


ENVIRONMENTS = ("development", "testers", "production")
KINDS = ("database", "files")


def load_access(path):
    with path.open("rb") as source:
        raw = source.read(2049)
    if len(raw) > 2048:
        raise ValueError("Cloud Data access JSON exceeds 2 KiB")
    obj = json.loads(raw, object_pairs_hook=unique)
    if (not isinstance(obj, dict)
            or set(obj) != {"version", "project", "environment", "kind", "enabled"}
            or type(obj["version"]) is not int or obj["version"] != 1
            or type(obj["enabled"]) is not bool):
        raise ValueError("expected version 1 with project, environment, kind and boolean enabled")
    return obj["project"], obj["environment"], obj["kind"], obj["enabled"]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="arclet cloud-data", description=__doc__)
    parser.add_argument("action", choices=("status", "enable", "disable", "apply"))
    parser.add_argument("--project")
    parser.add_argument("--env", choices=ENVIRONMENTS)
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--network", default=DEFAULT_NETWORK)
    args = parser.parse_args(argv)
    try:
        if args.action == "apply":
            if args.file is None or any(x is not None for x in (args.project, args.env, args.kind)):
                raise ValueError("apply requires --file; the file specifies project, environment and kind")
            project, env, kind, expected = load_access(args.file)
            action = "enable" if expected else "disable"
        else:
            if args.file is not None:
                raise ValueError("--file is only accepted by apply")
            project, env, kind = args.project, args.env, args.kind or "database"
            action = args.action
            expected = None if action == "status" else action == "enable"
        if not isinstance(project, str) or not GAME.fullmatch(project) or env not in ENVIRONMENTS or kind not in KINDS:
            raise ValueError("provide a valid project, environment and kind")

        base = origin(args.network)
        token = CredentialStore(base).read()
        if not token:
            raise ValueError("sign in first with arclet login")
        result = rpc(base, token, project, {"environment": env, "kind": kind, "action": action})
        enabled = result.get("enabled")
        if type(enabled) is not bool or expected is not None and enabled != expected:
            raise ValueError("server did not confirm the requested state")
        print(json.dumps({"project": project, "environment": env, "kind": kind, "enabled": enabled}))
        return 0
    except error.HTTPError as exc:
        print(f"arclet cloud-data: server rejected request ({exc.code})", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"arclet cloud-data: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
