import importlib.util
from pathlib import Path
import unittest
import json
import shutil
import subprocess
import sys
import tempfile


def module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / 'scripts' / f'{name}.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


checks = module('check_commands')
versions = module('check_version')


class ChecksTests(unittest.TestCase):
    def setUp(self):
        self.commands = checks.catalog('### `bashcut voice speak <text> [--takes <count>]`\n### `bashcut media list`')

    def test_valid_examples_and_quoted_text(self):
        text = '```sh\nbashcut voice speak "--not-an-option" \\\n --takes 3 [--format text] # --comment\n```\n`bashcut media list`'
        self.assertEqual(checks.validate(text, self.commands), [])
        self.assertEqual(len(list(checks.examples(text))), 2)

    def test_unknown_command_and_flag(self):
        self.assertIn('Unknown command', checks.validate('`bashcut media missing`', self.commands)[0])
        self.assertIn('--missing', checks.validate('`bashcut voice speak hello [--missing=3]`', self.commands)[0])

    def test_bare_commands_in_inline_code(self):
        # The skills mostly name commands without the `bashcut` prefix; those are checked too.
        self.assertEqual(checks.validate('read `media list` then `voice speak hi --takes 2`', self.commands), [])
        self.assertIn('Unknown command: media gone', checks.validate('use `media gone`', self.commands)[0])
        self.assertIn('--missing', checks.validate('`voice speak hi --missing`', self.commands)[0])
        # A span wrapped onto the next line, and words that are not a command group, are read correctly.
        self.assertIn('--bad', checks.validate('`voice speak hi\n--bad` and `media list`', self.commands)[0])
        self.assertEqual(checks.validate('`plan.cut` `review notes` `media/audio`', self.commands), [])
        # A fenced block's backticks do not shift the pairing of inline spans after it.
        text = '```sh\nbashcut media list   # `x`\n```\n`media gone`'
        self.assertIn('media gone', checks.validate(text, self.commands)[0])

    def test_empty_catalog_is_an_error(self):
        with self.assertRaises(ValueError):
            checks.catalog('not the generated reference')

    def test_reference_source_records_the_file_hash(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        reference = folder / 'commands.md'
        reference.write_text('### `bashcut media list`\n')
        self.assertEqual(checks.check_source(reference), [])  # no source.json: an app checkout
        digest = __import__('hashlib').sha256(reference.read_bytes()).hexdigest()
        (folder / 'source.json').write_text(json.dumps({'commit': 'abc', 'sha256': digest}))
        self.assertEqual(checks.check_source(reference), [])
        reference.write_text('### `bashcut media list`\n### `bashcut media import <path>`\n')
        self.assertIn('source.json was not updated', checks.check_source(reference)[0])

    def test_version_order(self):
        self.assertGreater(versions.version('0.0.10'), versions.version('0.0.9'))
        with self.assertRaises(ValueError):
            versions.version('latest')


class SkillReferenceTests(unittest.TestCase):
    def test_reference_into_another_skill_is_checked(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for part in ('scripts', 'skills', 'agents'):
                shutil.copytree(repo / part, root / part)
            shutil.copyfile(repo / 'README.md', root / 'README.md')
            command = [sys.executable, str(root / 'scripts/check.py')]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            skill = root / 'skills/edit-workflow/SKILL.md'
            skill.write_text(skill.read_text().replace('<skill_dir>/../audio-mix/fetch_audio.py',
                                                       '<skill_dir>/../audio-mix/missing.py'))
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('../audio-mix/missing.py does not exist', result.stdout + result.stderr)


class VersionGateTests(unittest.TestCase):
    def test_skill_change_requires_bump(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'scripts').mkdir()
            (root / 'skills').mkdir()
            (root / '.claude-plugin').mkdir()
            script = root / 'scripts/check_version.py'
            shutil.copyfile(Path(versions.__file__), script)
            manifest = root / '.claude-plugin/plugin.json'
            manifest.write_text(json.dumps({'version': '0.0.1'}))
            skill = root / 'skills/test.md'
            skill.write_text('initial')

            def git(*args):
                return subprocess.check_output(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                                                *args], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()

            git('init')
            git('add', '.')
            git('commit', '-m', 'base')
            base = git('rev-parse', 'HEAD')
            command = [sys.executable, str(script), '--base', base]
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            skill.write_text('changed')
            git('add', '.')
            git('commit', '-m', 'skill')
            rejected = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn('require a higher', rejected.stderr)
            manifest.write_text(json.dumps({'version': '0.0.2'}))
            git('add', '.')
            git('commit', '-m', 'version')
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)

            # The base branch moved on with its own skill change and bump; a docs-only branch from the old fork
            # point must not be compared with that newer base tree.
            later = git('rev-parse', 'HEAD')
            git('checkout', '-q', '-b', 'docs', base)
            (root / 'README.md').write_text('docs only')
            git('add', '.')
            git('commit', '-m', 'docs')
            moved = subprocess.run([sys.executable, str(script), '--base', later], capture_output=True, text=True)
            self.assertEqual(moved.returncode, 0, moved.stderr)


if __name__ == '__main__':
    unittest.main()
