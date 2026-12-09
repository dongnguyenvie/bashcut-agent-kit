import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest


def module():
    path = pathlib.Path(__file__).resolve().parents[1] / 'scripts' / 'release.py'
    spec = importlib.util.spec_from_file_location('release', path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


release = module()
URL = 'https://github.com/dongnguyenvie/bashcut-agent-kit/releases/download/v0.0.2/bashcut-agent-kit-0.0.2.zip'


def entry(**changes):
    value = {'version': '0.0.2', 'minAppVersion': '0.0.1', 'url': URL, 'sha256': 'a' * 64,
             'signature': 'ed25519:AAAA', 'size': 10, 'releasedAt': '2026-10-04'}
    value.update(changes)
    return value


class ReleaseTests(unittest.TestCase):
    def test_valid_catalog(self):
        self.assertEqual(release.validate({'schemaVersion': 1, 'kit': 'bashcut', 'versions': [entry()]}), [])

    def test_rejects_unsigned_mismatched_or_duplicate_versions(self):
        document = {'schemaVersion': 1, 'kit': 'bashcut', 'versions': [
            entry(signature=None), entry(url=URL.replace('v0.0.2/', 'v0.0.3/')), entry(sha256='XYZ')]}
        problems = '\n'.join(release.validate(document))
        for expected in ['signature', 'url must be', 'sha256', 'listed twice']:
            self.assertIn(expected, problems)

    def test_register_prepends_and_refuses_republishing(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = pathlib.Path(folder) / 'releases.json'
            catalog.write_text(json.dumps({'schemaVersion': 1, 'kit': 'bashcut', 'versions': [entry(version='0.0.1')]}))
            release.register(entry(), catalog)
            self.assertEqual([v['version'] for v in json.loads(catalog.read_text())['versions']], ['0.0.2', '0.0.1'])
            with self.assertRaises(SystemExit):
                release.register(entry(), catalog)

    def test_register_refuses_versions_not_newer_than_the_latest(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = pathlib.Path(folder) / 'releases.json'
            document = {'schemaVersion': 1, 'kit': 'bashcut', 'versions': [entry(version='0.2.0'), entry(version='0.1.9')]}
            catalog.write_text(json.dumps(document))
            for older in ['0.1.10', '0.0.2', '0.2.0']:
                with self.assertRaises(SystemExit, msg=older):
                    release.register(entry(version=older), catalog)
            self.assertEqual(json.loads(catalog.read_text()), document)
            release.register(entry(version='0.10.0'), catalog)
            self.assertEqual([v['version'] for v in json.loads(catalog.read_text())['versions']],
                             ['0.10.0', '0.2.0', '0.1.9'])

    def test_require_newer_accepts_an_empty_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = pathlib.Path(folder) / 'releases.json'
            catalog.write_text(json.dumps({'schemaVersion': 1, 'kit': 'bashcut', 'versions': []}))
            release.require_newer('0.0.1', catalog)

    def test_validate_requires_newest_first(self):
        def catalog(*versions):
            return {'schemaVersion': 1, 'kit': 'bashcut', 'versions': [
                entry(version=v, url=URL.replace('0.0.2', v)) for v in versions]}
        self.assertEqual(release.validate(catalog('0.1.10', '0.1.9', '0.0.2')), [])
        self.assertIn('newest first', '\n'.join(release.validate(catalog('0.1.9', '0.1.10'))))

    def test_repository_catalog_is_valid(self):
        self.assertEqual(release.validate(json.loads((release.ROOT / 'releases.json').read_text())), [])

    def test_source_reads_another_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder)
            (source / '.claude-plugin').mkdir()
            (source / '.claude-plugin/plugin.json').write_text(json.dumps({'version': '9.8.7'}))
            (source / 'tests').mkdir()
            (source / 'tests/test_x.py').write_text('')
            (source / 'untracked.md').write_text('')
            subprocess.run(['git', 'init', '-q'], cwd=source, check=True)
            subprocess.run(['git', 'add', '.claude-plugin', 'tests'], cwd=source, check=True)
            self.assertEqual(release.version(source), '9.8.7')
            self.assertEqual([str(f) for f in release.tracked_files(source)], ['.claude-plugin/plugin.json'])

    def test_archive_holds_only_distributed_files(self):
        files = [str(path) for path in release.tracked_files()]
        self.assertIn('.claude-plugin/plugin.json', files)
        self.assertTrue(any(name.startswith('skills/') for name in files))
        for excluded in ['tests/', '.github/', 'releases.json']:
            self.assertFalse(any(name.startswith(excluded) for name in files), excluded)


if __name__ == '__main__':
    unittest.main()
