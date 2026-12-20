"""Validate and publish an existing stable agent-board release."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import tomllib
from urllib.request import urlopen

REPO = 'tyler274/agent-board'
CRATES = ('agent-board-sqlite', 'agent-board', 'agent-board-cli')


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def stable(version):
    if not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', version):
        raise ValueError(f'expected stable X.Y.Z, got {version!r}')
    return tuple(map(int, version.split('.')))


def workspace():
    version = tomllib.loads(Path('Cargo.toml').read_text())['workspace']['package']['version']
    stable(version)
    data = json.loads(output('cargo', 'metadata', '--locked', '--no-deps', '--format-version', '1'))
    packages = {p['name']: p for p in data['packages']}
    if packages.keys() != set(CRATES):
        raise ValueError('unexpected workspace members')
    for i, name in enumerate(CRATES):
        p = packages[name]
        pins = {d['name']: d['req'] for d in p['dependencies'] if 'path' in d}
        expected = {CRATES[i - 1]: '^' + version} if i else {}
        if p['version'] != version or p['publish'] != ['crates-io'] or pins != expected:
            raise ValueError(f'{name}: check version, internal dependencies and publish registry')
    return version


def api(path):
    return json.loads(output('gh', 'api', f'repos/{REPO}/{path}'))


def guard(version):
    tag = f'v{version}'
    sha = output('git', 'rev-parse', 'HEAD')
    if (os.environ['GITHUB_REPOSITORY'] != REPO or os.environ['GITHUB_EVENT_NAME'] != 'release'
            or os.environ['GITHUB_REF'] != f'refs/tags/{tag}' or os.environ['GITHUB_SHA'] != sha
            or output('git', 'status', '--porcelain')):
        raise ValueError('expected a clean stable release checkout')
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    release = api(f'releases/tags/{tag}')
    if (event['action'] != 'published' or event['release']['id'] != release['id']
            or release['tag_name'] != tag or release['prerelease'] or release['draft']):
        raise ValueError('not the published stable release')
    ref = api(f'git/ref/tags/{tag}')['object']
    if ref['type'] == 'tag':
        ref = api(f'git/tags/{ref["sha"]}')['object']
    if ref['type'] != 'commit' or ref['sha'] != sha:
        raise ValueError('release tag moved')
    runs = api(f'actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1')
    if not runs['workflow_runs'] or runs['workflow_runs'][0]['conclusion'] != 'success':
        raise ValueError('missing successful main push CI for release commit')
    if api(f'compare/{sha}...main')['status'] not in ('ahead', 'identical'):
        raise ValueError('release is not on main')


def indexed(name, version, checksum):
    with urlopen(f'https://index.crates.io/ag/en/{name}', timeout=20) as response:
        rows = [json.loads(line) for line in response]
    if not rows:
        raise ValueError(f'{name}: empty index')
    found = False
    for row in rows:
        if row['name'] != name:
            raise ValueError('unexpected index entry')
        number = stable(re.split('[-+]', row['vers'])[0])
        if number > stable(version):
            raise ValueError(f'{name}: refusing downgrade from {row["vers"]}')
        if row['vers'] == version:
            if row['yanked'] or row['cksum'] != checksum:
                raise ValueError(f'{name}: yanked or different published contents')
            found = True
    return found


def publish(version):
    if not os.environ.get('CARGO_REGISTRY_TOKEN', '').strip():
        raise ValueError('missing trusted publishing token')
    checksums = {name: hashlib.sha256(Path(f'target/package/{name}-{version}.crate').read_bytes()).hexdigest()
                 for name in CRATES}
    pending = [name for name in CRATES if not indexed(name, version, checksums[name])]
    for name in pending:
        subprocess.run(['cargo', 'publish', '--locked', '--registry', 'crates-io', '-p', name], check=True)
        for _ in range(24):
            if indexed(name, version, checksums[name]):
                break
            time.sleep(5)
        else:
            raise TimeoutError(f'{name} not visible on crates.io')
    print('All three crates match', version)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['dry-run', 'guard', 'check', 'publish'])
    mode = parser.parse_args().mode
    version = workspace()
    if mode != 'dry-run':
        guard(version)
    if mode in ('dry-run', 'check'):
        subprocess.run(['cargo', 'package', '--workspace', '--locked'], check=True)
    elif mode == 'publish':
        publish(version)
