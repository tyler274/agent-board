"""Run with python3 -B scripts/test_release.py. Never touches a live registry."""

import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import prepare_release
import release


class PreparationTest(unittest.TestCase):
    def test_open_refresh_and_noop(self):
        with (patch('prepare_release.workspace', return_value='0.2.0') as version,
              patch('prepare_release.bump'), patch('prepare_release.run') as run,
              patch('prepare_release.output') as output):
            def attempt(existing):
                output.side_effect = [existing, 'tyler274', 'https://github.com/tyler274/agent-board.git',
                                      ' M Cargo.toml', '[{"url":"existing"}]' if existing else '[]']
                run.reset_mock()
                prepare_release.prepare('0.3.0', 'DAB-490', False)
                return [call.args[:3] for call in run.call_args_list]

            first = attempt('')
            self.assertIn(('gh', 'pr', 'create'), first)
            refresh = attempt('origin/release/dab-490-v0.3.0')
            self.assertIn(('git', 'push', 'origin'), refresh)
            self.assertNotIn(('gh', 'pr', 'create'), refresh)
            version.return_value = '0.3.0'
            self.assertEqual(attempt(''), [('git', 'clone', '--no-tags')])


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.version = release.workspace()
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.directory)
        self.enterContext(patch.dict(os.environ, {'CARGO_REGISTRY_TOKEN': 'temporary'}, clear=True))
        self.index = {}
        self.uploads = []
        Path('target/package').mkdir(parents=True)
        for name in release.CRATES:
            Path(f'target/package/{name}-{self.version}.crate').write_bytes(name.encode())
            self.index[name] = [dict(name=name, vers='0.0.1', yanked=False, cksum='old')]
        self.fetch = self.enterContext(patch('release.urlopen', side_effect=self.read_index))
        self.cargo = self.enterContext(patch('release.subprocess.run', side_effect=self.upload))
        self.enterContext(patch('release.time.sleep'))

    def read_index(self, url, timeout):
        rows = self.index[url.removeprefix('https://index.crates.io/ag/en/')]
        return io.BytesIO('\n'.join(map(json.dumps, rows)).encode())

    def upload(self, args, check):
        name = args[-1]
        self.uploads.append(name)
        self.index[name].append(dict(name=name, vers=self.version, yanked=False,
                                     cksum=hashlib.sha256(name.encode()).hexdigest()))

    def test_retry_after_each_upload(self):
        for position in range(1, 4):
            def interrupt(args, check):
                self.upload(args, check)
                if len(self.uploads) == position:
                    raise InterruptedError
            self.cargo.side_effect = interrupt
            with self.assertRaises(InterruptedError):
                release.publish(self.version)
        release.publish(self.version)
        release.publish(self.version)
        self.assertEqual(self.uploads, ['agent-board-sqlite', 'agent-board', 'agent-board-cli'])

    def test_invisible_dependency_blocks_consumers(self):
        self.cargo.side_effect = lambda args, check: self.uploads.append(args[-1])
        with self.assertRaises(TimeoutError):
            release.publish(self.version)
        self.assertEqual(self.uploads, ['agent-board-sqlite'])

    def test_preflight_rejects_conflict_before_any_writes(self):
        row = self.index['agent-board-cli'][0]
        for version in (self.version, '999.0.0', 'invalid'):
            row['vers'] = version
            with self.assertRaises(ValueError):
                release.publish(self.version)
        self.fetch.side_effect = OSError
        with self.assertRaises(OSError):
            release.publish(self.version)
        del os.environ['CARGO_REGISTRY_TOKEN']
        with self.assertRaises(ValueError):
            release.publish(self.version)
        self.cargo.assert_not_called()

    def test_release_identity_and_green_main(self):
        tag = 'v' + self.version
        os.environ.update(GITHUB_REPOSITORY=release.REPO, GITHUB_EVENT_NAME='release', GITHUB_SHA='abc',
                          GITHUB_REF='refs/tags/' + tag, GITHUB_EVENT_PATH='event.json')
        Path('event.json').write_text(json.dumps(dict(action='published', release=dict(id=1))))
        self.enterContext(patch('release.output', side_effect=lambda *a: 'abc' if a[1] == 'rev-parse' else ''))
        data = [dict(id=1, tag_name=tag, prerelease=False, draft=False),
                dict(object=dict(type='commit', sha='abc')),
                dict(workflow_runs=[dict(conclusion='success')]), dict(status='ahead')]
        api = self.enterContext(patch('release.api', side_effect=data))
        release.guard(self.version)
        for i, bad in enumerate([dict(data[0], prerelease=True), dict(object=dict(type='commit', sha='moved')),
                                 dict(workflow_runs=[dict(conclusion='failure')]), dict(status='diverged')]):
            api.side_effect = data[:i] + [bad]
            with self.assertRaises(ValueError):
                release.guard(self.version)
        for invalid in ('v1.2', tag + '-rc.1', 'v01.2.3', 'v1.2.3+meta', 'v0.0.0'):
            os.environ['GITHUB_REF'] = 'refs/tags/' + invalid
            with self.assertRaises(ValueError):
                release.guard(self.version)


if __name__ == '__main__':
    unittest.main()
