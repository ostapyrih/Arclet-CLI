"""Build and upload a private .arc to an existing Arclet developer project."""
import argparse
import getpass
import hashlib
import json
from http.cookies import SimpleCookie
from pathlib import Path
import re
import sys
import urllib.error

from .developer_cli import CredentialStore, DEFAULT_NETWORK, origin, post
from . import game_admission


ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,26}")
COOKIE = "__Host-arclet"


AWARD_DECLARATION_TYPE = "application/vnd.arclet.build+achievement-declarations"
AWARD_DECLARATION_LIMIT = 32 * 1024


def upload_payload(blob, game, declaration, manifest_offset):
    if declaration is None:
        return blob, "application/octet-stream"
    with declaration.open("rb") as f:
        data = f.read(AWARD_DECLARATION_LIMIT + 1)
    if not 0 < len(data) <= AWARD_DECLARATION_LIMIT:
        raise ValueError("achievement declarations are limited to 32 KiB")
    entry = json.loads(data)
    if (not isinstance(entry, dict) or entry.get("schema") != 1
            or entry.get("game") != game or entry.get("sha512") != hashlib.sha512(blob).hexdigest()
            or entry.get("version") != int.from_bytes(blob[manifest_offset + 8:manifest_offset + 12], "little")):
        raise ValueError("achievement declarations do not match this .arc's hash, game ID and version")
    return len(data).to_bytes(4, "little") + data + blob, AWARD_DECLARATION_TYPE


def upload_report(blob):
    """Validate the exact artifact before credentials, network or upload."""
    from arclet_compat import INTERFACES, parse
    info = parse(blob, signed=True).info()
    pin = ".".join(map(str, info["sdk"]))
    game_admission.require_sdk(pin)
    if info["kind"] != "game":
        raise ValueError("Only ordinary games may be uploaded")
    required = [(INTERFACES[name], v[0] << 8 | v[1])
                for name, (v, needed) in info["interfaces"].items() if needed]
    for segment in info["segments"]:
        if segment["arch"] != "wasm":
            game_admission.check(pin, segment["abi"], info["min_os"], info["os_floor"], required)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--nick", help="prompt for a password instead of using the saved CLI login")
    parser.add_argument("--network", default=DEFAULT_NETWORK, help="Arclet Network base URL")
    parser.add_argument("--achievement-declarations", type=Path, help="attach an opt-in SDK declaration matching this exact .arc")
    args = parser.parse_args()
    from arclet_sdk import Project as Game, metadata
    from arclet_compat import summary
    base = origin(args.network)
    source = args.source.resolve()
    if source.is_dir():
        if not (source / "game.json").is_file():
            parser.error("expected a directory containing game.json")
        game_admission.require_sdk(metadata(source).get("sdk"))
        source = Game.open(source).build()
    if source.suffix != ".arc" or not source.is_file():
        parser.error("expected a .arc file")
    blob = source.read_bytes()
    info = upload_report(blob)
    offset = int.from_bytes(blob[8:12], "little")
    game = info.get("id")
    if not isinstance(game, str) or not ID.fullmatch(game):
        parser.error("invalid Game ID in .arc")
    if not ID.fullmatch(game):
        parser.error("invalid Game ID in .arc")

    payload, mime = upload_payload(blob, game, args.achievement_declarations, offset)
    token = None if args.nick else CredentialStore(base).read()
    if not args.nick and not token:
        raise ValueError("run arclet login before uploading a build")
    session = None
    try:
        if args.nick:
            credentials = json.dumps({"nick": args.nick, "password": getpass.getpass("Arclet ID password: ")}).encode()
            with post(base, "/api/v1/id/login", credentials) as response:
                cookies = SimpleCookie(response.headers.get("Set-Cookie", ""))
                session = cookies[COOKIE].value
        headers = {"Cookie": f"{COOKIE}={session}"} if session else {"Authorization": f"Bearer {token}"}
        with post(base, f"/api/v1/developer/builds/{game}", payload, mime, **headers) as response:
            result = json.load(response)
        if result["sha512"] != hashlib.sha512(blob).hexdigest():
            raise ValueError("uploaded build hash did not match")
    except urllib.error.HTTPError as error:
        detail = error.read(512).decode("utf-8", errors="replace").strip()
        if error.code == 404:
            detail = f"create the '{game}' project in the developer console first"
        raise SystemExit(f"arclet upload: HTTP {error.code}: {detail}") from None
    except (urllib.error.URLError, KeyError, ValueError) as error:
        raise SystemExit(f"arclet upload: {error}") from None
    finally:
        if session:
            try:
                post(base, "/api/v1/id/logout", b"{}", Cookie=f"{COOKIE}={session}").close()
            except urllib.error.URLError:
                print("Could not close the Arclet ID session.", file=sys.stderr)
    print(summary(info))
    print(f"Uploaded {game} ({result['architectures']})\n{base}/developer/games/{game}/")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"arclet upload: {error}") from None
