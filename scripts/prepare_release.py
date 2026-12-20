"""Open or refresh a standalone version PR without changing the caller's checkout."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from release import REPO, output, stable, workspace


def run(*args):
    subprocess.run(args, check=True)


def bump(version):
    current = workspace()
    if stable(version) < stable(current):
        raise ValueError(f'refusing downgrade from {current}')
    if version == current:
        return
    for path, key in [('Cargo.toml', 'version'), ('crates/agent-board/Cargo.toml', 'local-sqlite'),
                      ('crates/agent-board-cli/Cargo.toml', 'agent-board')]:
        file = Path(path)
        pattern = rf'^(?={key} = )(.*?version = "){re.escape(current)}"'
        text, count = re.subn(pattern, rf'\g<1>{version}"', file.read_text(), flags=re.M)
        if count != 1:
            raise ValueError(f'{path}: expected one {key} version')
        file.write_text(text)
    run('cargo', 'update', '-p', 'agent-board-cli', '-p', 'agent-board', '-p', 'agent-board-sqlite')
    if workspace() != version:
        raise ValueError('workspace version did not update')


def prepare(version, ticket, dry_run):
    stable(version)
    branch = f'release/{ticket.lower()}-v{version}'
    url = f'https://github.com/{REPO}.git'
    run('git', 'clone', '--no-tags', '--branch', 'main', url, '.')
    if workspace() == version:
        print('Already prepared on main, no PR needed')
        return
    if output('git', 'branch', '-r', '--list', f'origin/{branch}'):
        run('git', 'switch', branch)
        run('git', 'merge', '--no-edit', 'origin/main')
    else:
        run('git', 'switch', '-c', branch)
    bump(version)
    run('git', 'diff', 'origin/main')
    run('cargo', 'package', '--workspace', '--locked', '--allow-dirty')
    if dry_run:
        return
    if output('gh', 'api', 'user', '--jq', '.login') != 'tyler274' or output('git', 'remote', 'get-url', '--push', 'origin') != url:
        raise ValueError('expected tyler274 and the standalone origin')
    if output('git', 'status', '--porcelain'):
        run('git', 'commit', '-am', f'chore(release): prepare v{version}\n\n{ticket}')
    run('git', 'push', 'origin', f'HEAD:refs/heads/{branch}')
    prs = json.loads(output('gh', 'pr', 'list', '-R', REPO, '--base', 'main', '--head', branch, '--json', 'url'))
    if prs:
        print(prs[0]['url'])
    else:
        run('gh', 'pr', 'create', '-R', REPO, '--base', 'main', '--head', branch,
            '--title', f'chore(release): prepare v{version}', '--body',
            f'## Why\nPrepare v{version}. Refs {ticket}.\n\n## What changed\nWorkspace version, internal pins and lockfile. No publication.\n\n## Verification\n`cargo package --workspace --locked --allow-dirty` passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', help='stable X.Y.Z')
    parser.add_argument('--ticket', required=True, help='Linear issue, e.g. DAB-490')
    parser.add_argument('--dry-run', action='store_true', help='show and package the diff without pushing or opening a PR')
    args = parser.parse_args()
    if not re.fullmatch('DAB-[1-9][0-9]*', args.ticket):
        parser.error('expected DAB-<number>')
    with tempfile.TemporaryDirectory() as directory:
        os.chdir(directory)
        prepare(args.version, args.ticket, args.dry_run)
