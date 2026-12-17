"""Validate, preview and apply versioned Cloud Data rules."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from urllib import error, parse

from .developer_cli import CredentialStore, DEFAULT_NETWORK, origin, post

NAME = re.compile(r"[A-Za-z0-9_-]{1,48}")
GAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")

def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key}")
        out[key] = value
    return out

def load_rules(path):
    with open(path, "rb") as source:
        raw = source.read(8193)
    if len(raw) > 8192:
        raise ValueError("rules JSON exceeds 8 KiB")
    def invalid_number(raw):
        raise ValueError(f"unsupported JSON number: {raw}")
    data = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_number)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("expected a version 1 rules object")
    # Keep the original numeric lexemes for server-side exact bound checking.
    return raw.strip()

def rpc(base, token, game, envelope, raw_rules=None):
    body = json.dumps(envelope, separators=(",", ":")).encode()
    if raw_rules is not None:
        body = body[:-1] + b',"rules":' + raw_rules + b"}"
    with post(base, "/api/v1/developer/cloud-data/" + parse.quote(game, safe=""),
              body, Authorization=f"Bearer {token}") as response:
        result = json.load(response, parse_float=Decimal)
    if result.get("game") != game or result.get("environment") != envelope["environment"]:
        raise ValueError("server returned a different project or environment")
    if result.get("kind", "database") != envelope.get("kind", "database"):
        raise ValueError("server returned a different Cloud Data kind")
    return result

def render_exact(value, indent=0):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        if not value:
            return "{}"
        lines = [(" "*(indent+2)) + json.dumps(k) + ": " + render_exact(v, indent+2)
                 for k,v in value.items()]
        return "{\n" + ",\n".join(lines) + "\n" + " "*indent + "}"
    if isinstance(value, list):
        return "[" + ", ".join(render_exact(v, indent) for v in value) + "]"
    return json.dumps(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "export", "validate", "preview", "apply"))
    parser.add_argument("--project", required=True, help="Arclet developer project ID")
    parser.add_argument("--env", required=True, choices=("development", "testers", "production"))
    parser.add_argument("--collection", required=True)
    parser.add_argument("--kind", choices=("database", "files"), default="database")
    parser.add_argument("--network", default=DEFAULT_NETWORK)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--scope", choices=("private", "shared"))
    parser.add_argument("--revision", type=int, help="Expected revision from preview, 0 for a new policy")
    args = parser.parse_args(argv)
    try:
        if not GAME.fullmatch(args.project) or not NAME.fullmatch(args.collection):
            raise ValueError("invalid project or collection name")
        if args.action not in ("status", "export") and (args.file is None or args.scope is None):
            raise ValueError("provide --file and an explicit --scope")
        if args.action == "apply" and (args.revision is None or args.revision < 0):
            raise ValueError("apply requires --revision from preview")
        base = origin(args.network)
        token = CredentialStore(base).read()
        if not token:
            raise ValueError("sign in first with arclet login")
        env = {"environment":args.env}
        if args.kind == "files":
            env["kind"] = args.kind
        result = rpc(base, token, args.project, dict(env, action="status"))
        found = next((entry for entry in result["collections"] if entry["name"]==args.collection), None)
        current_revision = (found or {}).get("rulesRevision", 0)
        scope = "shared" if (found or {}).get("shared") else "private"
        if args.action=="export":
            rules = (found or {}).get("rules")
            if not isinstance(rules, dict):
                raise ValueError("this collection has no explicit rules to export")
            print(render_exact(rules))
            return 0
        if args.action=="status":
            print(render_exact({"project":args.project,"environment":args.env,**({"kind":args.kind} if args.kind=="files" else {}),"collection":args.collection,
                                "scope":scope,"revision":current_revision,"rules":(found or {}).get("rules")}))
            return 0
        if args.action=="apply" and args.revision!=current_revision:
            raise ValueError("rules changed since preview; refresh and review again")
        raw = load_rules(args.file)
        result = rpc(base, token, args.project, dict(env, action="apply-rules" if args.action=="apply" else "validate-rules",
                    name=args.collection, shared=args.scope=="shared", rulesRevision=current_revision), raw)
        if args.action=="preview":
            print(render_exact({"project":args.project,"environment":args.env,**({"kind":args.kind} if args.kind=="files" else {}),"collection":args.collection,"revision":current_revision,
                              "current":{"scope":scope,"rules":(found or {}).get("rules")},
                              "proposed":{"scope":args.scope,"rules":json.loads(raw,parse_float=Decimal)}}))
        elif args.action=="apply":
            saved = next((entry for entry in result["collections"] if entry["name"]==args.collection), None)
            if not saved or saved.get("rulesRevision") != current_revision + 1 or saved.get("shared") != (args.scope=="shared"):
                raise ValueError("could not verify applied rules revision")
            scope_path = f"{args.project}/{args.env}" + ("/files" if args.kind=="files" else "")
            print(f"Applied to {scope_path}/{args.collection}, revision {current_revision+1}.")
        else:
            print("Rules valid. No changes written.")
        return 0
    except error.HTTPError as exc:
        print(f"arclet rules: server rejected request ({exc.code})",file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        print(f"arclet rules: {exc}",file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
