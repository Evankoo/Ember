"""The install scripts find a usable Python before anything is downloaded."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "src/ember/skills/ember-init/scripts"


class InstallScriptTests(unittest.TestCase):
    def test_both_scripts_ship_with_the_init_skill(self):
        self.assertTrue((SCRIPTS / "install.sh").is_file())
        # Windows PowerShell 5.1 reads a script without a byte order mark in the local code page.
        self.assertTrue((SCRIPTS / "install.ps1").read_bytes().startswith(b"\xef\xbb\xbf"))

    @unittest.skipIf(os.name == "nt", "POSIX shell script")
    def test_python_mode_prints_an_existing_python_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "bin"
            folder.mkdir()
            (folder / "python3").symlink_to(sys.executable)
            env = {"HOME": home, "PATH": f"{folder}{os.pathsep}/usr/bin{os.pathsep}/bin"}
            result = subprocess.run(["sh", str(SCRIPTS / "install.sh"), "--python"], capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            found = result.stdout.strip()
            check = subprocess.run([found, "-c", "import sys; print(sys.version_info >= (3, 10))"], capture_output=True, text=True)
            self.assertEqual(check.stdout.strip(), "True")
            self.assertEqual(sorted(p.name for p in Path(home).iterdir()), ["bin"])

    @unittest.skipIf(os.name == "nt" or not shutil.which("sh"), "POSIX shell script")
    def test_unknown_options_are_refused(self):
        result = subprocess.run(["sh", str(SCRIPTS / "install.sh"), "--force"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)


if __name__ == "__main__":
    unittest.main()
