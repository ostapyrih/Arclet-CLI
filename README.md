# Arclet CLI

Use any editor, including VS Code, with the same project as Arclet Studio.
The CLI selects the pinned SDK. It does not own a compiler or require a GUI.

## From a clean checkout

Linux/macOS, Python 3.10+. For source development, clone the public repositories.
For a source development setup use these checkouts. Releases are distributed via GitHub Releases, not PyPI.

```sh
git clone https://github.com/ostapyrih/Arclet-SDK.git
git clone https://github.com/ostapyrih/Arclet-CLI.git
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./Arclet-SDK ./Arclet-CLI
arclet sdk install 0.1.0 --from ./Arclet-SDK
arclet new jumper "Jumper"
cd jumper
arclet build
```

The small SDK manager is a Python dependency, not a GUI or an OS checkout.
Install the [Xtensa toolchain](https://github.com/ostapyrih/Arclet-SDK#install-from-source)
before building. Output: `build/jumper.arc`. Open this directory directly in VS Code.
Source and settings live in game.json and the game files. Older projects need
`"sdk": "0.1.0"` in game.json. Never commit keys or build output.

## Reproducible setup

An existing game can select the exact SDK from its manifest. From that game's
directory, install a trusted local SDK checkout with `arclet sdk install --from PATH`,
or use a specific 40-character Git SHA from the official repository:

```sh
arclet sdk install --commit "$SDK_COMMIT"
arclet sdk list
```

The Git path uses your configured SSH client. No credentials are stored by the
installer. Add `--sha256 DIGEST` to check the SDK payload independently. Use
`ARCLET_HOME` to isolate SDKs and developer keys; default: `~/.arclet`.

## Optional capabilities

Install [Studio Core](https://github.com/ostapyrih/Arclet-Studio) alongside the
SDK manager for `arclet sim . --frames 90`, `arclet run --profiles`,
`arclet run . --profile h1 --test-build` and `arclet online`. For USB, install
the Core's usb extra; `arclet run --devices`, `arclet run . --port PORT`
and `arclet usb --help` use the same native adapters as Studio.

`arclet login`, `logout`, `services . [--watch]` and `upload build/jumper.arc`
are explicit Network operations. New uploads require compatibility metadata
from an SDK that writes it. Run `arclet inspect build/jumper.arc --require` to
check before signing in, or add `--json` for automation. To upload older
projects, rebuild against the new pinned SDK; existing local archives still
work. Build, simulation and launch never implicitly
sync a store draft. Firmware administration, Java ME conversion and OS tests
remain in [Arclet](https://github.com/ostapyrih/Arclet).

MIT. Includes the original SDK's developer tools from
[Arclet de28d31](https://github.com/ostapyrih/Arclet/tree/de28d31aa0ac79bb64db90d1bc6cc7ef8fac8d29/sdk/tools).

## Offline integration check

With all three local source trees and dependencies available, use an isolated
virtual environment with setuptools and wheel already installed:

```sh
python -m pip install --no-build-isolation --no-index ./Arclet-SDK ./Arclet-CLI ./Arclet-Studio
python Arclet-CLI/tests/integration.py ./Arclet-SDK
```

The test uses a temporary SDK cache and key, requires the native compiler and
host C++/zlib, verifies identical CLI/Core packages, and simulates both displays.
Each repository's CI runs its own tests without credentials for sibling repos.

## Install offline without cloning

Download the wheels and SDK ZIP from the tagged
[SDK](https://github.com/ostapyrih/Arclet-SDK/releases/tag/v0.1.1) and
[CLI](https://github.com/ostapyrih/Arclet-CLI/releases/tag/v0.1.1) releases.
Verify each release's SHA256SUMS before combining the wheel and archive files
under wheelhouse. For optional Core, include the wheel from the
[Studio release](https://github.com/ostapyrih/Arclet-Studio/releases/tag/v0.1.1).

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --find-links ./wheelhouse arclet-cli==0.1.1
SDK_ARCHIVE=./wheelhouse/arclet-sdk-0.1.0.zip
arclet sdk install 0.1.0 --archive "$SDK_ARCHIVE" \
  --archive-sha256 "$(awk '{ print $1 }' "$SDK_ARCHIVE.sha256")"
arclet new jumper
arclet build jumper
```

Get the archive checksum from a trusted artifact before opening or installing
the archive. Build still requires the separate Xtensa toolchain. This flow
does not need Git, Studio or the OS checkout. For Core, install
`arclet-studio-core==0.1.1` from the same directory; pyserial is only needed
for USB and must be supplied separately in a USB wheelhouse.

The integration test accepts the SDK ZIP path instead of a checkout. It uses
the adjacent `.sha256` file and exercises both build entry points.

## Published versions

Tool releases use a tag matching the wheel version, currently `v0.1.1`.
Each GitHub Release has `release.json` (version, source commit, compatibility
and asset digests) and `SHA256SUMS` (SHA-256 checksums including the manifest).
When upgrading a fixed dependency, use a new tag rather than replacing an
asset. Arclet OS also pins each required archive digest in its own lockfile.

Maintainers: merge the intended version to main, verify the Release candidate
in CI, then push the matching v-tag or run **Actions → Release** on main with
the exact version and `publish: true`. With `publish: false`, that workflow only
produces downloadable artifacts. Publication uses the workflow's repository
permissions; no personal token or firmware signing key is required. There is
no automatic firmware release, and checksums aren't additional signatures.

To regenerate the archives/wheels from committed HEAD with pinned build tools:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r tools/release-requirements.txt
python tools/build_release.py --out dist
```

Use an empty dist directory. Source ZIPs use a canonical layout and fixed
metadata. Wheels use the commit timestamp and pinned packaging tools; compare
when using the same Python/build toolchain.

With the CLI and SDK manager wheels installed, `arclet sdk install 0.1.0`
downloads the exact SDK release asset using a built-in SHA-256 and version
mapping. In a project directory, `arclet sdk install` instead uses its exact
game.json SDK pin. A build never selects a different SDK or fetches anything.
