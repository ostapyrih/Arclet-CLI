"""Send the game's sources to Arclet Network and follow the build of every console target."""
import argparse
import getpass
from http.cookies import SimpleCookie
import json
from pathlib import Path
import sys
import time
import urllib.error

from .developer_cli import CredentialStore, DEFAULT_NETWORK, get, origin, post

COOKIE = "__Host-arclet"
SOURCE = "application/vnd.arclet.source"
WORKING = ("queued", "building")
POLL_SECONDS = 10
WAIT_SECONDS = 50 * 60  # Network itself gives up after 45 minutes


def package(source):
    """One .arcb: made from a project directory now, or by `arclet bundle` before."""
    from arclet_sdk import bundle
    source = Path(source).resolve()
    if source.is_dir():
        made = bundle.export(source)
    elif source.suffix == ".arcb":
        made = bundle.load(source)
    else:
        raise ValueError("expected a project directory or an .arcb source package; finished .arc files are not accepted")
    if not bundle.published(made):
        raise ValueError("this game is pinned to an SDK that is not a published release; install one with "
                         "arclet sdk install and use it in game.json")
    return made


def line(target):
    text = f"  {target['target']}: {target['status']}"
    if target.get("bytes"):
        text += f", {target['bytes']} bytes, {target['sha512'][:12]}"
    if target.get("error"):
        text += "\n" + "\n".join("    " + row for row in target["error"].splitlines())
    return text


def follow(read, release, wait):
    """Print each target once it is finished; return whether every target was built."""
    shown = set()
    deadline = time.monotonic() + wait
    while True:
        for target in release["targets"]:
            if target["status"] not in WORKING and target["target"] not in shown:
                shown.add(target["target"])
                print(line(target), flush=True)
        if len(shown) == len(release["targets"]):
            return all(t["status"] == "built" for t in release["targets"])
        if time.monotonic() >= deadline:
            for target in release["targets"]:
                if target["target"] not in shown:
                    print(line(target))
            return True
        time.sleep(POLL_SECONDS)
        try:
            release = read()
        except urllib.error.HTTPError as error:
            # The upload was accepted, so 404 only means the server is restarting.
            if error.code < 500 and error.code != 404:
                raise
        except urllib.error.URLError:
            pass  # the build goes on without this terminal


def main():
    parser = argparse.ArgumentParser(prog="arclet upload", description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=".", help="project directory or .arcb source package")
    parser.add_argument("--nick", help="prompt for a password instead of using the saved CLI login")
    parser.add_argument("--network", default=DEFAULT_NETWORK, help="Arclet Network base URL")
    parser.add_argument("--no-wait", action="store_true", help="do not wait for the builds; send the same sources again to see them")
    parser.add_argument("--rebuild", action="store_true", help="build failed targets of this version once more")
    parser.add_argument("--submit", action="store_true", help="when every target is built, send this version to review with "
                        "the saved Store listing")
    args = parser.parse_args()
    if args.submit and args.no_wait:
        parser.error("--submit needs the finished builds; remove --no-wait")
    base = origin(args.network)
    source = package(args.source)
    info = source.summary()
    game, version = info["id"], info["version"]
    token = None if args.nick else CredentialStore(base).read()
    if not args.nick and not token:
        raise ValueError("run arclet login before uploading a game")
    session = None
    path = f"/api/v1/developer/releases/{game}"
    try:
        if args.nick:
            credentials = json.dumps({"nick": args.nick, "password": getpass.getpass("Arclet ID password: ")}).encode()
            with post(base, "/api/v1/id/login", credentials) as response:
                session = SimpleCookie(response.headers.get("Set-Cookie", ""))[COOKIE].value
        headers = {"Cookie": f"{COOKIE}={session}"} if session else {"Authorization": f"Bearer {token}"}
        with post(base, path, source.blob, SOURCE, **headers) as response:
            new, release = response.status == 201, json.load(response)
        if release["source_digest"] != source.digest:
            raise ValueError("Arclet Network recorded different sources")
        if args.rebuild:
            with post(base, f"{path}/{version}/rebuild", b"", **headers) as response:
                release = json.load(response)
        print(f"{'Uploaded' if new else 'Already uploaded:'} {game} {version}, sources {source.digest[:12]}\n"
              f"{base}/developer/games/{game}/?view=builds", flush=True)

        def read():
            with get(base, f"{path}/{version}", **headers) as response:
                return json.load(response)
        built = follow(read, release, 0 if args.no_wait else WAIT_SECONDS)
        if args.submit and built:
            post(base, f"{path}/{version}/submit", b"", **headers).close()
            print(f"In review or already approved: {game} {version}")
        elif args.submit:
            print("Not submitted: a target was not built.", file=sys.stderr)
    except urllib.error.HTTPError as error:
        detail = error.read(512).decode("utf-8", errors="replace").strip()
        if error.code == 404:
            detail = f"this account has no '{game}' project; run arclet projects create ."
        raise SystemExit(f"arclet upload: HTTP {error.code}: {detail}") from None
    except (urllib.error.URLError, KeyError, ValueError) as error:
        raise SystemExit(f"arclet upload: {error}") from None
    finally:
        if session:
            try:
                post(base, "/api/v1/id/logout", b"{}", Cookie=f"{COOKIE}={session}").close()
            except urllib.error.URLError:
                print("Could not close the Arclet ID session.", file=sys.stderr)
    return 0 if built else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        raise SystemExit(f"arclet upload: {error}") from None
    except KeyboardInterrupt:
        raise SystemExit("\nThe build goes on in Arclet Network. Run the same command to see it.") from None
