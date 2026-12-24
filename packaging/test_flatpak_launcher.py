import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform.startswith('linux') and sys.version_info >= (3, 11),
                     'Flatpak launcher requires Linux and Python 3.11+; GNOME 51 uses 3.14')
class FlatpakLauncherTests(unittest.TestCase):
    def test_installed_package_wins_over_checkout_and_keeps_cwd(self):
        launcher = Path(__file__).parent / 'flatpak' / 'subsync-enhanced'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installed = root / 'installed'
            checkout = root / 'checkout'
            for directory in (installed, checkout):
                (directory / 'subsync').mkdir(parents=True)
            (checkout / 'subsync/__init__.py').write_text(
                'raise ImportError("source checkout must not be imported")\n')
            (installed / 'subsync/__init__.py').touch()
            (installed / 'subsync/__main__.py').write_text(
                'import os, sys\nprint(os.getcwd())\nprint(sys.argv[1:])\n'
                'print(open(sys.argv[1]).read())\n')
            (checkout / 'movie.srt').write_text('relative path works')
            # Substitute the sandbox-only install path in the actual launcher.
            script = root / 'launcher'
            script.write_text(launcher.read_text().replace('/app/lib/subsync-python',
                                                            str(installed)))
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            (bin_dir / 'python3').symlink_to(sys.executable)
            env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'])
            # Ensure a caller's environment cannot hide the regression.
            env.pop('PYTHONSAFEPATH', None)
            result = subprocess.run(['sh', str(script), 'movie.srt', '--version'],
                                    cwd=checkout, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             [str(checkout), "['movie.srt', '--version']", 'relative path works'])
