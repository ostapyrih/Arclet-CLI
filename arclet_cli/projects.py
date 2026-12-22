"""Projects of your Arclet ID: list them, create one from game.json, link a game to one, see its state."""
import argparse
import json
from pathlib import Path
import urllib.error

from .developer_cli import CredentialStore, DEFAULT_NETWORK, get, origin, post

PATH = "/api/v1/developer/projects"
SHOWN = {"review": "in review", "changes": "changes requested", "approved": "approved",
         "published": "in the Store", "rejected": "rejected"}


def explain(exc):
    with exc:
        return exc.read(512).decode("utf-8", errors="replace").strip()


def fetch(base, token, game=None):
    """The account's nick with its projects, or with one project."""
    with get(base, PATH + (f"/{game}" if game else ""), Authorization="Bearer " + token) as response:
        return json.loads(response.read(8 << 20))


def details(root):
    """What a new project takes from game.json."""
    import arclet_sdk as sdk
    meta = sdk.metadata(root)
    game = sdk.game_id(meta.get("id"))
    body = dict(game=game)
    for field in ("name", "description"):
        value = meta.get(field) or {}
        if isinstance(value, str):
            value = {"en": value}
        body[field] = {lang: value[lang] for lang in ("en", "uk") if value.get(lang)}
    if not body["name"]:
        body["name"] = {"en": game}
    return body


def create(base, token, root):
    """Create the project of this game; the same call again returns it."""
    body = json.dumps(details(root), ensure_ascii=False).encode()
    with post(base, PATH, body, Authorization="Bearer " + token) as response:
        return response.status == 201, json.loads(response.read(8 << 20))


def link(root, game):
    """Make the game in `root` the one of an existing project: the Game ID is what ties them."""
    import arclet_sdk as sdk
    from .service_sync import replace
    path = Path(root).resolve() / "game.json"
    raw = path.read_bytes()
    meta = json.loads(raw)
    if meta.get("id") != sdk.game_id(game):
        replace(path, (json.dumps({**meta, "id": game}, ensure_ascii=False, indent=2) + "\n").encode(), raw)


def version(number):
    return f"{number >> 16}.{number >> 8 & 255}.{number & 255}"


def show(project):
    print(f"{project['game']}: {project.get('title_en') or project['title']}")
    uploads = project.get("uploads") or []
    if not uploads:
        print("  nothing uploaded yet; run arclet upload .")
    for row in uploads[:3]:
        print(f"  {version(row['version'])}: " +
              ", ".join(f"{t['target']} {t['status']}" for t in row.get("targets") or []))
    for row in (project.get("submissions") or [])[:3]:
        kind = "listing" if row["listing_only"] else "build"
        print(f"  {kind} {SHOWN.get(row['status'], row['status'])}" + (f": {row['comment']}" if row.get("comment") else ""))


def main():
    parser = argparse.ArgumentParser(prog="arclet projects", description=__doc__)
    parser.add_argument("action", nargs="?", choices=["list", "create", "link", "show"], default="list")
    parser.add_argument("directory", nargs="?", type=Path, default=".", help="project directory (default: this one)")
    parser.add_argument("--to", metavar="GAME_ID", help="link: the project this game becomes")
    parser.add_argument("--network", default=DEFAULT_NETWORK, help="Arclet Network base URL")
    args = parser.parse_args()
    if (args.action == "link") != (args.to is not None):
        parser.error("arclet projects link . --to GAME_ID")
    base = origin(args.network)
    token = CredentialStore(base).read()
    if not token:
        raise ValueError("run arclet login first")
    try:
        if args.action == "list":
            data = fetch(base, token)
            print(f"{data['nick']}: {len(data['projects'])} projects")
            for row in data["projects"]:
                state = row.get("review_status")
                print(f"  {row['game']}  {row['title']}" + ("" if row["owned"] else "  (tester)")
                      + (f"  {SHOWN.get(state, state)}" if state else ""))
            for row in data["consoles"]:
                print(f"  console #{row['number']} {row['name']}: developer mode, " +
                      ("online" if row["online"] else "offline") +
                      ("" if row["allowed"] else ", Development access revoked"))
        elif args.action == "create":
            new, data = create(base, token, args.directory)
            print(("Created " if new else "Already yours: ") + data["project"]["game"])
            print(f"{base}/developer/games/{data['project']['game']}/")
        elif args.action == "link":
            project = fetch(base, token, args.to)["project"]
            if not project["owned"]:
                raise ValueError("you are a tester of this game; only its author can link it")
            link(args.directory, args.to)
            print(f"Linked to {args.to}. See the differences with arclet services . --compare")
        else:
            show(fetch(base, token, details(args.directory)["game"])["project"])
    except urllib.error.HTTPError as error:
        text = explain(error)
        if error.code == 404:
            text = "this account has no such project; run arclet projects create ."
        raise SystemExit(f"arclet projects: HTTP {error.code}: {text}") from None
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        raise SystemExit(f"arclet projects: {error}") from None
