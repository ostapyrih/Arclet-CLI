"""Synchronize SDK settings, services and draft Store listing with the owner's project."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib import error, request

from .project_sync import Images, differences, reconcile, side, sides, transfer_body
from .developer_cli import CredentialStore, DEFAULT_NETWORK, origin

KEYS = ("matches", "runtime", "awards")


def flags(value, *, remote=False):
    # Old local manifests may contain a cloud hint. Leave it on disk only.
    if isinstance(value, dict):
        value = {k:v for k,v in value.items() if k != 'cloud'}
    if isinstance(value, dict) and 'storage' in value:
        if remote:
            raise ValueError("Arclet Network has not retired the Game Records draft flag yet")
        raise ValueError("Game Records are retired; remove services.storage from game.json")
    if not isinstance(value, dict) or any(k not in KEYS or type(v) is not bool for k, v in value.items()):
        raise ValueError("services must contain only boolean flags: " + ", ".join(KEYS))
    return value


def inferred(meta):
    defaults = {}
    if (meta.get('sessions') or meta.get('server') or
            any(f in meta.get(group, {}).get('features', []) for f in ('match', 'sessions')
                for group in ('uses', 'requires'))):
        defaults['matches'] = True
    if meta.get('server'):
        defaults['runtime'] = True
    if meta.get('achievements'):
        defaults['awards'] = True
    return defaults


def merge(local, remote, previous, prefer=None):
    combined = {}
    for key in KEYS:
        a, b, old = local.get(key), remote.get(key), previous.get(key)
        if a is None:
            a = False if old is not None else b
        if b is None or a == b or b == old:
            value = a
        elif a == old:
            value = b
        else:
            value = a if side(prefer, 'services.' + key) == 'local' else b
        if value is not None:
            combined[key] = value
    return combined


def replace(path, data, original=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    staged = Path(tmp.name)
    try:
        if original is not None:
            staged.chmod(path.stat().st_mode & 0o777)
            if path.read_bytes() != original:
                raise ValueError("game.json changed during sync; retry")
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


class Project:
    def __init__(self, directory, base, token):
        self.path = Path(directory).resolve() / 'game.json'
        self.game = json.loads(self.path.read_bytes())['id']
        if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,26}', self.game):
            raise ValueError('invalid game ID')
        self.url = origin(base) + '/api/v1/developer/services/' + self.game
        self.token = token
        self.on_exchange = None
        key = hashlib.sha256((self.url + '\n' + str(self.path)).encode()).hexdigest()
        self.state = Path.home() / '.arclet' / 'services' / key

    def exchange(self, payload):
        req = request.Request(self.url, data=json.dumps(payload).encode(),
                              headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.token})
        body = transfer_body(req, 5, self.on_exchange)
        result = json.loads(body)
        result['services'] = flags(result['services'], remote=True)
        return result

    def read(self):
        """game.json, what both sides agreed on last, and what the server holds now."""
        raw = self.path.read_bytes()
        meta = json.loads(raw)
        if meta.get('id') != self.game or self.path.is_symlink():
            raise ValueError('project changed or symlinked; reopen Studio')
        flags(meta.get('services', {}))
        state = json.loads(self.state.read_bytes()) if self.state.exists() else {}
        checkpoint = state.get('services', state)
        # Keep unrelated merge baselines from older generated checkpoints.
        # Neither manifest validation nor API transport accepts storage.
        if isinstance(checkpoint, dict):
            checkpoint = {k:v for k,v in checkpoint.items() if k != 'storage'}
        previous = flags(checkpoint)
        snapshot = self.exchange({})
        if 'manifest' not in snapshot or 'listing' not in snapshot:
            raise ValueError('Arclet Network needs the project sync update')
        return raw, meta, state, previous, snapshot

    def compare(self):
        """What `sync` would change on either side. Nothing is written."""
        _, meta, state, previous, snapshot = self.read()
        local, remote, _ = sides(Images(self), meta, snapshot)
        rows = differences(local, remote, state.get('draft'))
        here, there = flags(meta.get('services', {})), snapshot['services']
        defaults = {k: v for k, v in inferred(meta).items() if k not in there and k not in previous}
        here = {**defaults, **here}
        for key in KEYS:
            a, b, old = here.get(key), there.get(key), previous.get(key)
            if a is None:  # a flag absent here was removed, or was never known here
                a = False if old is not None else b
            rows += differences(a, b, old, 'services.' + key)
        return rows

    def sync(self, prefer=None, *, validate=None):
        raw, meta, state, previous, snapshot = self.read()
        local = flags(meta.get('services', {}))
        remote = snapshot['services']
        result, draft, patch = reconcile(self, meta, snapshot, state.get('draft'), prefer)
        defaults = {k: v for k, v in inferred(result).items() if k not in remote and k not in previous}
        combined = merge({**defaults, **local}, remote, previous, prefer)
        if combined != local:
            result['services'] = {**meta.get('services', {}), **combined}
        if validate is not None:
            validate(result)
        if combined != remote or patch:
            if self.path.read_bytes() != raw:
                raise ValueError('game.json changed during sync; retry')
            self.exchange(dict(patch, revision=snapshot['revision'], services=combined))
        if result != meta:
            replace(self.path, (json.dumps(result, ensure_ascii=False, indent=2)+'\n').encode(), raw)
        new_state = dict(services=combined, draft=draft)
        if state != new_state:
            self.state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            replace(self.state, json.dumps(new_state).encode())
        if combined != remote or patch or result != meta:
            print('Arclet project synced:', self.game, flush=True)
        return combined

    def watch(self):
        last = ''
        while True:
            time.sleep(4)
            try:
                self.sync()
                last = ''
            except (OSError, ValueError, KeyError) as exc:
                if str(exc) != last:
                    print('Arclet services:', exc, file=sys.stderr)
                    last = str(exc)
                if isinstance(exc, error.HTTPError) and exc.code in (401, 403, 404):
                    return


def connected_project(directory, network=None):
    base = origin(os.getenv('ARCLET_NETWORK', DEFAULT_NETWORK) if network is None else network)
    token = CredentialStore(base).read()
    if not token:
        raise ValueError('run arclet login first')
    return Project(directory, base, token)


def sync_project(directory, prefer=None, network=None, *, validate=None, on_exchange=None):
    """Explicit Studio adapter. Credentials never cross the RPC boundary."""
    project = connected_project(directory, network)
    project.on_exchange = on_exchange
    return project.sync(prefer, validate=validate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('--network', default=os.getenv('ARCLET_NETWORK', DEFAULT_NETWORK))
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--prefer', choices=['local', 'remote'])
    parser.add_argument('--compare', action='store_true', help='only show what a sync would change')
    args = parser.parse_args()
    project = connected_project(args.directory, args.network)
    if args.compare:
        for row in project.compare():
            values = '' if row['field'].startswith('media.') else (
                f": {json.dumps(row['local'], ensure_ascii=False)} here, {json.dumps(row['remote'], ensure_ascii=False)} on the server")
            print(f"{row['change']:8}  {row['field']}{values}")
        return
    print(json.dumps(project.sync(args.prefer)))
    if args.watch:
        project.watch()


if __name__ == '__main__':
    try:
        main()
    except (KeyError, ValueError, OSError) as exc:
        sys.exit(f'Arclet services: {exc}')
    except KeyboardInterrupt:
        pass
