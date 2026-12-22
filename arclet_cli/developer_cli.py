"""Browser sign-in for Arclet Network."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from urllib import error, parse, request
import webbrowser


DEFAULT_NETWORK = "https://arclet.ostapyrih.com"
CLI_PATH = "/api/v1/developer/cli"
TOKEN = re.compile(r"[a-f0-9]{64}")
USER_AGENT = "Arclet-CLI (+https://github.com/ostapyrih/Arclet-CLI)"


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def origin(value):
    url = parse.urlsplit(value.rstrip("/"))
    loopback = url.hostname in {"localhost", "127.0.0.1", "::1"}
    if (url.scheme != "https" and not (url.scheme == "http" and loopback)
            or not url.hostname or url.username is not None or url.password is not None
            or url.path or url.query or url.fragment):
        raise ValueError("--network requires HTTPS or a local loopback HTTP server")
    host = url.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    default = 443 if url.scheme == "https" else 80
    port = f":{url.port}" if url.port is not None and url.port != default else ""
    return f"{url.scheme}://{host}{port}"


def post(base, path, body, content="application/json", **headers):
    req = request.Request(base + path, data=body, headers={
        "Content-Type": content, "User-Agent": USER_AGENT, **headers,
    })
    return request.build_opener(NoRedirect).open(req, timeout=100 if content == "application/vnd.arclet.source" else 15)


def send(base, path, method, data=None, **headers):
    """One request with an optional JSON body."""
    if data is not None:
        headers["Content-Type"] = "application/json"
    return request.build_opener(NoRedirect).open(request.Request(
        base + path, method=method, data=None if data is None else json.dumps(data).encode(),
        headers={"User-Agent": USER_AGENT, **headers}), timeout=15)


def get(base, path, **headers):
    return request.build_opener(NoRedirect).open(
        request.Request(base + path, headers={"User-Agent": USER_AGENT, **headers}), timeout=15)


class CredentialStore:
    def __init__(self, base):
        self.account = hashlib.sha256(base.encode()).hexdigest()
        self.mac = sys.platform == "darwin"
        self.windows = sys.platform == "win32"
        tool = shutil.which("secret-tool") if sys.platform.startswith("linux") else None
        if self.windows:
            self.target = "Arclet SDK:" + self.account
        elif self.mac:
            self.args = ["/usr/bin/security"]
        elif tool:
            self.args = [tool]
        else:
            raise ValueError("browser login on Linux requires Secret Service (secret-tool)")

    def read(self):
        if self.windows:
            from . import wincred
            token = wincred.read(self.target)
            return token if TOKEN.fullmatch(token) else None
        args = (["find-generic-password", "-s", "Arclet SDK", "-a", self.account, "-w"]
                if self.mac else ["lookup", "service", "arclet-sdk", "origin", self.account])
        result = subprocess.run(self.args + args, capture_output=True, text=True)
        token = result.stdout.strip()
        return token if result.returncode == 0 and TOKEN.fullmatch(token) else None

    def save(self, token):
        if not TOKEN.fullmatch(token):
            raise ValueError("invalid CLI credential")
        if self.windows:
            from . import wincred
            wincred.save(self.target, token)
            return
        if self.mac:
            # Feed security via stdin to avoid putting the token in process arguments.
            args = ["-i"]
            data = f'add-generic-password -U -s "Arclet SDK" -a {self.account} -w {token}\n'
        else:
            args = ["store", "--label=Arclet SDK", "service", "arclet-sdk", "origin", self.account]
            data = token
        result = subprocess.run(self.args + args, input=data, capture_output=True, text=True)
        if result.returncode or self.read() != token:
            raise ValueError("could not save the CLI credential in the system keyring")

    def delete(self):
        if self.windows:
            from . import wincred
            wincred.delete(self.target)
            return
        args = (["delete-generic-password", "-s", "Arclet SDK", "-a", self.account]
                if self.mac else ["clear", "service", "arclet-sdk", "origin", self.account])
        subprocess.run(self.args + args, capture_output=True)
        if self.read():
            raise ValueError("could not remove the CLI credential from the system keyring")


def revoke(base, token):
    with post(base, CLI_PATH + "/revoke", b"{}", Authorization=f"Bearer {token}"):
        pass


def show(url, code):
    print(f"Open {url} and enter this code: {code}", flush=True)
    webbrowser.open(url)


def logout(base, store):
    token = store.read()
    if token:
        try:
            revoke(base, token)
        except error.HTTPError as exc:
            if exc.code != 401:  # already expired or revoked on the website
                raise
        store.delete()


def login(base, store, show=show, pause=time.sleep):
    """Sign in with a code the user confirms on the website; return the account's nick.

    Studio passes its own show and a pause that raises when the user gives up."""
    previous = store.read()
    with post(base, CLI_PATH + "/start", b"{}") as response:
        info = json.load(response)
    ticket = info["ticket"]
    if not TOKEN.fullmatch(ticket) or not re.fullmatch(r"[a-f0-9]{8}", info["code"]):
        raise ValueError("invalid sign-in response")
    deadline = time.monotonic() + info["expires_in"]
    interval = max(5, info["interval"])
    url = base + "/developer/cli/"
    show(url, info["code"].upper())
    while time.monotonic() + interval < deadline:
        pause(interval)
        try:
            with post(base, CLI_PATH + "/poll", json.dumps({"ticket": ticket}).encode()) as response:
                if response.status == 202:
                    continue
                account = json.load(response)["nick"]
        except error.HTTPError as exc:
            if exc.code == 429:
                interval += 5
                continue
            raise
        except error.URLError:
            continue
        try:
            store.save(ticket)
        except (OSError, ValueError):
            try:
                revoke(base, ticket)
            except error.URLError:
                pass
            raise
        if previous and previous != ticket:
            try:
                revoke(base, previous)
            except error.URLError:
                print(f"Manage the previous login at {url}", file=sys.stderr)
        return account
    raise ValueError("sign-in expired; sign in again")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["login", "logout"])
    parser.add_argument("--network", default=DEFAULT_NETWORK, help="Arclet Network base URL")
    args = parser.parse_args()
    try:
        base = origin(args.network)
        store = CredentialStore(base)
        if args.action == "login":
            print(f"Signed in as {login(base, store)}.")
            return
        logout(base, store)
        print("Signed out.")
    except error.HTTPError as exc:
        raise SystemExit(f"arclet {args.action}: HTTP {exc.code}: {exc.read(256).decode(errors='replace').strip()}") from None
    except (OSError, KeyError, ValueError) as exc:
        raise SystemExit(f"arclet {args.action}: {exc}") from None


if __name__ == "__main__":
    main()
