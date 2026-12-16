"""Run with all three wheels installed and a local SDK checkout. No remote sync."""
import os
from pathlib import Path
import subprocess
import sys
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
            checksum = Path(str(checkout) + ".sha256").read_text().split()[0]
            run("arclet", "sdk", "install", "0.1.0", "--archive", checkout, "--archive-sha256", checksum)
        else:
            run("arclet", "sdk", "install", "0.1.0", "--from", checkout)
        run("arclet", "new", "jumper")
        manifest = root / "jumper/game.json"
        original = manifest.read_bytes()
        run("arclet", "build", "jumper")
        package = root / "jumper/build/jumper.arc"
        expected = package.read_bytes()
        package.unlink()
        run("arclet-studio", "build", "jumper")
        if expected != package.read_bytes() or manifest.read_bytes() != original:
            raise SystemExit("Project or package mismatch")
        run("arclet", "run", "--profiles")
        run("arclet", "sim", "jumper", "--display", "mono", "--frames", "3")
        run("arclet-studio", "sim", "jumper", "--display", "color", "--frames", "3")
        print("CLI and Core agree:", len(expected), "bytes; Mono and Color passed.")


if __name__ == "__main__":
    main()
