"""Run with all three wheels installed and a local SDK checkout. No remote sync."""
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile
from tempfile import TemporaryDirectory


def main():
    checkout = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = dict(os.environ, ARCLET_HOME=str(root / "home"))
        for var in ("ARCLET_SIGN_KEY", "ARCLET_SIGN_CERT"):
            env.pop(var, None)

        def run(*args):
            subprocess.run(args, cwd=root, env=env, check=True)

        if checkout.suffix == ".zip":
            with ZipFile(checkout) as archive:
                pin = json.loads(archive.read("sdk.json"))["version"]
                extension = "sdk/compatibility.json" in archive.namelist()
            checksum = Path(str(checkout) + ".sha256").read_text().split()[0]
            run("arclet", "sdk", "install", pin, "--archive", checkout, "--archive-sha256", checksum)
        else:
            pin = json.loads((checkout / "sdk.json").read_bytes())["version"]
            extension = (checkout / "sdk/compatibility.json").is_file()
            run("arclet", "sdk", "install", pin, "--from", checkout)
        run("arclet", "new", "jumper", "--sdk", pin)
        manifest = root / "jumper/game.json"
        original = manifest.read_bytes()
        run("arclet", "build", "jumper")
        package = root / "jumper/build/jumper.arc"
        expected = package.read_bytes()
        package.unlink()
        run("arclet-studio", "build", "jumper")
        if expected != package.read_bytes() or manifest.read_bytes() != original:
            raise SystemExit("Project or package mismatch")
        def inspect(*args):
            return json.loads(subprocess.check_output(args, cwd=root, env=env))
        info = inspect("arclet", "inspect", package, "--json")
        if info != inspect("arclet-studio", "inspect", package, "--json"):
            raise SystemExit("CLI and Studio reports differ")
        if extension and (not info or info["sdk"] != pin or not info["min_system"] or not info["requires"]["buttons"]):
            raise SystemExit("Build lacks its packaged SDK, minimum OS, or capabilities")
        if not extension and info is not None:
            raise SystemExit("Legacy package must not pretend to have computed compatibility")
        run("arclet", "run", "--profiles")
        run("arclet", "sim", "jumper", "--display", "mono", "--frames", "3")
        run("arclet-studio", "sim", "jumper", "--display", "color", "--frames", "3")
        print("CLI and Core agree:", len(expected), "bytes; Mono and Color passed.")


if __name__ == "__main__":
    main()
