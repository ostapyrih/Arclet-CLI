# Arclet CLI

Create, build, test and upload Arclet games from a terminal and any editor, including VS Code.
The CLI uses the SDK version pinned by each game. It does not bundle a compiler or require a GUI.

**[Quickstart](https://ostapyrih.github.io/Arclet-Docs/start/) · [Installation, including offline](https://ostapyrih.github.io/Arclet-Docs/cli-install/) · [Command reference](https://ostapyrih.github.io/Arclet-Docs/cli/)** · [Українською](https://ostapyrih.github.io/Arclet-Docs/uk/cli/)

With the matching Studio Core source build, `arclet serve --stdio` starts the
[Studio protocol](https://github.com/ostapyrih/Arclet-Studio/blob/main/PROTOCOL.md).
The CLI registers the optional Network adapter used by explicit `project.sync`
requests. Local build and launch never sync implicitly.
The adapter reports HTTP status and body sizes for JSON and asset transfers
to Core. Use `inspector.subscribe` for live summaries or `inspector.export`
for a filtered snapshot in the same stdio session.

## Install from source

Linux or macOS, Python 3.10+. To install released wheels instead, follow the
[installation guide](https://ostapyrih.github.io/Arclet-Docs/cli-install/); releases are on GitHub, not PyPI.

```sh
git clone https://github.com/ostapyrih/Arclet-SDK.git
git clone https://github.com/ostapyrih/Arclet-CLI.git
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./Arclet-SDK ./Arclet-CLI
arclet sdk install --from ./Arclet-SDK
arclet new jumper "Jumper"
arclet build jumper
```

CLI v0.2.14 defaults new projects, and `arclet sdk install` outside a project,
to game SDK 0.2.8 (Arclet ABI 1.0, Arclet OS 0.2.0 or newer), downloaded by
SDK Manager v0.2.8 or newer. Existing
projects keep their exact `game.json` pin; change it explicitly when upgrading.

Install the [Xtensa toolchain](https://ostapyrih.github.io/Arclet-Docs/cli-install/#check-both-compiler-targets)
before building. Output: `jumper/build/jumper.arc`. Source and settings live in
`game.json` and the game files. Projects without an `"sdk"` field need one added.
Never commit keys or build output.

`arclet bundle jumper` writes `jumper/build/jumper-0.1.0.arcb`, the source package that
`arclet upload` sends. `arclet build FILE.arcb --target esp32s3` builds one target from
that package alone.

## Reproducible setup

An existing game can select the exact SDK from its manifest. From that game's
directory, install a trusted local SDK checkout with `arclet sdk install --from PATH`,
or use a specific 40-character Git SHA from the official repository:

```sh
arclet sdk install --commit "$SDK_COMMIT"
arclet sdk list
arclet sdk remove 0.2.1
```

`remove` deletes that installed version only; a game pinned to it needs it installed again.

The Git path uses your configured SSH client. No credentials are stored by the
installer. Add `--sha256 DIGEST` to check the SDK payload independently. Use
`ARCLET_HOME` to isolate SDKs and developer keys; default: `~/.arclet`.

## Optional capabilities

Install [Studio Core](https://github.com/ostapyrih/Arclet-Studio) alongside the
SDK manager for `arclet sim . --frames 90`, `arclet run --profiles`,
`arclet run . --profile h1 --test-build` and `arclet online`. For USB, install
the Core's usb extra; `arclet run --devices`, `arclet run . --port PORT`
and `arclet usb --help` use the same native adapters as Studio.

## Publish

```sh
arclet login
arclet projects create .   # once per game: takes the ID and texts from game.json
arclet projects link . --to my-game  # or tie this folder to a project you already have
arclet upload .            # or an .arcb made by arclet bundle or Studio
```

`upload` sends the game's sources, never a finished `.arc`. Arclet Network builds them for
every console and the command waits for the result of each target; `--no-wait` returns at
once. Sending the same sources again changes nothing and shows the current state. Changed
sources need a higher `version` in `game.json`. `--rebuild` repeats failed targets.

Then test the private build and send it to review:

```sh
arclet services . --compare  # what a sync would send, take or has in conflict; changes nothing
arclet services .          # category, texts, icon, cover and screenshots from game.json
arclet upload . --submit
```

`--submit` uses the listing saved in Arclet Network and works only when every target was
built. A reviewer still approves and publishes the game in the Developer Console.
`arclet build` still makes a local `.arc` for the simulator, USB and offline work.

`arclet projects` lists the projects of your Arclet ID and `arclet projects show .` prints the
builds and reviews of this game.

`login`, `logout`, `projects`, `services . [--watch]` and `upload` are the explicit Network
operations. Build, simulation and launch never sync a store draft. Firmware
administration, Java ME conversion and OS tests remain in
[Arclet](https://github.com/ostapyrih/Arclet).

## Offline integration check

With all three local source trees and dependencies available, use an isolated
virtual environment with setuptools and wheel already installed:

```sh
python -m pip install --no-build-isolation --no-index ./Arclet-SDK ./Arclet-CLI ./Arclet-Studio
python Arclet-CLI/tests/integration.py ./Arclet-SDK
```

The test uses a temporary SDK cache and key, requires the native compiler and
host C++/zlib, verifies identical CLI/Core packages, and simulates both displays.
The test also accepts an SDK ZIP instead of a checkout and then uses the adjacent
`.sha256` file. Each repository's CI runs its own tests without credentials for sibling repos.

## Published versions

Tool releases use a tag matching the wheel version. See the
[latest release](https://github.com/ostapyrih/Arclet-CLI/releases/latest) and the [version matrix](https://ostapyrih.github.io/Arclet-Docs/versions/).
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

With the CLI and SDK manager wheels installed, `arclet sdk install VERSION`
downloads the exact SDK release asset using a built-in SHA-256 and version
mapping. In a project directory, `arclet sdk install` instead uses its exact
game.json SDK pin. A build never selects a different SDK or fetches anything.

## License

[MIT](LICENSE). Includes the original SDK's developer tools from
[Arclet de28d31](https://github.com/ostapyrih/Arclet/tree/de28d31aa0ac79bb64db90d1bc6cc7ef8fac8d29/sdk/tools).

Arclet Network accepts games pinned to SDK 0.2.8. Update an older project's pin before uploading it.

### Cloud Data rules

Use `arclet rules preview`, `export` and `apply` to manage the same rules JSON as
Developer Console. The command requires an explicit project, collection and
Environment; add `--kind files` for a Cloud Storage collection. Applying requires the revision printed by preview. [Rules guide](https://github.com/ostapyrih/Arclet-Network/blob/main/docs/cloud-data-rules.md).

### Matchmaking

The server matches players of an uploaded version only after its author turns it on:

```sh
arclet queue enable . --env development
arclet queue disable . --env development
```

Without it `arc::Matchmaking` gets 409. Each version and Environment has its own switch.

### Runtime instances

The project owner registers and controls managed WASM server instances:

```sh
arclet runtime --project my-game list
arclet runtime --project my-game configure overworld --version 1.0.0 --seats 16 --on-demand --allow-players
arclet runtime --project my-game start overworld -- '-128:-128'
arclet runtime --project my-game events 42
arclet runtime --project my-game stop 42
```

Also `restart ID` and `retire --yes ID`. [Runtime instances guide](https://github.com/ostapyrih/Arclet-Network/blob/main/docs/runtime-instances.md).

### Share Development Cloud Database

The project owner can authorize another linked Arclet ID for private USB
builds. This requires Network with migration 070 and the Database service
enabled in Development. The grant covers this project's Development Database
only. It expires on revocation, including previously issued game credentials.

```sh
arclet cloud-data grant-player --project my-game --env development --player GardenTester
arclet cloud-data revoke-player --project my-game --env development --player GardenTester
```

### Enable Cloud Database or Cloud Storage

After `arclet login` as the project owner:

```sh
arclet cloud-data status --project my-game --env testers
arclet cloud-data enable --project my-game --env testers
arclet cloud-data enable --project my-game --env testers --kind files
arclet cloud-data apply --file cloud-access.json
```

Example `cloud-access.json`:

```json
{"version":1,"project":"my-game","environment":"testers","kind":"database","enabled":true}
```

The same setting is available in Developer Console → Services. Access is off
by default and is isolated by project, service and environment. The JSON is
applied only by an authenticated owner running the explicit command; a game
build cannot enable the service. Collection rules are managed separately.

## Studio service checks

CLI 0.2.2 adds `arclet serve --stdio`. Install Studio Core 0.2.3 in the same Python environment and install game SDK 0.2.2 explicitly for the six [Local service scenarios](https://github.com/ostapyrih/Arclet-Studio/blob/main/PROTOCOL.md).
