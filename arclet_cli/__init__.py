"""Arclet developer commands. Only run/sim/online/USB need the optional Studio Core."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys


NEW_PROJECT_SDK = "0.2.11"


def manage(argv):
    import arclet_sdk as sdk
    parser = argparse.ArgumentParser(prog="arclet sdk")
    actions = parser.add_subparsers(dest="action", required=True)
    install = actions.add_parser("install", help="Install an exact published SDK version, or use an explicit offline source")
    install.add_argument("version", nargs="?",
                         help=f"defaults to game.json's exact SDK, or {NEW_PROJECT_SDK} outside a project")
    source = install.add_mutually_exclusive_group()
    source.add_argument("--from", type=Path, dest="source", metavar="SDK_DIR")
    source.add_argument("--commit", help="full SDK commit ID from ostapyrih/Arclet-SDK (Git SSH)")
    source.add_argument("--archive", type=Path, metavar="SDK_ZIP")
    install.add_argument("--archive-sha256", help="trusted SHA-256 of the SDK ZIP file")
    install.add_argument("--sha256", help="expected normalized SDK payload SHA-256")
    actions.add_parser("list")
    remove = actions.add_parser("remove", help="Delete an installed SDK version")
    remove.add_argument("version")
    args = parser.parse_args(argv)
    if args.action == "remove":
        sdk.remove(args.version)
        print(f"Removed SDK {args.version}. A game pinned to it needs arclet sdk install {args.version}.")
        return
    if args.action == "list":
        for info in sorted((sdk.home() / "sdks").glob("*/sdk.json")):
            print(info.parent.name, info.parent)
        return
    pin = args.version
    if pin is None:
        if Path("game.json").exists():
            pin = sdk.metadata(".").get("sdk")
            if not pin:
                parser.error('this game.json has no SDK pin; set "sdk" or supply an exact SDK version')
        else:
            pin = NEW_PROJECT_SDK
    if args.source or args.commit or args.archive:
        path = sdk.install(pin, source=args.source, commit=args.commit, archive=args.archive,
                           archive_sha256=args.archive_sha256, sha256=args.sha256)
    else:
        if args.archive_sha256 is not None:
            parser.error("--archive-sha256 requires --archive")
        path = sdk.install_published(pin, sha256=args.sha256)
    print(path, (path / "SHA256").read_text().strip())


class Version(argparse.Action):
    """Reads the package data only when asked: a checkout has none."""

    def __call__(self, parser, *_):
        parser.exit(message=f"{parser.prog} {version('arclet-cli')}\n")


def dispatch():
    commands = {"login": "developer_cli", "logout": "developer_cli", "projects": "projects",
                "services": "service_sync", "upload": "developer_upload", "rules": "cloud_rules", "cloud-data": "cloud_access", "runtime": "runtime_instances",
                "queue": "match_queue"}
    studio = {"sim", "run", "online", "usb", "serve", "mcp"}
    parser = argparse.ArgumentParser(prog="arclet", description=__doc__)
    parser.add_argument("--version", action=Version, nargs=0, help="show the installed version and exit")
    parser.add_argument("command", choices=["sdk", "new", "build", "bundle", "inspect", *sorted(studio), *commands])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cmd, extra = args.command, args.args
    if cmd == "sdk":
        return manage(extra)
    if cmd in ("new", "build", "bundle"):
        import arclet_sdk as sdk
    if cmd == "new":
        p = argparse.ArgumentParser(prog="arclet new")
        p.add_argument("directory")
        p.add_argument("title", nargs="?")
        p.add_argument("--sdk", default=NEW_PROJECT_SDK,
                       help=f"exact SDK for this new project (default: {NEW_PROJECT_SDK})")
        starter = p.add_mutually_exclusive_group()
        for name in ("sessions",):
            starter.add_argument("--" + name, action="store_const", const=name, dest="starter")
        opts = p.parse_args(extra)
        print(sdk.Project.create(opts.directory, opts.title, pin=opts.sdk,
                                 starter=opts.starter or "template").path)
    elif cmd == "build":
        p = argparse.ArgumentParser(prog="arclet build")
        p.add_argument("source", nargs="?", type=Path, default=".", help="project directory or .arcb source package")
        p.add_argument("--out", type=Path, help="directory for .arc packages")
        p.add_argument("--target", help="build one architecture, e.g. esp32s3 (default: all)")
        opts = p.parse_args(extra)
        from arclet_compat import inspect, summary
        if opts.source.suffix == ".arcb":
            from arclet_sdk import bundle
            package = bundle.load(opts.source).build(opts.out or opts.source.resolve().parent, target=opts.target)
        else:
            package = sdk.Project.open(opts.source).build(output=opts.out, report=True, target=opts.target)
        print(summary(inspect(package)))
        print(package)
    elif cmd == "bundle":
        p = argparse.ArgumentParser(prog="arclet bundle", description="Package the game's sources as one .arcb")
        p.add_argument("directory", nargs="?", type=Path, default=".")
        p.add_argument("--out", type=Path, help="directory for the .arcb (default: build in the project)")
        opts = p.parse_args(extra)
        from arclet_sdk import bundle
        source = bundle.export(opts.directory)
        info = source.summary()
        print(f"{info['id']} {info['version']}, SDK {info['sdk']}, {info['files']} files, {info['bytes']} bytes")
        print("source_digest", info["source_digest"])
        print(source.write(opts.out or opts.directory / "build"))
    elif cmd == "inspect":
        from arclet_compat import inspect, summary
        p = argparse.ArgumentParser(prog="arclet inspect", description="Read compatibility from the .arc build itself")
        p.add_argument("package", type=Path)
        p.add_argument("--json", action="store_true")
        p.add_argument("--require", action="store_true", help="require compatibility and signing metadata; upload additionally requires the current SDK")
        opts = p.parse_args(extra)
        info = inspect(opts.package, signed=opts.require)
        print(json.dumps(info, ensure_ascii=False, indent=2, default=list) if opts.json else summary(info))
    elif cmd in studio:
        try:
            from arclet_studio import command
        except ModuleNotFoundError as e:
            if e.name != "arclet_studio":
                raise
            raise ValueError("Install arclet-studio-core for this command. No GUI is required.") from e
        return command(cmd, extra)
    else:
        if cmd in ("login", "logout"):
            extra.insert(0, cmd)
        return subprocess.call([sys.executable, "-m", "arclet_cli." + commands[cmd], *extra])


def main():
    try:
        return dispatch()
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"arclet: {e}", file=sys.stderr)
        return 1
